from django.test import Client, TestCase

from common.testing import client_for, make_center, make_world
from orders import services as order_services
from orders.models import Order
from reporting import services as report_services


class CenterIsolationTests(TestCase):
    """Two imaging centers on one platform: staff of one never see or touch the other's orders."""

    def setUp(self):
        self.u, self.patient, self.proc = make_world()  # everyone works at MAIN
        from accounts.models import User
        self.main = self.u["front_desk"].centers.get()
        mk = lambda name, role: User.objects.create(username=name, email=f"{name}@example.test", role=role)
        self.desk_b, self.staff_b = mk("desk_b", "front_desk"), mk("staff_b", "staff")
        self.rad_b = mk("rad_b", "radiologist")
        self.b = make_center("B", self.desk_b, self.staff_b, self.rad_b)
        self.order_a = order_services.create_order(actor=self.u["front_desk"], patient=self.patient, procedure=self.proc)
        self.order_b = order_services.create_order(actor=self.desk_b, patient=self.patient, procedure=self.proc)  # patients are global

    def ids(self, user, qs=""):
        return {r["id"] for r in client_for(user).get("/api/v1/orders/" + qs).data["results"]}

    def test_orders_are_tagged_with_the_users_only_center(self):
        self.assertEqual(self.order_a.center, self.main)
        self.assertEqual(self.order_b.center, self.b)

    def test_lists_are_scoped_to_my_center(self):
        self.assertEqual(self.ids(self.u["staff"]), {self.order_a.pk})
        self.assertEqual(self.ids(self.staff_b), {self.order_b.pk})
        self.assertEqual(self.ids(self.u["admin"]), {self.order_a.pk, self.order_b.pk})  # platform admin sees all
        self.assertEqual(self.ids(self.u["admin"], f"?center={self.b.pk}"), {self.order_b.pk})

    def test_other_centers_order_is_invisible_and_untouchable(self):
        c = client_for(self.u["staff"])
        self.assertEqual(c.get(f"/api/v1/orders/{self.order_b.pk}/").status_code, 404)
        self.assertEqual(client_for(self.u["front_desk"]).patch(f"/api/v1/orders/{self.order_b.pk}/", {"priority": "stat"}, format="json").status_code, 403)
        self.assertEqual(c.post(f"/api/v1/orders/{self.order_b.pk}/assign/", {"radiologist": self.rad_b.pk}, format="json").status_code, 403)
        self.assertEqual(client_for(self.u["front_desk"]).post(f"/api/v1/orders/{self.order_b.pk}/cancel/", {}, format="json").status_code, 403)
        web = Client(); web.post("/", {"email": self.u["staff"].email}); web.post("/login/verify/", {"code": "9999"})
        self.assertEqual(web.get(f"/orders/{self.order_b.pk}/").status_code, 404)
        self.assertEqual(web.get(f"/orders/{self.order_b.pk}/report/").status_code, 404)

    def test_cannot_book_into_a_center_you_do_not_work_at(self):
        r = client_for(self.desk_b).post("/api/v1/orders/", {"patient": self.patient.pk, "procedure": self.proc.pk, "center": self.main.pk}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_center_must_be_chosen_when_ambiguous(self):
        self.desk_b.centers.add(self.main); self.desk_b.__dict__.pop("center_ids", None)
        r = client_for(self.desk_b).post("/api/v1/orders/", {"patient": self.patient.pk, "procedure": self.proc.pk}, format="json")
        self.assertEqual((r.status_code, r.data["code"]), (400, "center_required"))
        r = client_for(self.desk_b).post("/api/v1/orders/", {"patient": self.patient.pk, "procedure": self.proc.pk, "center": self.main.pk}, format="json")
        self.assertEqual(r.status_code, 201)
        r = client_for(self.u["admin"]).post("/api/v1/orders/", {"patient": self.patient.pk, "procedure": self.proc.pk}, format="json")
        self.assertEqual(r.data["code"], "center_required")  # admin with two centers must choose too

    def test_radiologist_must_work_at_the_orders_center(self):
        staff = client_for(self.staff_b)
        r = staff.post(f"/api/v1/orders/{self.order_b.pk}/assign/", {"radiologist": self.u["radiologist"].pk}, format="json")
        self.assertEqual((r.status_code, r.data["code"]), (400, "invalid_assignee"))
        self.assertEqual(staff.post(f"/api/v1/orders/{self.order_b.pk}/assign/", {"radiologist": self.rad_b.pk}, format="json").status_code, 200)
        names = {x["email"] for x in staff.get("/api/v1/radiologists/").data}
        self.assertEqual(names, {self.rad_b.email})  # the assign list only offers radiologists at my center

    def test_teleradiologist_works_across_centers(self):
        rad = self.u["radiologist"]; make_center("C", rad)
        rad.centers.add(self.b); rad.__dict__.pop("center_ids", None)
        order_services.assign_order(actor=self.staff_b, order_id=self.order_b.pk, radiologist_id=rad.pk)
        order_services.assign_order(actor=self.u["staff"], order_id=self.order_a.pk, radiologist_id=rad.pk)
        self.assertEqual(self.ids(rad), {self.order_a.pk, self.order_b.pk})
        report_services.save_draft(actor=rad, order_id=self.order_b.pk, sections={"findings": "ok", "impression": "ok"})
        # leaving a center removes access to its work
        rad.centers.remove(self.b); rad.__dict__.pop("center_ids", None)
        self.assertEqual(self.ids(rad), {self.order_a.pk})

    def test_other_centers_report_is_not_readable(self):
        order_services.assign_order(actor=self.staff_b, order_id=self.order_b.pk, radiologist_id=self.rad_b.pk)
        report_services.save_draft(actor=self.rad_b, order_id=self.order_b.pk, sections={"findings": "x"})
        self.assertEqual(client_for(self.u["staff"]).get(f"/api/v1/orders/{self.order_b.pk}/report/").status_code, 403)
        self.assertEqual(client_for(self.staff_b).get(f"/api/v1/orders/{self.order_b.pk}/report/").status_code, 200)

    def test_patient_page_lists_only_my_centers_orders(self):
        web = Client(); web.post("/", {"email": self.u["staff"].email}); web.post("/login/verify/", {"code": "9999"})
        page = web.get(f"/patients/{self.patient.pk}/")
        self.assertContains(page, self.order_a.accession_number)
        self.assertNotContains(page, self.order_b.accession_number)

    def test_ui_shows_center_column_only_when_it_matters(self):
        web = Client(); web.post("/", {"email": self.u["staff"].email}); web.post("/login/verify/", {"code": "9999"})
        self.assertNotContains(web.get("/orders/"), "All centers")
        admin = Client(); admin.post("/", {"email": self.u["admin"].email}); admin.post("/login/verify/", {"code": "9999"})
        page = admin.get("/orders/")
        self.assertContains(page, "All centers"); self.assertContains(page, "B Imaging")

    def test_patients_remain_global(self):
        self.assertEqual(self.patient.orders.count(), 2)  # one patient, orders at two centers
        self.assertEqual(len(client_for(self.staff_b).get("/api/v1/patients/?q=M1").data["results"]), 1)

    def test_portal_shows_the_center_name(self):
        self.patient.email = "pat@example.test"; self.patient.save()
        c = Client(); c.post("/patient/login/", {"email": "pat@example.test"}); c.post("/patient/verify/", {"code": "9999"})
        page = c.get("/patient/")
        self.assertContains(page, "Main Imaging"); self.assertContains(page, "B Imaging")
