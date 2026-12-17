from django.test import Client, TestCase

from common.testing import make_world
from orders.models import Order


class UIFlowTests(TestCase):
    def setUp(self):
        self.u, self.patient, self.proc = make_world()

    def login(self, role):
        c = Client()
        self.assertContains(c.get("/"), "Send code")
        r = c.post("/", {"email": self.u[role].email})
        self.assertRedirects(r, "/login/verify/")
        r = c.post("/login/verify/", {"code": "9999"})
        self.assertRedirects(r, "/orders/", fetch_redirect_response=False)
        return c

    def test_anonymous_redirected_to_login_with_next(self):
        r = Client().get("/orders/5/")
        self.assertRedirects(r, "/?next=/orders/5/", fetch_redirect_response=False)

    def test_error_pages_are_branded(self):
        self.assertContains(Client().get("/r/nope/"), "find that page", status_code=404)

    def test_wrong_code(self):
        c = Client()
        c.post("/", {"email": self.u["staff"].email})
        self.assertContains(c.post("/login/verify/", {"code": "1111"}), "Invalid or expired")

    def test_end_to_end_ui(self):
        desk = self.login("front_desk")
        r = desk.post("/orders/new/", {"patient_mrn": "M1", "procedure": self.proc.pk, "priority": "routine"})
        order = Order.objects.get()
        self.assertRedirects(r, f"/orders/{order.pk}/", fetch_redirect_response=False)
        self.assertContains(desk.get("/orders/?q=M1"), order.accession_number)
        self.assertEqual(desk.get("/admin/").status_code, 302)

        staff = self.login("staff")
        self.assertContains(staff.get(f"/orders/{order.pk}/"), "Select a radiologist")
        staff.post(f"/orders/{order.pk}/assign/", {"radiologist": self.u["radiologist"].pk})
        order.refresh_from_db()
        self.assertEqual(order.status, "assigned")

        rad = self.login("radiologist")
        self.assertContains(rad.get("/orders/"), order.accession_number)
        self.assertContains(rad.get(f"/orders/{order.pk}/report/"), "Findings")
        rad.post(f"/orders/{order.pk}/report/", {"action": "sign", "section_findings": "Clear.", "section_impression": "Normal."})
        order.refresh_from_db()
        self.assertEqual(order.status, "signed")
        self.assertContains(rad.get(f"/orders/{order.pk}/report/"), "Start amendment")
        rad.post(f"/orders/{order.pk}/report/", {"action": "amend", "reason": "Typo"})
        self.assertContains(rad.get(f"/orders/{order.pk}/report/"), "Reason: Typo")

        r = staff.post(f"/orders/{order.pk}/share/")
        page = staff.get(f"/orders/{order.pk}/")
        self.assertContains(page, "/r/")
        self.assertNotContains(staff.get(f"/orders/{order.pk}/"), "shown only once")  # one-time display

    def test_role_walls(self):
        rad = self.login("radiologist")
        self.assertEqual(rad.get("/orders/new/").status_code, 403)
        self.assertEqual(rad.get("/patients/").status_code, 403)
        self.assertEqual(rad.post("/orders/1/assign/", {}).status_code, 403)
        order = Order.objects.create(accession_number="A1", patient=self.patient, procedure=self.proc, center=self.u["front_desk"].centers.get())
        self.assertEqual(rad.get(f"/orders/{order.pk}/").status_code, 404)  # not assigned to them
        desk = self.login("front_desk")
        self.assertEqual(desk.get(f"/orders/{order.pk}/report/").status_code, 403)
