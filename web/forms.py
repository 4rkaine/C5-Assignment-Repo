from django import forms

from catalog.models import Procedure
from centers.models import Center
from orders.models import PregnancyStatus, Priority
from patients.models import Patient


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = ["mrn", "first_name", "last_name", "date_of_birth", "sex", "phone", "email"]
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_mrn(self):
        return self.cleaned_data["mrn"].strip().upper()  # stored uppercase, so uniqueness is checked on that form


class OrderForm(forms.Form):
    center = forms.ModelChoiceField(label="Imaging center", queryset=Center.objects.none())
    patient_mrn = forms.CharField(label="Patient MRN")
    procedure = forms.ModelChoiceField(queryset=Procedure.objects.none())
    priority = forms.ChoiceField(choices=Priority.choices, initial=Priority.ROUTINE)
    pregnancy_status = forms.ChoiceField(choices=PregnancyStatus.choices, required=False)
    clinical_indication = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)
    scheduled_at = forms.DateTimeField(required=False, widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
                                       input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"])

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the centers this user may book into; with a single choice the field is preselected and hidden.
        centers = Center.objects.filter(is_active=True)
        if user is not None and user.role != "admin":
            centers = centers.filter(pk__in=user.center_ids)
        self.fields["center"].queryset = centers
        if centers.count() == 1:
            self.fields["center"].initial = centers.first().pk
            self.fields["center"].widget = forms.HiddenInput()
            self.fields["center"].required = False
            self.only_center = centers.first()
        self.fields["procedure"].queryset = Procedure.objects.filter(is_active=True).order_by("name")

    def clean_center(self):
        return self.cleaned_data.get("center") or getattr(self, "only_center", None)

    def clean_patient_mrn(self):
        mrn = self.cleaned_data["patient_mrn"].strip().upper()
        patient = Patient.objects.filter(mrn=mrn).first()
        if patient is None:
            raise forms.ValidationError("No patient with that MRN. Register the patient first.")
        self.patient = patient
        return mrn
