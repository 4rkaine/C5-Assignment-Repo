"""
Bulk-seed realistic data for load testing.

    python manage.py seed_loadtest                       # 1,000,000 orders, 300,000 patients, 100 users
    python manage.py seed_loadtest --orders 20000 --patients 6000   # small smoke run
    python manage.py seed_loadtest --reset               # delete load-test data first

Everything it creates is recognisable and removable:
  centers   LT1 ... LT5  "Load Test Center N"
  users     lt-<role>-NN@loadtest.test   (role: rad 50, desk 25, staff 20, admin 5 by default)
            radiologists work at every center; desk/staff at one each (round-robin); admins are platform-wide
  patients  mrn  LTP-0000001 ...
  orders    accession  LT-0000000001 ...
Safe to re-run: it tops up to the requested totals instead of duplicating.
"""
import random
from datetime import date, timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import F, Value
from django.db.models.functions import Mod
from django.utils import timezone

from accounts.models import Role, User
from centers.models import Center
from catalog.models import Procedure
from orders.models import Order
from patients.models import Patient

FIRST = ("James Mary Robert Patricia John Jennifer Michael Linda David Elizabeth William Barbara Richard Susan Joseph "
         "Jessica Thomas Sarah Charles Karen Daniel Nancy Matthew Lisa Anthony Betty Mark Sandra Donald Ashley Steven "
         "Emily Paul Kimberly Andrew Donna Joshua Michelle Kenneth Carol Kevin Amanda Brian Melissa George Deborah "
         "Priya Arjun Wei Mei Omar Fatima Luca Sofia Mateo Aiko Chen Yusuf Ananya Ravi Isabel Hiro Nia Kofi").upper().split()
LAST = ("Smith Johnson Williams Brown Jones Garcia Miller Davis Rodriguez Martinez Hernandez Lopez Gonzalez Wilson "
        "Anderson Thomas Taylor Moore Jackson Martin Lee Perez Thompson White Harris Sanchez Clark Ramirez Lewis "
        "Robinson Walker Young Allen King Wright Scott Torres Nguyen Hill Flores Green Adams Nelson Baker Hall "
        "Rivera Campbell Mitchell Carter Roberts Patel Kumar Singh Khan Chen Wang Li Kim Park Tanaka Sato Ali "
        "Hussain Ahmed Cohen Silva Santos Costa Rossi Russo Muller Schmidt Novak Ivanov Okafor Mensah").upper().split()
INDICATIONS = ["Headache", "Abdominal pain", "Follow-up", "Trauma", "Chest pain", "Shortness of breath",
               "Back pain", "Weight loss", "Fall", "Cough", "Pre-operative assessment", "Known malignancy, restaging"]

# i % 100 -> status. Mostly historical signed work; a realistic live queue on top.
def status_for(i):
    r = i % 100
    if r < 4:
        return "ordered"
    if r < 7:
        return "assigned"
    if r < 10:
        return "reporting"
    if r < 12:
        return "cancelled"
    if r == 12:
        return "amended"
    return "signed"


