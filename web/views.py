"""
Server-rendered staff UI. Thin: reads go through selectors/policies, writes go
through the same services the API uses, so RBAC and audit apply identically.
"""
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied as Forbidden
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts import otp, policies
from accounts.models import Role, User
from audit.models import AuditEvent
from catalog.models import Modality
from centers.models import Center
from common.errors import DomainError, NotFound, PermissionDenied
from orders import selectors, services as order_services
from orders.models import Order, OrderStatus as S, Priority
from patients import selectors as patient_selectors
from patients.models import Patient
from reporting import services as report_services
from reporting.models import Report
from sharing import services as share_services
from sharing.models import ShareLink

from .forms import OrderForm, PatientForm

PAGE_SIZE = 25
EDITABLE = (S.ASSIGNED, S.REPORTING, S.AMENDING)
SHAREABLE = (S.SIGNED, S.AMENDING, S.AMENDED)
# (label, query params). "Active" is the default: ordered/assigned/reporting/amending. History is one click away.
TABS = [("Active", {}), ("Ordered", {"status": "ordered"}), ("In progress", {"status": "assigned,reporting,amending"}),
        ("Signed", {"status": "signed,amended"}), ("Cancelled", {"status": "cancelled"}), ("All history", {"scope": "all"})]


def _my_centers(user):
    return Center.objects.filter(is_active=True) if user.role == Role.ADMIN else user.centers.filter(is_active=True)


def _multi_center(user):
    return user.role == Role.ADMIN or len(user.center_ids) > 1  # only then is the center worth showing


def _radiologists_for(user):
    qs = User.objects.filter(role=Role.RADIOLOGIST, is_active=True)
    return qs if user.role == Role.ADMIN else qs.filter(centers__in=user.center_ids).distinct()


def _safe_next(request, url, default="/orders/"):
    ok = url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure())
    return url if ok else default


def page(*roles):
    """Login required, optional role gate, domain errors shown as messages."""
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if roles and request.user.role not in roles:
                raise Forbidden
            try:
                return view(request, *args, **kwargs)
            except NotFound:
                raise Http404
            except PermissionDenied:
                raise Forbidden
            except DomainError as e:
                messages.error(request, e.message)
                return redirect(_safe_next(request, request.META.get("HTTP_REFERER")))
        return login_required(wrapper)
    return deco


# --- auth ------------------------------------------------------------------
def login_page(request):
    """Landing page: enter email, get a one-time code."""
    if request.user.is_authenticated:
        return redirect("orders")
    nxt = request.GET.get("next") or request.POST.get("next") or ""
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        otp.request_code(email)  # same response whether or not the account exists
        request.session["otp_email"] = email
        request.session["otp_next"] = _safe_next(request, nxt)
        return redirect("verify")
    return render(request, "web/login.html", {"next": nxt})


def verify_page(request):
    email = request.session.get("otp_email")
    if not email:
        return redirect("login")
    if request.method == "POST":
        user = otp.verify_code(email, request.POST.get("code", ""))
        if user:
            nxt = request.session.get("otp_next")
            login(request, user)
            return redirect(_safe_next(request, nxt))
        messages.error(request, "Invalid or expired code.")
    return render(request, "web/verify.html", {"email": email, "fixed_code_hint": bool(settings.OTP_FIXED_CODE)})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")


