from django.core.management import call_command
from django.test import TestCase

from catalog.models import Procedure, ReportTemplate
from common.errors import DomainError
from common.testing import make_world
from orders import services as order_services
from reporting import services as report_services


class SeedTests(TestCase):
    def test_seed_is_idempotent_and_links_procedures(self):
        call_command("seed_procedures", verbosity=0)
        n_versions = sum(t.versions.count() for t in ReportTemplate.objects.all())
        call_command("seed_procedures", verbosity=0)  # re-run adds nothing
        self.assertEqual(n_versions, sum(t.versions.count() for t in ReportTemplate.objects.all()))
        p = Procedure.objects.get(code="CT-BRAIN")
        self.assertEqual(p.default_template.key, "ct-brain")
        self.assertIn("[___]", p.default_template.latest_version().sections[2]["default_text"])

    def test_cannot_sign_with_placeholders_left(self):
        u, patient, _ = make_world()
        call_command("seed_templates", verbosity=0)  # adds a placeholder version to the existing ct-brain template
        call_command("seed_procedures", verbosity=0)
        proc = Procedure.objects.get(code="CT-BRAIN")
        order = order_services.create_order(actor=u["front_desk"], patient=patient, procedure=proc)
        order_services.assign_order(actor=u["staff"], order_id=order.pk, radiologist_id=u["radiologist"].pk)
        draft = report_services.save_draft(actor=u["radiologist"], order_id=order.pk, sections={})
        self.assertIn("[___]", draft.sections["findings"])  # prefilled from the template
        with self.assertRaises(DomainError) as cm:
            report_services.sign(actor=u["radiologist"], order_id=order.pk)
        self.assertEqual(cm.exception.code, "placeholders_remaining")
        report_services.save_draft(actor=u["radiologist"], order_id=order.pk, sections={
            k: "Normal." for k in draft.sections})
        self.assertEqual(report_services.sign(actor=u["radiologist"], order_id=order.pk).status, "signed")
