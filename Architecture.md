# Architecture

This document describes how the radiology workflow scaffold is built: the tech stack, the actors and components, the access rules, the order lifecycle, the data model and the API. For installing, running and testing, see the [README](README.md).

## Tech stack

| Layer | Technology | Notes |
|---|---|---|
| Language and framework | Python, Django 6.1 | Server-rendered pages, Django admin at `/admin/` |
| API | Django REST Framework 3.18 | Session-cookie auth, role-based permissions (`RolePermission`) |
| API docs | drf-spectacular 0.30 | OpenAPI schema at `/api/schema/`, Swagger UI at `/api/docs/` |
| Database | PostgreSQL via psycopg 3.3 | Connection pool (`DB_POOL`). SQLite is used only for tests |
| Cache, sessions, queue | Redis 7 | Django cache, session store (`SESSION_ENGINE`), Celery broker and results |
| Background jobs | Celery 5.7 worker and beat | Archive sweep, every `ARCHIVE_SWEEP_SECONDS` (default 3600) |
| App server | gunicorn 27 | Used for deploys and the load tests |
| Static files | WhiteNoise 6.12 | Compressed, hashed static files after `collectstatic` |
| Front end | Plain CSS and JavaScript, Django templates | Self-hosted Geist fonts, no build step |
| Local infrastructure | Docker Compose | Runs Redis only; Postgres is set up separately |
| Load testing | k6 | Scripts and results in `loadtest/` |
| Authentication | Email and one-time code | Codes are stored as salted HMAC hashes. The `9999` dev stub is described below |

## Intent

The README covers setup, running and testing. This file covers how the system is built: its components, rules, data and API.

## Actors and components

Views are thin; state changes live in each app's `services.py` (transaction + audit event + policy check).

```mermaid
flowchart LR
  subgraph Actors
    FD[Front desk]; ST[Staff]; AD[Admin]; RAD[Radiologist]; PAT[Patient, portal]; LNK[Patient, secure link]
  end
  subgraph Surfaces["REST API /api/v1 + staff pages + patient pages"]
    A1["Orders: create, list, detail, patch, assign, cancel, history"]
    A2["Report: draft, sign, amend, versions"]
    A3["Share links: create, list, revoke"]
    A4["Patients, procedures, report templates, radiologists"]
    A5["Audit events (admin)"]
    A6["/patient/ portal (email + code)"]
    A7["/r/token (public HTML)"]
  end
  subgraph Services
    OS[orders.services]; RS[reporting.services]; SS[sharing.services]; PS[patients / catalog]; AU[audit.record]; PO[accounts.policies]
  end
  DB[(Postgres)]; RD[(Redis)]; CW[Celery worker/beat]
  FD --> A1 & A4
  ST --> A1 & A3 & A4
  AD --> A1 & A3 & A4 & A5
  RAD --> A1 & A2
  PAT --> A6
  LNK --> A7
  A1 --> OS
  A2 --> RS
  A3 --> SS
  A4 --> PS
  A6 --> OS
  A7 --> SS
  OS & RS & SS & PS --> PO
  OS & RS & SS & PS --> AU
  PO & AU --> DB
  RD --- CW
  CW --> RS
```

## Roles and access rules

| Role | Can do |
|---|---|
| front_desk | register patients, create/edit/cancel orders, see all orders |
| staff | see all orders, assign radiologists, cancel, create/revoke patient share links |
| radiologist | see **only orders assigned to them**; write, sign and amend reports on those |
| admin | everything above except authoring reports; audit log; `/admin/` (users, procedures, templates) |