# --- worklist ---------------------------------------------------------------
@page()
def orders_list(request):
    qs = selectors.worklist(request.user, request.GET).order_by("-id")
    before = request.GET.get("before", "")
    if before.isdigit():
        qs = qs.filter(id__lt=int(before))  # keyset paging: constant cost at any depth
    rows = list(qs[: PAGE_SIZE + 1])
    more = len(rows) > PAGE_SIZE
    rows = rows[:PAGE_SIZE]
    next_qs = None
    if more:
        q = request.GET.copy()
        q["before"] = rows[-1].id
        q.pop("rows", None)
        next_qs = q.urlencode()
    if request.GET.get("rows"):  # infinite-scroll fetch: just the next rows
        resp = render(request, "web/_order_rows.html", {"orders": rows})
        resp["X-Next-Qs"] = next_qs or ""
        return resp
    def url_with(**params):
        q = request.GET.copy()
        for k in ("before", "status", "scope"):
            q.pop(k, None)
        for k, v in params.items():
            q[k] = v
        return "?" + q.urlencode() if q else request.path

    status, scope = request.GET.get("status", ""), request.GET.get("scope", "")
    tabs = [{"label": label, "url": url_with(**params),
             "active": status == params.get("status", "") and (scope == "all") == (params.get("scope") == "all")}
            for label, params in TABS]
    active_scope = not status and scope != "all"
    filtered = any(request.GET.get(k) for k in ("q", "center", "modality", "priority", "assigned_to"))
    return render(request, "web/orders_list.html", {
        "tabs": tabs, "filtered": filtered, "active_scope": active_scope, "all_url": url_with(scope="all"),
        "orders": rows, "next_qs": next_qs, "f": request.GET,
        "statuses": S.choices, "modalities": Modality.choices, "priorities": Priority.choices,
        "radiologists": _radiologists_for(request.user) if request.user.role in policies.MANAGER_ROLES else [],
        "multi_center": _multi_center(request.user), "centers": _my_centers(request.user),
        "title": "My worklist" if request.user.is_radiologist else "Worklist",
    })


@page(Role.FRONT_DESK, Role.ADMIN)
def order_new(request):
    form = OrderForm(request.POST or None, user=request.user, initial={"patient_mrn": request.GET.get("mrn", "")})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        extra = {k: d[k] for k in ("priority", "clinical_indication", "scheduled_at") if d.get(k) not in (None, "")}
        if d.get("pregnancy_status"):
            extra["pregnancy_status"] = d["pregnancy_status"]
        order = order_services.create_order(actor=request.user, patient=form.patient, procedure=d["procedure"], center=d["center"], **extra)
        messages.success(request, f"Order {order.accession_number} created.")
        return redirect("order-detail", order_id=order.pk)
    return render(request, "web/order_new.html", {"form": form})


def _visible_order(user, order_id):
    order = Order.objects.select_related("patient", "procedure", "assigned_to", "center").filter(pk=order_id).first()
    if order is None or not policies.can_view_order(user, order):
        raise NotFound
    return order


@page()
def order_detail(request, order_id):
    u, order = request.user, _visible_order(request.user, order_id)
    can_assign = policies.can_assign_order(u, order) and order.status in order_services.REASSIGNABLE
    can_share = policies.can_share_report(u, order) and order.status in SHAREABLE
    report = Report.objects.filter(order=order).first()
    return render(request, "web/order_detail.html", {
        "order": order,
        "history": AuditEvent.objects.filter(order_id=order.pk).select_related("actor").order_by("created_at", "id"),
        "can_assign": can_assign,
        "radiologists": User.objects.filter(role=Role.RADIOLOGIST, is_active=True, centers=order.center_id).order_by("email") if can_assign else [],
        "can_cancel": policies.can_cancel_order(u, order) and S.CANCELLED in order_services.TRANSITIONS[order.status],
        "can_write": policies.can_write_report(u, order) and order.status in EDITABLE,
        "can_open_report": policies.can_view_report(u, order) and (report is not None),
        "has_report": report is not None,
        "latest_version": report.latest_version() if report and policies.can_view_report(u, order) else None,
        "can_share": can_share,
        "share_links": ShareLink.objects.filter(order=order).order_by("-created_at") if policies.can_share_report(u, order) else [],
        "new_share_url": request.session.pop("new_share_url", None),
    })


@require_POST
@page(*policies.MANAGER_ROLES)
def order_assign(request, order_id):
    order_services.assign_order(actor=request.user, order_id=order_id, radiologist_id=request.POST.get("radiologist") or 0)
    messages.success(request, "Order assigned.")
    return redirect("order-detail", order_id=order_id)


@require_POST
@page(*policies.OFFICE_ROLES)
def order_cancel(request, order_id):
    order_services.cancel_order(actor=request.user, order_id=order_id, reason=request.POST.get("reason", ""))
    messages.success(request, "Order cancelled.")
    return redirect("order-detail", order_id=order_id)


