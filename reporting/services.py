import hashlib
import json

from django.db import transaction
from django.utils import timezone

from accounts import policies
from audit.services import record
from common.errors import Conflict, DomainError, NotFound
from orders import services as order_services
from orders.models import OrderStatus as S

from .models import Report, ReportVersion


PLACEHOLDER = "[___"


def require_view(actor, order_id):
    from orders.models import Order
    order = Order.objects.filter(pk=order_id).first()
    if order is None:
        raise NotFound("Order not found.")
    policies.check(policies.can_view_report, actor, order)
    return order


def editor_sections(order, report=None):
    """Sections for the editor: [{"key","title","text"}], from the template if any."""
    tv = report.template_version if report else None
    if tv is None and order.procedure.default_template_id:
        tv = order.procedure.default_template.latest_version()
    layout = tv.sections if tv else [{"key": "findings", "title": "Findings"}, {"key": "impression", "title": "Impression"}]
    current = (report.latest_version().sections if report else {}) or {}
    out = [{"key": x["key"], "title": x.get("title", x["key"].capitalize()),
            "text": current.get(x["key"], x.get("default_text", ""))} for x in layout]
    known = {x["key"] for x in layout}
    out += [{"key": k, "title": k.capitalize(), "text": v} for k, v in current.items() if k not in known]
    return out


def compute_hash(version):
    payload = json.dumps(
        {"order": version.report.order_id, "number": version.number, "sections": version.sections,
         "reason": version.amendment_reason},
        sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _initial_sections(template_version):
    if not template_version:
        return {}
    return {s["key"]: s.get("default_text", "") for s in template_version.sections}


@transaction.atomic
def save_draft(*, actor, order_id, sections, template_version=None):
    """Create (first time) or update the current draft."""
    order = order_services.lock_order(order_id)
    policies.check(policies.can_write_report, actor, order)
    if order.status not in (S.ASSIGNED, S.REPORTING, S.AMENDING):
        raise Conflict(f"Cannot write a report while order is '{order.status}'.", code="illegal_transition")

    report = Report.objects.filter(order=order).first()
    if report is None:
        template_version = template_version or (
            order.procedure.default_template.latest_version() if order.procedure.default_template_id else None
        )
        report = Report.objects.create(order=order, template_version=template_version)
        base = _initial_sections(template_version)
        base.update(sections)
        draft = ReportVersion.objects.create(report=report, number=1, sections=base, created_by=actor if actor and actor.pk else None)
        order_services.transition(order, S.REPORTING, actor)
    else:
        draft = report.latest_version()
        if draft.status != ReportVersion.Status.DRAFT:
            raise Conflict("No draft to edit. Amend the report to start a new version.", code="no_draft")
        draft.sections = {**draft.sections, **sections}
        draft.save()
    record(actor, "report.draft_saved", draft, order=order, number=draft.number)
    return draft


@transaction.atomic
def sign(*, actor, order_id):
    order = order_services.lock_order(order_id)
    policies.check(policies.can_sign_report, actor, order)
    report = Report.objects.filter(order=order).first()
    if report is None:
        raise NotFound("No report to sign.")
    version = report.latest_version()
    if version.status != ReportVersion.Status.DRAFT:
        raise Conflict("Latest version is already signed.", code="already_signed")
    if not any(str(v).strip() for v in version.sections.values()):
        raise DomainError("Cannot sign an empty report.", code="empty_report")
    left = [k for k, v in version.sections.items() if PLACEHOLDER in str(v)]
    if left:
        raise DomainError(f"Replace every {PLACEHOLDER}] placeholder before signing (still open in: {', '.join(left)}).",
                          code="placeholders_remaining")
    version.status = ReportVersion.Status.SIGNED
    version.signed_by = actor if actor and actor.pk else None
    version.signed_at = timezone.now()
    version.content_hash = compute_hash(version)
    version.save()
    order_services.transition(order, S.AMENDED if order.status == S.AMENDING else S.SIGNED, actor, version=version.number)
    record(actor, "report.signed", version, order=order, number=version.number, content_hash=version.content_hash)
    return version


@transaction.atomic
def amend(*, actor, order_id, reason):
    order = order_services.lock_order(order_id)
    policies.check(policies.can_amend_report, actor, order)
    if not reason.strip():
        raise DomainError("An amendment reason is required.", code="reason_required")
    report = Report.objects.filter(order=order).first()
    if report is None or order.status not in (S.SIGNED, S.AMENDED):
        raise Conflict("Only a signed report can be amended.", code="illegal_transition")
    previous = report.latest_version()
    draft = ReportVersion.objects.create(
        report=report, number=previous.number + 1, sections=dict(previous.sections),
        amendment_reason=reason, created_by=actor if actor and actor.pk else None,
    )
    if report.archived_at:
        report.archived_at = None
        report.save(update_fields=["archived_at"])
    order_services.transition(order, S.AMENDING, actor, version=draft.number)
    record(actor, "report.amendment_started", draft, order=order, number=draft.number, reason=reason)
    return draft