Rules live in `accounts/policies.py` (role = action gate, user id vs `order.assigned_to` = data gate), enforced in services, API (`RolePermission`, each view's `role_map`) and web pages. A view without a `role_map` is admin-only. API auth is the session cookie from `/api/v1/auth/otp/verify/`.

Login is email + one-time code. While `OTP_FIXED_CODE` is set (default `9999`), every code is that value and nothing is emailed. A Django system check warns when it is set with `DEBUG` off. Codes expire in 10 minutes, are single use, and lock after 5 bad tries.

## Routes (UI)

| Path | Who | Purpose |
|---|---|---|
| `/` | anyone | landing + login (email) -> `/login/verify/` (code) |
| `/orders/` | all | worklist: search, filters, keyset paging (radiologist: own assigned only) |
| `/orders/new/` | front desk, admin | create order (`?mrn=` prefills) |
| `/orders/<id>/` | by visibility | detail, history, assign, cancel, share links |
| `/orders/<id>/report/` | assigned radiologist; staff/admin read | edit, save draft, sign, amend, all versions |
| `/orders/<id>/report/versions/<n>/` | same | read-only version |
| `/patients/`, `/patients/new/`, `/patients/<id>/`, `/patients/<id>/edit/` | office roles | patient CRUD |
| `/patient/` | patient | portal: email + code login, list of exams (processing with ETA, or report ready) |
| `/patient/exams/<id>/` | patient (own exams only) | status and, once signed, the report |
| `/r/<token>/` | patient, no login | same exam page via a secure link staff create |
| `/api/v1/...`, `/api/docs/` | by role | REST API (see [Endpoints by model](#endpoints-by-model)) |

## Order lifecycle

```mermaid
stateDiagram-v2
  [*] --> ordered: create (front desk)
  ordered --> assigned: assign (also reassign)
  assigned --> reporting: first draft saved
  reporting --> signed: sign
  signed --> amending: amend (reason required)
  amending --> amended: sign amendment
  amended --> amending: amend again
  ordered --> cancelled: cancel
  assigned --> cancelled: cancel
  reporting --> cancelled: cancel
```

Rules behind the diagram (from `orders/services.py`, `reporting/services.py`, `sharing/services.py`):
- **Assign** works from `ordered`, `assigned` or `reporting`. Reassigning keeps the current status; only the first assignment moves `ordered` to `assigned`.
- **Draft saves** are allowed in `assigned`, `reporting` and `amending`. The first save moves `assigned` to `reporting`.
- **Sign** refuses an empty report or any section still containing `[___`. Signing an amendment moves `amending` to `amended`.
- **Cancel** is only possible before signing (`ordered`, `assigned`, `reporting`).
- **Order edits** are locked from `signed` onward (`signed`, `amending`, `amended`, `cancelled`).
- **Share links** can be created only for `signed`, `amending` or `amended` orders.
- Every transition writes an `AuditEvent` (`order.status_changed`), so the order history is its status log.

## Data model

### Tables

| Table | Model | Purpose |
|---|---|---|
| `accounts_user` | `accounts.User` | Staff login (email is the identity) and `role` |
| `accounts_loginotp` | `accounts.LoginOTP` | Hashed, single-use staff login codes |
| `patients_patient` | `patients.Patient` | Patients (not login users); MRN, name, DOB, sex, contact |
| `portal_patientotp` | `portal.PatientOTP` | Hashed, single-use patient portal codes, keyed by email |
| `catalog_procedure` | `catalog.Procedure` | Orderable scans and the rules that apply to them |
| `catalog_reporttemplate` | `catalog.ReportTemplate` | Named report template (modality, active flag) |
| `catalog_reporttemplateversion` | `catalog.ReportTemplateVersion` | Immutable template contents (`sections`) |
| `orders_order` | `orders.Order` | The order: status, priority, patient, procedure, assignee |
| `reporting_report` | `reporting.Report` | One report per order; points at the template version it started from |
| `reporting_reportversion` | `reporting.ReportVersion` | Draft, signed and amended versions; signed versions are frozen |
| `sharing_sharelink` | `sharing.ShareLink` | Patient secure links; only a SHA-256 hash of the token is stored |
| `audit_auditevent` | `audit.AuditEvent` | Append-only event log; also the per-order history |

Django's own tables (`auth_*`, `django_session`, `django_migrations`, and so on) are not listed.

### Diagram

```mermaid
erDiagram
  USER {
    int id PK
    string email
    string role "front_desk|staff|radiologist|admin"
  }
  LOGIN_OTP {
    int id PK
    int user FK
    string code_hash
    datetime expires_at
    int attempts
  }
  PATIENT {
    int id PK
    string mrn UK
    string first_name
    string last_name
    date date_of_birth
    string sex
    string email
  }
  PATIENT_OTP {
    int id PK
    string email
    string code_hash
    datetime expires_at
    int attempts
  }
  PROCEDURE {
    int id PK
    string code UK
    string name
    string modality
    bool requires_pregnancy_check
    bool requires_contrast
    int default_template FK
  }
  REPORT_TEMPLATE {
    int id PK
    string key UK
    string name
    string modality
    bool is_active
  }
  REPORT_TEMPLATE_VERSION {
    int id PK
    int template FK
    int version
    json sections "immutable"
  }
  ORDER {
    int id PK
    string accession_number UK
    int patient FK
    int procedure FK
    string status
    string priority
    string pregnancy_status
    int assigned_to FK
    int created_by FK
  }
  REPORT {
    int id PK
    int order FK "1:1"
    int template_version FK
    datetime archived_at
  }
  REPORT_VERSION {
    int id PK
    int report FK
    int number
    string status "draft|signed"
    json sections
    text amendment_reason
    int signed_by FK
    string content_hash "frozen once signed"
  }
  SHARE_LINK {
    int id PK
    int order FK
    string token_hash UK
    string access_method
    datetime expires_at
    datetime revoked_at
    int access_count
  }
  AUDIT_EVENT {
    int id PK
    int actor FK
    string action
    string object_type
    string object_id
    bigint order_id "no FK, denormalised"
    json metadata "append-only"
  }
  USER ||--o{ LOGIN_OTP : "signs in with"
  PATIENT ||--o{ ORDER : has
  PROCEDURE ||--o{ ORDER : "ordered as"
  USER ||--o{ ORDER : "assigned_to / created_by"
  PROCEDURE }o--o| REPORT_TEMPLATE : default
  REPORT_TEMPLATE ||--o{ REPORT_TEMPLATE_VERSION : has
  ORDER ||--o| REPORT : has
  REPORT ||--|{ REPORT_VERSION : "append-only"
  REPORT }o--o| REPORT_TEMPLATE_VERSION : "written from"
  ORDER ||--o{ SHARE_LINK : "shared via"
  ORDER ||..o{ AUDIT_EVENT : logs
```

Immutability is enforced in model code: `ReportTemplateVersion`, signed `ReportVersion` and `AuditEvent` refuse `save()` (updates) and `delete()`.

## Endpoints by model

All API paths are under `/api/v1/`. "Office" means front desk, staff and admin. "Visibility" means the queryset is scoped: office roles see everything, a radiologist sees only orders assigned to them. Page routes are in [Routes (UI)](#routes-ui). Anything not listed with a role is refused. Views without a `role_map` are admin-only.

### Accounts (`User`, `LoginOTP`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `POST /auth/otp/request/` | Action | Email a login code (always 202, so it does not reveal accounts) | Public |
| `POST /auth/otp/verify/` | Action | Exchange email and code for a session cookie | Public |
| `POST /auth/logout/` | Action | End the current session | Any signed-in user |
| `GET /auth/me/` | Detail (self) | Current user and role | Any signed-in user |
| `GET /radiologists/` | List | Active radiologists for the assign dropdown | Staff, admin |
| `/admin/` | Admin site (UI) | Manage users, procedures and templates | Admin |

### Patients (`Patient`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /patients/` | List | Patients; `?q=` matches MRN exactly or name prefix | All roles; radiologists see only patients with an order assigned to them |
| `POST /patients/` | Create | Register a patient | Front desk, staff, admin |
| `GET /patients/{id}/` | Detail | One patient | Same as list |
| `PUT` / `PATCH /patients/{id}/` | Update | Edit demographics and contact details | Front desk, staff, admin |
| `DELETE /patients/{id}/` | Delete | Delete a patient (refused while orders exist, `on_delete=PROTECT`) | Admin |

### Procedures (`Procedure`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /procedures/` | List | Procedures; filters `?modality=` and `?active=1` | All roles |
| `GET /procedures/{id}/` | Detail | One procedure | All roles |
| `POST /procedures/` | Create | Add a procedure | Admin |
| `PUT` / `PATCH /procedures/{id}/` | Update | Change pregnancy/contrast rules, instructions, default template | Admin |
| `DELETE /procedures/{id}/` | Delete | Remove a procedure | Admin |

### Report templates (`ReportTemplate`, `ReportTemplateVersion`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /report-templates/` | List | Templates, with the latest version number | All roles |
| `GET /report-templates/{id}/` | Detail | One template | All roles |
| `POST` / `PUT` / `PATCH` / `DELETE /report-templates/{id}/` | Create, update, delete | Manage template metadata | Admin |
| `GET /report-templates/{id}/versions/` | List | All immutable versions, newest first | All roles |
| `POST /report-templates/{id}/versions/` | Action (create) | Publish a new immutable version from a `sections` list | Admin |

### Orders (`Order`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /orders/` | List | Worklist; filters `status`, `assigned_to`, `modality`, `priority`, `q`, `created_after/before`; keyset-paged | All roles; visibility applies |
| `POST /orders/` | Create | Place an order (enforces pregnancy status where the procedure requires it) | Front desk, admin |
| `GET /orders/{id}/` | Detail | One order | All roles; visibility applies |
| `PATCH /orders/{id}/` | Partial update | Edit priority, clinical indication, scheduled time; locked from `signed` onward | Front desk, staff, admin |
| `POST /orders/{id}/assign/` | Action | Assign an active radiologist (first assignment moves `ordered` to `assigned`) | Staff, admin |
| `POST /orders/{id}/cancel/` | Action | Cancel the order (only before signing) | Front desk, staff, admin |
| `GET /orders/{id}/history/` | Action (read) | The order's audit trail, oldest first | All roles; visibility applies |

### Reports (`Report`, `ReportVersion`), nested under an order

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /orders/{id}/report/` | Detail | The report with all its versions | Staff, admin, assigned radiologist |
| `GET /orders/{id}/report/versions/` | List | All versions of the report | Staff, admin, assigned radiologist |
| `PUT` / `PATCH /orders/{id}/report/draft/` | Upsert (action) | Create or update the current draft; first save starts reporting | Assigned radiologist |
| `POST /orders/{id}/report/sign/` | Action | Freeze the draft as signed (refused while `[___` placeholders remain) | Assigned radiologist |
| `POST /orders/{id}/report/amend/` | Action (create) | Start a new version from the signed one; `reason` is required | Assigned radiologist |

### Share links (`ShareLink`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /orders/{id}/share-links/` | List (nested) | Links for one order (no token hashes) | Staff, admin |
| `POST /orders/{id}/share-links/` | Create (nested) | Create a link; response contains the one-time URL; `ttl_days` 1 to 90 | Staff, admin |
| `GET /share-links/` | List | All links | Staff, admin |
| `GET /share-links/{id}/` | Detail | One link | Staff, admin |
| `POST /share-links/{id}/revoke/` | Action | Revoke a link immediately | Staff, admin |
| `GET /r/{token}/` | Public page (HTML) | Patient view of the latest signed report; the same 404 for bad, expired or revoked tokens | Anyone with the link, no login |

### Audit (`AuditEvent`)

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `GET /audit-events/` | List | Event log; filters `order`, `action`, `actor` | Admin |
| `GET /audit-events/{id}/` | Detail | One event | Admin |

There are no write endpoints. Events are written only by services, in the same transaction as the change they record.

### Patient portal (`PatientOTP`)

The portal is HTML pages, not API endpoints. Patients are identified by the email on their `Patient` record.

| Endpoint | Type | Description | Access |
|---|---|---|---|
| `/patient/login/`, `/patient/verify/` | Page (UI) | Request and enter a one-time code | Public |
| `/patient/` | Page (UI) | The patient's own exams | Patient session |
| `/patient/exams/{id}/` | Page (UI) | Status and, once signed, the report | Patient session, own exams only |
| `/patient/logout/` | Action (UI, POST) | End the portal session | Patient session |

## Search and indexing notes
- **Active first.** The worklist and `GET /api/v1/orders/` list only active orders (ordered, assigned, reporting, amending) unless `status=` is given or `scope=all` is added. In the UI, the "All history" tab and the "search all history" link widen it. Fetching one order by id works for any status.
- **Search by shape.** A term with a digit is an accession number or MRN (exact). Letters are a name prefix: `SMI`, `SMITH JOHN` or `Smith, John` (minimum 2 letters). Case does not matter.
- **Stored normalised.** MRN and patient names are stored UPPERCASE and patient email lowercase (`Patient.save`), so lookups use plain btree indexes. The portal shows first names in title case.
- **Order indexes:** primary key, unique accession, `(patient, -id)`, `(assigned_to, -id)`, a partial `-id` index over active orders only, and the procedure FK. API cursor pagination now orders by `-id`.
- **Sessions** are stored in Redis (`SESSION_ENGINE`); a Redis flush signs everyone out.

## Front end
Server-rendered Django templates. Styles and the small progressive-enhancement script live in `web/static/web/` (`app.css`, `app.js`, self-hosted Geist fonts); no build step. Run `python manage.py collectstatic` before serving with gunicorn (WhiteNoise serves the result).

## Report templates and the mock scan
`seed_templates` (also run by `seed_procedures`) loads 11 starter templates (CT brain/chest/abdomen-pelvis, MRI brain/spine/joint, X-ray chest/general, ultrasound abdomen/general, mammogram) and links each procedure to one. `[___]` marks a reading to fill in; a report cannot be signed while any `[___` remains. Templates are append-only: re-running with changed text adds a new version.

The report page shows a static simulated scan (`web/static/web/mock-scan.svg`), the same for every order and labelled "Simulated image". Replace it when the image store exists.

## Patient portal
Separate from staff login: patients sign in at `/patient/` with the email on their record plus a one-time code (fixed `9999` while `OTP_FIXED_CODE` is set, nothing emailed). They see only the exam name, date, a status (Processing with an estimated-ready time, Report ready, or Cancelled) and, once signed, the report text. No MRN, accession number, DOB, clinician, indication or history is shown. A drafted or in-progress amendment is never visible; the last signed version stays up. ETA = booking (or scan) time + `PORTAL_TURNAROUND_{STAT,URGENT,ROUTINE}_HOURS` (1/4/24), rounded up to the hour, shown in the server time zone. A patient with no email on file can still use a secure link.

## Deliberate gaps / next steps
- OTP email delivery: implement `accounts.otp.deliver`, unset `OTP_FIXED_CODE`, add rate limiting at the edge.
- Search at scale: `icontains`-style search is prefix/exact only for now; add `pg_trgm` GIN indexes when needed.
- Archive: `reporting.tasks.archive_stale_reports` only sets `archived_at`; move content to cold storage with the file store.
- Share links: never pass the raw token through Celery/Redis when adding SMS/email delivery. OTP is reserved via `ShareLink.access_method`.
- Signed-version immutability is enforced in model code; add a Postgres trigger if you need it at the DB level.
- Patient portal: serve `/r/<token>/` on a separate domain from staff/API in production, with rate limiting at the edge.
