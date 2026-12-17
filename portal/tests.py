from datetime import timedelta

from django.test import Client, TestCase
from django.utils import timezone

from common.testing import make_world
from orders import services as order_services
from patients.models import Patient
from portal.status import estimated_ready_at
from reporting import services as report_services


class PortalTests(TestCase):
    def setUp(self):
        self.u, self.patient, self.proc = make_world()
        self.patient.email = "pat@example.test"
        self.patient.mrn = "MRNSECRET1"
        self.patient.save()

    def login(self, email="pat@example.test"):
        c = Client()
        self.assertRedirects(c.post("/patient/login/", {"email": email}), "/patient/verify/")
        r = c.post("/patient/verify/", {"code": "9999"})
        return c, r

    def order(self, **kw):
        return order_services.create_order(actor=self.u["front_desk"], patient=self.patient, procedure=self.proc, **kw)

    def sign(self, order, text="All clear."):
        order_services.assign_order(actor=self.u["staff"], order_id=order.pk, radiologist_id=self.u["radiologist"].pk)
        report_services.save_draft(actor=self.u["radiologist"], order_id=order.pk, sections={"findings": text, "impression": text})
        report_services.sign(actor=self.u["radiologist"], order_id=order.pk)

    def test_login_and_empty_state(self):
        c, r = self.login()
        self.assertRedirects(r, "/patient/", fetch_redirect_response=False)
        page = c.get("/patient/")
        self.assertContains(page, "No exams yet")
        self.assertContains(page, "Hello, A")

    def test_wrong_code_and_unknown_email_look_alike(self):
        c = Client()
        c.post("/patient/login/", {"email": "pat@example.test"})
        self.assertContains(c.post("/patient/verify/", {"code": "1111"}), "Check it and try again")
        c2, r = self.login("nobody@example.test")  # unknown email: same page, but the code never works
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Check it and try again")
        self.assertRedirects(Client().get("/patient/"), "/patient/login/")

    def test_processing_shows_eta_and_nothing_clinical(self):
        o = self.order(priority="urgent", clinical_indication="SECRET INDICATION")
        order_services.assign_order(actor=self.u["staff"], order_id=o.pk, radiologist_id=self.u["radiologist"].pk)
        c, _ = self.login()
        home = c.get("/patient/")
        self.assertContains(home, "Processing")
        self.assertContains(home, "Estimated ready")
        page = c.get(f"/patient/exams/{o.pk}/")
        self.assertContains(page, "Processing")
        self.assertNotContains(page, "Your report")
        for leaked in (o.accession_number, "MRNSECRET1", "SECRET INDICATION", "radiologist@example.test", "1980"):
            self.assertNotContains(page, leaked)
            self.assertNotContains(home, leaked)

    def test_ready_shows_report_only_when_signed(self):
        o = self.order()
        order_services.assign_order(actor=self.u["staff"], order_id=o.pk, radiologist_id=self.u["radiologist"].pk)
        report_services.save_draft(actor=self.u["radiologist"], order_id=o.pk, sections={"findings": "DRAFT TEXT"})
        c, _ = self.login()
        self.assertNotContains(c.get(f"/patient/exams/{o.pk}/"), "DRAFT TEXT")  # drafts never leave the building
        report_services.save_draft(actor=self.u["radiologist"], order_id=o.pk, sections={"findings": "Final.", "impression": "Normal."})
        report_services.sign(actor=self.u["radiologist"], order_id=o.pk)
        page = c.get(f"/patient/exams/{o.pk}/")
        self.assertContains(page, "Report ready")
        self.assertContains(page, "Final.")
        self.assertNotContains(page, o.accession_number)
        # an amendment in progress keeps showing the signed version
        report_services.amend(actor=self.u["radiologist"], order_id=o.pk, reason="typo")
        report_services.save_draft(actor=self.u["radiologist"], order_id=o.pk, sections={"findings": "UNSIGNED EDIT"})
        page = c.get(f"/patient/exams/{o.pk}/")
        self.assertContains(page, "Final.")
        self.assertNotContains(page, "UNSIGNED EDIT")

    def test_overdue_message(self):
        o = self.order()
        type(o).objects.filter(pk=o.pk).update(created_at=timezone.now() - timedelta(days=3))
        c, _ = self.login()
        self.assertContains(c.get("/patient/"), "longer than usual")

    def test_eta_by_priority(self):
        a, b = self.order(priority="stat"), self.order(priority="routine")
        self.assertLess(estimated_ready_at(a), estimated_ready_at(b))
        self.assertEqual(estimated_ready_at(b).minute, 0)

    def test_cannot_open_someone_elses_exam(self):
        other = Patient.objects.create(mrn="M2", first_name="C", last_name="D", date_of_birth="1990-01-01", email="other@example.test")
        o = order_services.create_order(actor=self.u["front_desk"], patient=other, procedure=self.proc)
        c, _ = self.login()
        self.assertEqual(c.get(f"/patient/exams/{o.pk}/").status_code, 404)

    def test_logout(self):
        c, _ = self.login()
        c.post("/patient/logout/")
        self.assertRedirects(c.get("/patient/"), "/patient/login/")

    def test_secure_link_page_has_no_internal_details(self):
        from sharing import services as share_services
        o = self.order()
        self.sign(o, "Link report.")
        _, raw = share_services.create_share_link(actor=self.u["staff"], order_id=o.pk)
        page = Client().get(f"/r/{raw}/")
        self.assertContains(page, "Link report.")
        self.assertContains(page, "Report ready")
        for leaked in (o.accession_number, "MRNSECRET1", "radiologist@example.test"):
            self.assertNotContains(page, leaked)
