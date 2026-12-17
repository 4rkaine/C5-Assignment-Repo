from django.db.models import Q

from accounts import policies
from patients import selectors as patient_selectors
from patients.models import Patient

from .models import OPEN_STATUSES, Order

NAME_ID_CAP = 5000


def worklist(actor, params):
    """
    Orders the actor may see, filtered by `params` (a QueryDict/dict):
      status (comma list)      scope=all (see below)      assigned_to (id|unassigned)
      center (id)   modality   priority      created_after / created_before
      q   accession | MRN (exact) or patient name (prefix, "SMITH" / "SMITH JOHN"); case-insensitive

    Active first: unless `status` is given or scope=all, only active orders (ordered, assigned,
    reporting, amending) are searched. That keeps every query to the small live set, whatever
    the size of the history; callers widen to scope=all to look further back.
    """
    qs = policies.visible_orders(actor, Order.objects.select_related("patient", "procedure", "assigned_to", "center"))
    p = params
    if p.get("status"):
        qs = qs.filter(status__in=p["status"].split(","))
    elif p.get("scope") != "all":
        qs = qs.filter(status__in=OPEN_STATUSES)
    if p.get("assigned_to") == "unassigned":
        qs = qs.filter(assigned_to__isnull=True)
    elif p.get("assigned_to"):
        qs = qs.filter(assigned_to_id=p["assigned_to"])
    if p.get("center"):
        qs = qs.filter(center_id=p["center"])  # narrows within what the actor may already see
    if p.get("modality"):
        qs = qs.filter(procedure__modality=p["modality"])
    if p.get("priority"):
        qs = qs.filter(priority=p["priority"])
    if p.get("created_after"):
        qs = qs.filter(created_at__gte=p["created_after"])
    if p.get("created_before"):
        qs = qs.filter(created_at__lt=p["created_before"])
    if p.get("q"):
        qs = _search(qs, p["q"])
    return qs


def _search(qs, term):
    """Resolve the term by its shape, so each branch is an index lookup (no OR across tables)."""
    q = patient_selectors.normalise(term)
    if not q:
        return qs
    if patient_selectors.is_identifier(q):  # accession number or MRN
        patient_ids = list(Patient.objects.filter(mrn=q).values_list("id", flat=True)[:1])
        return qs.filter(Q(accession_number=q) | Q(patient_id__in=patient_ids))
    # Names: find the patients first. For a moderate number of matches, hand the planner a literal id list so it
    # goes through the patient index (it otherwise underestimates and walks the orders table). A very common
    # prefix falls back to a subquery, where matches are dense and a walk is the right plan.
    matches = patient_selectors.search(Patient.objects.all(), q)
    ids = list(matches.values_list("id", flat=True)[:NAME_ID_CAP + 1])
    return qs.filter(patient_id__in=ids if len(ids) <= NAME_ID_CAP else matches.values("id"))
