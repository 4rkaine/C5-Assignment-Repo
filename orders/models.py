from django.conf import settings
from django.db import models


class OrderStatus(models.TextChoices):
    ORDERED = "ordered", "Ordered"
    ASSIGNED = "assigned", "Assigned"
    REPORTING = "reporting", "Reporting"
    SIGNED = "signed", "Signed"
    AMENDING = "amending", "Amending"
    AMENDED = "amended", "Amended"
    CANCELLED = "cancelled", "Cancelled"


class Priority(models.TextChoices):
    ROUTINE = "routine", "Routine"
    URGENT = "urgent", "Urgent"
    STAT = "stat", "STAT"


class PregnancyStatus(models.TextChoices):
    UNKNOWN = "unknown", "Not recorded"
    NOT_APPLICABLE = "not_applicable", "Not applicable"
    NEGATIVE = "negative", "Negative"
    POSITIVE = "positive", "Positive"


# "Active" orders: work still in progress. Search and the default worklist look here first.
OPEN_STATUSES = (OrderStatus.ORDERED, OrderStatus.ASSIGNED, OrderStatus.REPORTING, OrderStatus.AMENDING)


class Order(models.Model):
    accession_number = models.CharField(max_length=24)  # stored UPPERCASE; unique via constraint below
    center = models.ForeignKey("centers.Center", on_delete=models.PROTECT, related_name="orders", db_index=False)  # covered by the center indexes
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="orders", db_index=False)  # covered by order_patient_idx
    procedure = models.ForeignKey("catalog.Procedure", on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(max_length=12, choices=OrderStatus.choices, default=OrderStatus.ORDERED)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.ROUTINE)
    clinical_indication = models.TextField(blank=True)
    pregnancy_status = models.CharField(max_length=16, choices=PregnancyStatus.choices, default=PregnancyStatus.UNKNOWN)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_orders", db_index=False)  # covered by order_assignee_idx
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", db_index=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["accession_number"], name="order_accession_uniq")]
        indexes = [
            # Every worklist sorts newest first by id. Each index below is there for a query that is run:
            # Staff only ever see their own center(s): every worklist is "this center, newest first".
            models.Index(fields=["center", "-id"], name="order_center_open_idx", condition=models.Q(status__in=list(OPEN_STATUSES))),  # active work: size follows the active set, not history
            models.Index(fields=["center", "-id"], name="order_center_idx"),         # history within a center
            models.Index(fields=["assigned_to", "-id"], name="order_assignee_idx"),   # a radiologist's own list
            models.Index(fields=["patient", "-id"], name="order_patient_idx"),       # a patient's orders (name / MRN search, patient page)
        ]

    def __str__(self):
        return self.accession_number
