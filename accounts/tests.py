from django.test import TestCase
from rest_framework.test import APIClient

from common.testing import client_for, make_world


class OTPAuthTests(TestCase):
    def setUp(self):
        self.u, self.patient, self.proc = make_world()
        self.c = APIClient()

    def test_login_with_fixed_code(self):
        self.assertEqual(self.c.get("/api/v1/auth/me/").status_code, 403)
        self.assertEqual(self.c.post("/api/v1/auth/otp/request/", {"email": "staff@example.test"}, format="json").status_code, 202)
        # unknown email looks identical
        self.assertEqual(self.c.post("/api/v1/auth/otp/request/", {"email": "nobody@example.test"}, format="json").status_code, 202)
        bad = self.c.post("/api/v1/auth/otp/verify/", {"email": "staff@example.test", "code": "0000"}, format="json")
        self.assertEqual(bad.status_code, 400)
        ok = self.c.post("/api/v1/auth/otp/verify/", {"email": "Staff@Example.test", "code": "9999"}, format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertEqual(self.c.get("/api/v1/auth/me/").data["role"], "staff")
        # code is single-use
        self.c.post("/api/v1/auth/logout/")
        self.assertEqual(self.c.post("/api/v1/auth/otp/verify/", {"email": "staff@example.test", "code": "9999"}, format="json").status_code, 400)

    def test_lockout_after_failed_attempts(self):
        self.c.post("/api/v1/auth/otp/request/", {"email": "staff@example.test"}, format="json")
        for _ in range(5):
            self.c.post("/api/v1/auth/otp/verify/", {"email": "staff@example.test", "code": "1"}, format="json")
        r = self.c.post("/api/v1/auth/otp/verify/", {"email": "staff@example.test", "code": "9999"}, format="json")
        self.assertEqual(r.status_code, 400)


class RBACTests(TestCase):
    def setUp(self):
        self.u, self.patient, self.proc = make_world()
        self.c = {k: client_for(v) for k, v in self.u.items()}

    def test_unauthenticated_denied(self):
        for url in ("/api/v1/orders/", "/api/v1/patients/", "/api/v1/audit-events/"):
            self.assertIn(APIClient().get(url).status_code, (401, 403))

    def test_role_gates(self):
        body = {"patient": self.patient.pk, "procedure": self.proc.pk}
        self.assertEqual(self.c["staff"].post("/api/v1/orders/", body, format="json").status_code, 403)
        self.assertEqual(self.c["radiologist"].post("/api/v1/orders/", body, format="json").status_code, 403)
        oid = self.c["front_desk"].post("/api/v1/orders/", body, format="json").data["id"]
        self.assertEqual(self.c["front_desk"].post(f"/api/v1/orders/{oid}/assign/", {"radiologist": self.u["radiologist"].pk}, format="json").status_code, 403)
        self.assertEqual(self.c["front_desk"].get("/api/v1/audit-events/").status_code, 403)
        self.assertEqual(self.c["admin"].get("/api/v1/audit-events/").status_code, 200)
        self.assertEqual(self.c["staff"].post("/api/v1/procedures/", {"code": "X", "name": "X", "modality": "CT"}, format="json").status_code, 403)
        self.assertEqual(self.c["admin"].post("/api/v1/procedures/", {"code": "X", "name": "X", "modality": "CT"}, format="json").status_code, 201)
        self.assertEqual(self.c["radiologist"].get("/api/v1/procedures/").status_code, 200)
        self.assertEqual(self.c["front_desk"].get(f"/api/v1/orders/{oid}/report/").status_code, 403)

    def test_radiologist_sees_only_assigned(self):
        body = {"patient": self.patient.pk, "procedure": self.proc.pk}
        a = self.c["front_desk"].post("/api/v1/orders/", body, format="json").data["id"]
        b = self.c["front_desk"].post("/api/v1/orders/", body, format="json").data["id"]
        self.c["staff"].post(f"/api/v1/orders/{a}/assign/", {"radiologist": self.u["radiologist"].pk}, format="json")
        self.c["staff"].post(f"/api/v1/orders/{b}/assign/", {"radiologist": self.u["rad2"].pk}, format="json")
        rad = self.c["radiologist"]
        self.assertEqual([o["id"] for o in rad.get("/api/v1/orders/").data["results"]], [a])
        self.assertEqual(rad.get(f"/api/v1/orders/{b}/").status_code, 404)
        # not their order: cannot write, sign or read its report
        self.assertEqual(rad.put(f"/api/v1/orders/{b}/report/draft/", {"sections": {"findings": "x"}}, format="json").status_code, 403)
        self.assertEqual(rad.get(f"/api/v1/orders/{b}/report/").status_code, 403)
        self.assertEqual(self.c["rad2"].put(f"/api/v1/orders/{a}/report/draft/", {"sections": {"findings": "x"}}, format="json").status_code, 403)
        # admin/staff cannot author clinical content
        self.assertEqual(self.c["admin"].put(f"/api/v1/orders/{a}/report/draft/", {"sections": {"findings": "x"}}, format="json").status_code, 403)
        # patient data limited to assigned orders
        self.assertEqual(len(rad.get("/api/v1/patients/").data["results"]), 1)
        self.assertEqual(self.c["rad2"].get(f"/api/v1/patients/{self.patient.pk}/").status_code, 200)
        self.assertEqual(rad.post("/api/v1/patients/", {}, format="json").status_code, 403)