@require_POST
@page(*policies.MANAGER_ROLES)
def share_create(request, order_id):
    link, raw = share_services.create_share_link(actor=request.user, order_id=order_id)
    # Shown once on the next page view; only the hash is stored.
    request.session["new_share_url"] = f"{settings.PATIENT_PORTAL_BASE_URL.rstrip('/')}/r/{raw}/"
    return redirect("order-detail", order_id=order_id)


@require_POST
@page(*policies.MANAGER_ROLES)
def share_revoke(request, order_id, link_id):
    get_object_or_404(ShareLink, pk=link_id, order_id=order_id)
    share_services.revoke_share_link(actor=request.user, link_id=link_id)
    messages.success(request, "Share link revoked.")
    return redirect("order-detail", order_id=order_id)


# --- report -----------------------------------------------------------------
@page()
def order_report(request, order_id):
    u, order = request.user, _visible_order(request.user, order_id)
    report = Report.objects.filter(order=order).first()
    if not (policies.can_view_report(u, order) or policies.can_write_report(u, order)):
        raise Forbidden
    latest = report.latest_version() if report else None

    if request.method == "POST":
        action = request.POST.get("action")
        sections = {k[8:]: v for k, v in request.POST.items() if k.startswith("section_")}
        if action in ("save", "sign"):
            report_services.save_draft(actor=u, order_id=order.pk, sections=sections)
            if action == "sign":
                report_services.sign(actor=u, order_id=order.pk)
                messages.success(request, "Report signed.")
            else:
                messages.success(request, "Draft saved.")
        elif action == "amend":
            report_services.amend(actor=u, order_id=order.pk, reason=request.POST.get("reason", ""))
            messages.success(request, "Amendment started: edit the new version, then sign it.")
        return redirect("order-report", order_id=order.pk)

    editable = policies.can_write_report(u, order) and order.status in EDITABLE and (latest is None or latest.status == "draft")
    return render(request, "web/order_report.html", {
        "order": order, "report": report, "version": latest,
        "versions": report.versions.all() if report else [],
        "shown_version": latest,
        "editable": editable,
        "sections": report_services.editor_sections(order, report) if editable else None,
        "can_amend": policies.can_amend_report(u, order) and order.status in (S.SIGNED, S.AMENDED),
    })


@page()
def report_version(request, order_id, number):
    u, order = request.user, _visible_order(request.user, order_id)
    policies.check(policies.can_view_report, u, order)
    report = get_object_or_404(Report, order=order)
    version = get_object_or_404(report.versions, number=number)
    return render(request, "web/report_version.html", {"order": order, "version": version})


# --- patients ---------------------------------------------------------------
@page(*policies.OFFICE_ROLES)
def patients_list(request):
    q = request.GET.get("q", "").strip()
    qs = policies.visible_patients(request.user, Patient.objects.all()).order_by("-id")
    if q:
        qs = patient_selectors.search(qs, q)
    return render(request, "web/patients_list.html", {"patients": qs[:50], "q": q})


@page(*policies.OFFICE_ROLES)
def patient_new(request):
    form = PatientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        p = form.save()
        messages.success(request, "Patient registered.")
        return redirect("patient-detail", patient_id=p.pk)
    return render(request, "web/patient_form.html", {"form": form, "title": "Register patient"})


@page(*policies.OFFICE_ROLES)
def patient_detail(request, patient_id):
    p = get_object_or_404(Patient, pk=patient_id)
    return render(request, "web/patient_detail.html", {
        "p": p, "orders": policies.visible_orders(request.user, p.orders.select_related("procedure", "center")).order_by("-id")[:50]})


@page(*policies.OFFICE_ROLES)
def patient_edit(request, patient_id):
    p = get_object_or_404(Patient, pk=patient_id)
    form = PatientForm(request.POST or None, instance=p)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Patient updated.")
        return redirect("patient-detail", patient_id=p.pk)
    return render(request, "web/patient_form.html", {"form": form, "title": f"Edit {p.last_name}"})
