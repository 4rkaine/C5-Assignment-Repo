from django.db import models


class Center(models.Model):
    """
    An imaging center (a tenant). Orders belong to exactly one center; staff and radiologists
    are members of one or more (User.centers). Patients, procedures and report templates are
    global, shared by every center. Platform admins are not tied to a center.
    """
    code = models.CharField(max_length=16, unique=True)  # short, e.g. "DT"
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