def priority_for(i):
    r = (i // 3 + i) % 20  # decorrelated from status
    return "stat" if r == 0 else "urgent" if r < 4 else "routine"


class Command(BaseCommand):
    help = "Bulk-seed patients, orders and load-test users for scale testing."

    def add_arguments(self, p):
        p.add_argument("--orders", type=int, default=1_000_000)
        p.add_argument("--patients", type=int, default=300_000)
        p.add_argument("--rads", type=int, default=50)
        p.add_argument("--desk", type=int, default=25)
        p.add_argument("--staff", type=int, default=20)
        p.add_argument("--admins", type=int, default=5)
        p.add_argument("--centers", type=int, default=5, help="Imaging centers to spread orders and staff over.")
        p.add_argument("--years", type=int, default=3, help="Spread created_at over this many years.")
        p.add_argument("--batch", type=int, default=10_000)
        p.add_argument("--respread", action="store_true", help="Re-assign every load-test order to a center (decorrelated from status).")
        p.add_argument("--reset", action="store_true", help="Delete previous load-test data first.")

    def handle(self, *a, **o):
        if connection.vendor == "sqlite":
            self.stdout.write("Note: SQLite detected - fine for a smoke run, not for a real measurement.")
        call_command("seed_procedures", verbosity=0)  # procedures + templates
        if o["reset"]:
            self.reset()
        center_ids = self.centers(o)
        users = self.users(o, center_ids)
        patient_ids = self.patients(o)
        self.orders(o, users, patient_ids, center_ids)
        with connection.cursor() as c:  # fresh planner statistics, as a real database would have
            for table in (Order._meta.db_table, Patient._meta.db_table, User._meta.db_table):
                c.execute(f"ANALYZE {table}")
        self.stdout.write(self.style.SUCCESS(
            f"Done. orders={Order.objects.count():,} patients={Patient.objects.count():,} "
            f"users={User.objects.filter(email__endswith='@loadtest.test').count()}  "
            "Load-test logins: lt-rad-01@loadtest.test ... code 9999."))

    # -- pieces -------------------------------------------------------------
    def reset(self):
        self.stdout.write("Deleting previous load-test data ...")
        with transaction.atomic():
            Order.objects.filter(accession_number__startswith="LT-").delete()
            Patient.objects.filter(mrn__startswith="LTP-").delete()
            User.objects.filter(email__endswith="@loadtest.test").delete()
            Center.objects.filter(code__startswith="LT").delete()

    def centers(self, o):
        ids = [Center.objects.get_or_create(code=f"LT{n}", defaults={"name": f"Load Test Center {n}"})[0].pk for n in range(1, o["centers"] + 1)]
        return ids

    def users(self, o, center_ids):
        spec = [("rad", Role.RADIOLOGIST, o["rads"]), ("desk", Role.FRONT_DESK, o["desk"]),
                ("staff", Role.STAFF, o["staff"]), ("admin", Role.ADMIN, o["admins"])]
        rads = []
        for short, role, n in spec:
            for k in range(1, n + 1):
                email = f"lt-{short}-{k:02d}@loadtest.test"
                u, _ = User.objects.get_or_create(email=email, defaults={"username": email.split("@")[0], "role": role})
                u.centers.set(center_ids if short == "rad" else [] if short == "admin" else [center_ids[(k - 1) % len(center_ids)]])
                if short == "rad":
                    rads.append(u.pk)
        return rads

    def patients(self, o):
        have = Patient.objects.filter(mrn__startswith="LTP-").count()
        target = o["patients"]
        if have < target:
            self.stdout.write(f"Creating {target - have:,} patients ...")
            rnd = random.Random(1)
            today = date.today()
            now = timezone.now()
            f = Patient._meta.get_field("created_at"), Patient._meta.get_field("updated_at")
            for fld in f:  # keep our own timestamps
                fld.auto_now_add = fld.auto_now = False
            batch = []
            for n in range(have + 1, target + 1):
                batch.append(Patient(
                    mrn=f"LTP-{n:07d}", first_name=rnd.choice(FIRST), last_name=rnd.choice(LAST),
                    date_of_birth=today - timedelta(days=rnd.randint(365, 365 * 95)),
                    sex=rnd.choice("FMFMO"), phone=f"+1555{rnd.randint(1000000, 9999999)}",
                    email=f"lt{n}@patients.test" if n % 10 == 0 else "", created_at=now, updated_at=now))
                if len(batch) >= o["batch"]:
                    Patient.objects.bulk_create(batch)
                    batch = []
                    self.stdout.write(f"  patients {n:,}/{target:,}")
            if batch:
                Patient.objects.bulk_create(batch)
        return list(Patient.objects.filter(mrn__startswith="LTP-").order_by("id").values_list("id", flat=True))

    def orders(self, o, rads, patient_ids, center_ids):
        lt = Order.objects.filter(accession_number__startswith="LT-")
        stray = lt if o["respread"] else lt.exclude(center_id__in=center_ids)
        if stray.exists():  # orders seeded before centers existed (or with another --centers): spread them over these centers
            if center_ids != list(range(center_ids[0], center_ids[0] + len(center_ids))):
                raise CommandError("Center ids are not contiguous; run with --reset.")
            self.stdout.write(f"Spreading {stray.count():,} existing orders over {len(center_ids)} centers ...")
            stray.update(center_id=Value(center_ids[0]) + Mod(F("id") / Value(7), Value(len(center_ids))))  # id/7: not lined up with the i%100 status pattern
        have = lt.count()
        target = o["orders"]
        if have >= target:
            self.stdout.write(f"Orders already at {have:,}.")
            return
        procs = list(Procedure.objects.filter(is_active=True).order_by("id").values_list("id", flat=True))
        admin = User.objects.filter(email__endswith="@loadtest.test", role=Role.FRONT_DESK).order_by("id").values_list("id", flat=True).first()
        self.stdout.write(f"Creating {target - have:,} orders (batches of {o['batch']:,}) ...")
        # created_at rises with id so "newest first" and keyset paging behave as in production
        end = timezone.now()
        step = timedelta(seconds=(o["years"] * 365 * 86400) / max(target, 1))
        start = end - step * target
        for fld in (Order._meta.get_field("created_at"), Order._meta.get_field("updated_at")):
            fld.auto_now_add = fld.auto_now = False
        rnd = random.Random(2)
        np_, nr, npr = len(patient_ids), len(rads), len(procs)
        batch = []
        for i in range(have + 1, target + 1):
            st = status_for(i)
            ts = start + step * i
            batch.append(Order(
                accession_number=f"LT-{i:010d}", patient_id=patient_ids[(i * 7919) % np_],
                procedure_id=procs[(i * 7) % npr], status=st, priority=priority_for(i),
                clinical_indication=INDICATIONS[i % len(INDICATIONS)], pregnancy_status="not_applicable",
                scheduled_at=ts, assigned_to_id=None if st == "ordered" else rads[(i // 100 + i) % nr],
                created_by_id=admin, center_id=center_ids[(i // 7) % len(center_ids)], created_at=ts, updated_at=ts))
            if len(batch) >= o["batch"]:
                Order.objects.bulk_create(batch)
                batch = []
                self.stdout.write(f"  orders {i:,}/{target:,}")
        if batch:
            Order.objects.bulk_create(batch)
