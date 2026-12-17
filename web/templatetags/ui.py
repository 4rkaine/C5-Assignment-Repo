from django import template

register = template.Library()

LABELS = {
    "order.created": "Order created",
    "order.updated": "Order details updated",
    "order.assigned": "Assigned to radiologist",
    "order.status_changed": "Status changed",
    "report.draft_saved": "Draft saved",
    "report.signed": "Report signed",
    "report.amendment_started": "Amendment started",
    "share_link.created": "Patient link created",
    "share_link.revoked": "Patient link revoked",
    "share_link.accessed": "Patient opened report",
}
KEY_EVENTS = {"order.created", "order.assigned", "report.signed", "report.amendment_started", "share_link.accessed"}


@register.filter
def audit_label(event):
    if event.action == "order.status_changed":
        m = event.metadata or {}
        if m.get("to"):
            return f"Status: {str(m.get('from', '')).capitalize()} → {str(m['to']).capitalize()}"
    return LABELS.get(event.action, event.action)


@register.filter
def is_key_event(event):
    return event.action in KEY_EVENTS


@register.simple_tag
def icon(name, cls=""):
    from django.utils.html import format_html
    return format_html('<svg class="icon {}" aria-hidden="true"><use href="#i-{}"/></svg>', cls, name)


@register.filter
def user_label(user):
    if not user:
        return ""
    full = f"{user.first_name} {user.last_name}".strip()
    return full or user.email.split("@")[0]
