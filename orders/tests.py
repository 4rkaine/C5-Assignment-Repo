from django.test import TestCase

from catalog.models import Procedure
from common.errors import Conflict
from common.testing import client_for, make_world
from orders import services
from reporting.models import ReportVersion
from reporting.tasks import archive_stale_reports
from rest_framework.test import APIClient


class WorkflowTests(TestCase):
    def setUp(self):
        self.u, self.patient, self.proc = make_world()
        self.desk, self.staff = client_for(self.u["front_desk"]), client_for(self.u["staff"])
        self.rad, self.rad2 = client_for(self.u["radiologist"]), client_for(self.u["rad2"])

    def _order(self):
        r = self.desk.post("/api/v1/orders/", {"patient": self.patient.pk, "procedure": self.proc.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.data["id"]

    def _assign(self, oid):
        r = self.staff.post(f"/api/v1/orders/{oid}/assign/", {"radiologist": self.u["radiologist"].pk}, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_full_flow(self):
        oid = self._order()
        self.assertEqual(len(self.staff.get("/api/v1/orders/?status=ordered&q=M1").data["results"]), 1)
        self._assign(oid)
        d = self.rad.put(f"/api/v1/orders/{oid}/report/draft/", {"sections": {"findings": "Normal."}}, format="json")
        self.assertEqual(d.status_code, 200, d.content)
        self.assertIn("impression", d.data["sections"])
        s = self.rad.post(f"/api/v1/orders/{oid}/report/sign/")
        self.assertEqual(s.data["status"], "signed")
        v = ReportVersion.objects.get(number=1)
        v.sections = {"findings": "tampered"}
        with self.assertRaises(Conflict):
            v.save()
        self.assertEqual(self.rad.post(f"/api/v1/orders/{oid}/report/amend/", {"reason": ""}, format="json").status_code, 400)
        self.assertEqual(self.rad.post(f"/api/v1/orders/{oid}/report/amend/", {"reason": "Typo"}, format="json").data["number"], 2)
        self.rad.put(f"/api/v1/orders/{oid}/report/draft/", {"sections": {"findings": "Normal study."}}, format="json")
        self.rad.post(f"/api/v1/orders/{oid}/report/sign/")
        vs = self.rad.get(f"/api/v1/orders/{oid}/report/versions/").data
        self.assertEqual([x["number"] for x in vs], [1, 2])
        self.assertEqual(vs[0]["sections"]["findings"], "Normal.")
        self.assertEqual(self.staff.get(f"/api/v1/orders/{oid}/").data["status"], "amended")
        sl = self.staff.post(f"/api/v1/orders/{oid}/share-links/", {}, format="json")
        self.assertEqual(sl.status_code, 201)
        token = sl.data["url"].rstrip("/").rsplit("/", 1)[1]
        self.assertNotIn("token_hash", sl.data)
        anon = APIClient()
        page = anon.get(f"/r/{token}/")
        self.assertContains(page, "Normal study.")
        self.assertEqual(page["Referrer-Policy"], "no-referrer")
        self.assertEqual(anon.get("/r/bogus/").status_code, 404)
        self.staff.post(f"/api/v1/share-links/{sl.data['id']}/revoke/")
        self.assertEqual(anon.get(f"/r/{token}/").status_code, 404)
        actions = [e["action"] for e in self.staff.get(f"/api/v1/orders/{oid}/history/").data]
        for expected in ("order.created", "order.assigned", "report.signed", "report.amendment_started", "share_link.accessed"):
            self.assertIn(expected, actions)

    def test_illegal_transitions(self):
        oid = self._order()
        self.assertEqual(self.rad.post(f"/api/v1/orders/{oid}/report/sign/").status_code, 403)  # not assigned to them
        self.assertEqual(self.staff.post(f"/api/v1/orders/{oid}/share-links/", {}, format="json").status_code, 409)
        self.desk.post(f"/api/v1/orders/{oid}/cancel/", {"reason": "dup"}, format="json")
        self.assertEqual(self.staff.post(f"/api/v1/orders/{oid}/assign/", {"radiologist": self.u["radiologist"].pk}, format="json").status_code, 409)

    def test_pregnancy_rule_and_assignee_must_be_radiologist(self):
        self.proc.requires_pregnancy_check = True
        self.proc.save()
        self.patient.sex = "F"
        self.patient.save()
        r = self.desk.post("/api/v1/orders/", {"patient": self.patient.pk, "procedure": self.proc.pk}, format="json")
        self.assertEqual(r.data["code"], "pregnancy_check_required")
        Procedure.objects.update(requires_pregnancy_check=False)
        oid = self._order()
        r = self.staff.post(f"/api/v1/orders/{oid}/assign/", {"radiologist": self.u["front_desk"].pk}, format="json")
        self.assertEqual(r.data["code"], "invalid_assignee")

    def test_archive_task(self):
        self.assertEqual(archive_stale_reports(), 0)


class SearchTests(TestCase):
    """Search resolves by term shape; active orders first; names and MRNs are stored uppercase."""

    def setUp(self):
        from common.testing import make_world
        from patients.models import Patient
        self.u, self.patient, self.proc = make_world()
        self.client_ = client_for(self.u["staff"])
        self.o = services.create_order(actor=self.u["front_desk"], patient=self.patient, procedure=self.proc)
        self.smith = Patient.objects.create(mrn="x77", first_name="john ", last_name=" smith", date_of_birth="1970-01-01")
        self.o2 = services.create_order(actor=self.u["front_desk"], patient=self.smith, procedure=self.proc)

    def ids(self, qs):
        return {r["id"] for r in self.client_.get("/api/v1/orders/" + qs).data["results"]}

    def test_fields_stored_uppercase(self):
        self.smith.refresh_from_db()
        self.assertEqual((self.smith.mrn, self.smith.first_name, self.smith.last_name), ("X77", "JOHN", "SMITH"))

    def test_search_is_case_insensitive_by_shape(self):
        self.assertEqual(self.ids("?q=x77"), {self.o2.pk})                       # MRN
        self.assertEqual(self.ids(f"?q={self.o.accession_number.lower()}"), {self.o.pk})  # accession
        self.assertEqual(self.ids("?q=smi"), {self.o2.pk})                       # last-name prefix
        self.assertEqual(self.ids("?q=joh"), {self.o2.pk})                       # first-name prefix
        self.assertEqual(self.ids("?q=Smith, John"), {self.o2.pk})               # "Last, First"
        self.assertEqual(self.ids("?q=john smith"), {self.o2.pk})                # "First Last"
        self.assertEqual(self.ids("?q=smith zed"), set())
        self.assertEqual(self.ids("?q=s"), set())                                # too short to be useful

    def test_active_first_then_history(self):
        from orders.models import Order
        Order.objects.filter(pk=self.o2.pk).update(status="signed")
        self.assertEqual(self.ids("?q=smith"), set())                            # completed: not in the active set
        self.assertEqual(self.ids("?q=smith&scope=all"), {self.o2.pk})           # but findable in history
        self.assertEqual(self.ids("?q=smith&status=signed"), {self.o2.pk})       # or by an explicit status
        self.assertEqual(self.client_.get(f"/api/v1/orders/{self.o2.pk}/").status_code, 200)  # by id: any status

    def test_ui_offers_history_when_nothing_active_matches(self):
        from orders.models import Order
        Order.objects.filter(pk=self.o2.pk).update(status="signed")
        from django.test import Client
        c = Client(); c.post("/", {"email": self.u["staff"].email}); c.post("/login/verify/", {"code": "9999"})
        page = c.get("/orders/?q=smith")
        self.assertContains(page, "search all history")
        self.assertContains(c.get("/orders/?q=smith&scope=all"), "SMITH")

    def test_duplicate_mrn_differing_only_in_case_is_rejected(self):
        staff = client_for(self.u["front_desk"])
        r = staff.post("/api/v1/patients/", {"mrn": "x77", "first_name": "a", "last_name": "b", "date_of_birth": "1990-01-01"}, format="json")
        self.assertEqual(r.status_code, 400)
