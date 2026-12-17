from django.db import models


class Patient(models.Model):
    """Patients are not login users. Kept apart from accounts.User on purpose."""

    class Sex(models.TextChoices):
        FEMALE = "F", "Female"
        MALE = "M", "Male"
        OTHER = "O", "Other"
        UNKNOWN = "U", "Unknown"

    mrn = models.CharField("medical record number", max_length=32)  # stored UPPERCASE; unique via constraint below
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    sex = models.CharField(max_length=1, choices=Sex.choices, default=Sex.UNKNOWN)
    phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["mrn"], name="patient_mrn_uniq")]
        indexes = [
            # Name search is prefix search on the UPPERCASE stored values; pattern ops make LIKE 'SMI%' use the index.
            models.Index(fields=["last_name", "first_name"], opclasses=["varchar_pattern_ops", "varchar_pattern_ops"], name="patient_name_idx"),
            models.Index(fields=["first_name"], opclasses=["varchar_pattern_ops"], name="patient_first_idx"),
            models.Index(fields=["email"], name="patient_email_idx", condition=~models.Q(email="")),  # portal login lookups
        ]

    def save(self, *args, **kwargs):
        # Search is exact/prefix on normalised values so plain btree indexes work: MRN and names are stored UPPERCASE, email lowercase.
        self.mrn = (self.mrn or "").strip().upper()
        self.first_name = " ".join((self.first_name or "").upper().split())
        self.last_name = " ".join((self.last_name or "").upper().split())
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.last_name}, {self.first_name} ({self.mrn})"
