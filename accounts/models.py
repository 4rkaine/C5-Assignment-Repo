from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.functional import cached_property


class Role(models.TextChoices):
    FRONT_DESK = "front_desk", "Front desk"
    STAFF = "staff", "Staff"
    RADIOLOGIST = "radiologist", "Radiologist"
    ADMIN = "admin", "Admin"


class User(AbstractUser):
    """
    Staff-side users only. Patients are a separate model (patients.Patient).
    Login is by email + one-time code; the email is the identity.
    """
    email = models.EmailField("email address", blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STAFF, db_index=True)
    # Imaging centers this user works at. Admins are platform-wide and ignore it.
    centers = models.ManyToManyField("centers.Center", blank=True, related_name="members")

    @cached_property
    def center_ids(self):
        """Ids of this user's centers (cached for the life of the object, i.e. one request)."""
        return frozenset(self.centers.values_list("id", flat=True))

    class Meta(AbstractUser.Meta):
        constraints = [
            # Unique only when set: users without an email yet don't collide.
            models.UniqueConstraint(
                fields=["email"],
                condition=~models.Q(email=""),
                name="accounts_user_email_nonblank_uniq",
            ),
        ]

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        if self.is_superuser:
            self.role = Role.ADMIN
        if self.role == Role.ADMIN:
            self.is_staff = True  # lets admins into /admin/ (catalog, users)
        super().save(*args, **kwargs)

    @property
    def is_front_desk(self):
        return self.role == Role.FRONT_DESK

    @property
    def is_radiologist(self):
        return self.role == Role.RADIOLOGIST

    @property
    def is_role_admin(self):
        return self.role == Role.ADMIN

    @property
    def is_role_staff(self):
        return self.role == Role.STAFF


class LoginOTP(models.Model):
    """One-time login code. Only a keyed hash of the code is stored."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="otps")
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "-created_at"])]
