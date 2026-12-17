import time
from functools import wraps

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from audit.services import record
from orders.models import Order
from patients.models import Patient

from . import otp
from .status import patient_view

SESSION_KEY, STAMP_KEY = "portal_email", "portal_at"
SESSION_SECONDS = 2 * 3600


def _email(request):
    email = request.session.get(SESSION_KEY)
    if email and time.time() - request.session.get(STAMP_KEY, 0) < SESSION_SECONDS:
        return email
    return None


def portal_page(view):
    @wraps(view)
    @never_cache
    def wrapper(request, *args, **kwargs):
        email = _email(request)
        if not email:
            return redirect("portal-login")
        return view(request, email, *args, **kwargs)
    return wrapper


def _orders(email):
    return (Order.objects.filter(patient__email=email).select_related("patient", "procedure", "center").order_by("-id"))


@never_cache
def login(request):
    if _email(request):
        return redirect("portal-home")
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        otp.request_code(email)  # same response whether or not the email is on file
        request.session["portal_pending_email"] = email
        return redirect("portal-verify")
    return render(request, "portal/login.html")


@never_cache
def verify(request):
    from django.conf import settings
    email = request.session.get("portal_pending_email")
    if not email:
        return redirect("portal-login")
    if request.method == "POST":
        if otp.verify_code(email, request.POST.get("code", "")):
            request.session.cycle_key()
            request.session.pop("portal_pending_email", None)
            request.session[SESSION_KEY], request.session[STAMP_KEY] = email, time.time()
            return redirect("portal-home")
        messages.error(request, "That code didn't work. Check it and try again, or request a new one.")
    return render(request, "portal/verify.html", {"email": email, "dev_code": bool(settings.OTP_FIXED_CODE)})


@require_POST
def logout(request):
    for k in (SESSION_KEY, STAMP_KEY, "portal_pending_email"):
        request.session.pop(k, None)
    return redirect("portal-login")


@portal_page
def home(request, email):
    orders = list(_orders(email))
    items = [{"order": o, "p": patient_view(o)} for o in orders]
    names = set(Patient.objects.filter(email=email).values_list("first_name", flat=True))
    first = next(iter(names)) if len(names) == 1 else ""
    return render(request, "portal/home.html", {
        "items": items, "first_name": first, "multiple_people": len({o.patient_id for o in orders}) > 1})


@portal_page
def exam(request, email, order_id):
    order = _orders(email).filter(pk=order_id).first()
    if order is None:
        raise Http404
    p = patient_view(order)
    if p["state"] == "ready":
        record(None, "portal.report_viewed", order, order=order, version=p["version"].number)
    return render(request, "portal/exam.html", {"order": order, "p": p, "token_mode": False})


def render_shared(request, order, version):
    """The secure-link page: same exam view, no login (the link is the credential)."""
    p = {"state": "ready", "step": 3, "version": version}
    return render(request, "portal/exam.html", {"order": order, "p": p, "token_mode": True})
