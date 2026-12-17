// Test 2: 100 concurrent users in four roles doing realistic work: login, browse, search, create, assign, draft, sign.
//   VUS=100 RAMP=1m DURATION=5m THINK=1  (env, all optional; THINK=0 removes pauses for a harsher run)
// Role split at 100 VUs: 50 radiologists, 25 front desk, 20 staff, 5 admin (matches seed_loadtest).
import { check } from 'k6';
import { api, bootstrap, buildSummary, endpoints, formPost, get, isLoggedIn, json, login, markLoggedOut, pick, rint, SEEDED_ORDERS,
  SEEDED_PATIENTS, sessionOk, summaryTrendStats, think, thresholds, userForVu } from './lib.js';

endpoints({
  read: ['ui_worklist_default', 'ui_worklist_rad', 'ui_worklist_ordered', 'ui_order_detail', 'ui_report_editor', 'ui_patients_search',
    'ui_patients_list', 'ui_order_form', 'api_worklist_rad', 'api_worklist_signed', 'api_worklist_unassigned', 'api_patients_search',
    'api_audit_events', 'api_radiologists', 'api_me'],
  search: ['ui_search_accession', 'ui_search_accession_all'],
  write: ['api_save_draft', 'api_sign_report', 'api_create_order', 'api_update_order', 'api_create_patient', 'api_assign_order', 'ui_assign_order', 'logout'],
  auth: ['login_page', 'login_email', 'login_verify'],
  static: ['static_assets'],
});

const VUS = parseInt(__ENV.VUS || '100', 10);
export const options = {
  noCookiesReset: true, // keep the login session across iterations, like a browser
  scenarios: { mixed: { executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '30s',
    stages: [{ duration: __ENV.RAMP || '1m', target: VUS }, { duration: __ENV.DURATION || '5m', target: VUS }, { duration: '20s', target: 0 }] } },
  thresholds: thresholds(),
  summaryTrendStats,
};

const pad = (n, w) => String(n).padStart(w, '0');
const LAST = ['Smi', 'Joh', 'Pat', 'Kum', 'Garcia', 'Nguyen', 'Khan', 'Rossi', 'Mul', 'Tan'];
const FIRST = ['Ava', 'Noah', 'Mia', 'Liam', 'Zoe', 'Omar', 'Ines', 'Kai'];
const ok200 = (r, what) => check(r, { [`${what} 2xx`]: (x) => x.status >= 200 && x.status < 300 });
const results = (r) => (json(r) || {}).results || [];

// ---- role flows: each is one "session step" a real person would do ---------------------------
function radiologist() {
  const r = get('/orders/?status=assigned,reporting', 'ui_worklist_rad');
  if (!sessionOk(r)) return;
  think();
  const list = results(api('GET', '/orders/?status=assigned,reporting&page_size=20', null, 'api_worklist_rad'));
  if (!list.length) return;
  const o = pick(list);
  think(); ok200(get(`/orders/${o.id}/`, 'ui_order_detail'), 'order page');
  think(); ok200(get(`/orders/${o.id}/report/`, 'ui_report_editor'), 'report editor');
  if (Math.random() < 0.8) {
    think(3); // reading the scan, typing
    const sections = { technique: 'Axial acquisition with multiplanar reformats.', comparison: 'None available.',
      findings: 'No acute abnormality. Normal appearance of the visualised structures.', impression: 'Normal study.' };
    const d = api('PUT', `/orders/${o.id}/report/draft/`, { sections }, 'api_save_draft', true);
    check(d, { 'draft saved': (x) => x.status === 200 || x.status === 409 });
    if (d.status === 200 && Math.random() < 0.6) {
      think(2);
      const s = api('POST', `/orders/${o.id}/report/sign/`, {}, 'api_sign_report', true);
      check(s, { 'report signed': (x) => x.status === 200 || x.status === 409 });
    }
  } else {
    api('GET', '/orders/?status=signed&page_size=20', null, 'api_worklist_signed');
  }
}

function frontDesk(ctx) {
  ok200(get('/orders/', 'ui_worklist_default'), 'worklist');
  think();
  get(`/patients/?q=${pick(LAST)}`, 'ui_patients_search');
  think();
  let ids = results(api('GET', `/patients/?q=LTP-${pad(rint(1, SEEDED_PATIENTS), 7)}`, null, 'api_patients_search')).map((p) => p.id);
  get('/orders/new/', 'ui_order_form');
  think(3); // filling in the form
  if (Math.random() < 0.25) {
    const c = api('POST', '/patients/', { mrn: `LTV-${__VU}-${__ITER}-${rint(1000, 9999)}`, first_name: pick(FIRST), last_name: pick(['Tester', 'Loadman', 'Vu']),
      date_of_birth: '1985-05-17', sex: 'M' }, 'api_create_patient');
    check(c, { 'patient created': (x) => x.status === 201 });
    if (c.status === 201) ids = [json(c).id];
  }
  if (!ids.length) return;
  const c = api('POST', '/orders/', { patient: ids[0], procedure: pick(ctx.procedures), priority: pick(['routine', 'routine', 'urgent', 'stat']),
    clinical_indication: 'Load test order', pregnancy_status: 'not_applicable' }, 'api_create_order');
  check(c, { 'order created': (x) => x.status === 201 });
  if (c.status !== 201) return;
  const id = json(c).id;
  think(); ok200(get(`/orders/${id}/`, 'ui_order_detail'), 'new order page');
  if (Math.random() < 0.2) api('PATCH', `/orders/${id}/`, { priority: 'urgent' }, 'api_update_order');
}

function staff(ctx) {
  ok200(get('/orders/?status=ordered', 'ui_worklist_ordered'), 'ordered list');
  think();
  const list = results(api('GET', '/orders/?status=ordered&assigned_to=unassigned&page_size=20', null, 'api_worklist_unassigned'));
  if (Math.random() < 0.3) { // half the time they look in active work, half in history
    if (Math.random() < 0.5) get(`/orders/?q=LT-${pad(rint(0, SEEDED_ORDERS / 100 - 1) * 100 + rint(4, 9), 10)}`, 'ui_search_accession');
    else get(`/orders/?q=LT-${pad(rint(1, SEEDED_ORDERS), 10)}&scope=all`, 'ui_search_accession_all');
  }
  if (!list.length) return;
  const o = pick(list);
  think(); ok200(get(`/orders/${o.id}/`, 'ui_order_detail'), 'order page');
  think(2);
  const rad = pick(ctx.radiologists);
  if (Math.random() < 0.5) {
    const a = api('POST', `/orders/${o.id}/assign/`, { radiologist: rad }, 'api_assign_order', true);
    check(a, { 'assigned (api)': (x) => x.status === 200 || x.status === 409 });
  } else {
    const a = formPost(`/orders/${o.id}/assign/`, { radiologist: rad }, 'ui_assign_order', true);
    check(a, { 'assigned (ui)': (x) => x.status === 200 });
  }
}

function admin() {
  ok200(get('/orders/', 'ui_worklist_default'), 'worklist');
  think();
  api('GET', '/audit-events/?page_size=50', null, 'api_audit_events');
  api('GET', '/radiologists/', null, 'api_radiologists');
  get('/patients/', 'ui_patients_list');
  api('GET', '/auth/me/', null, 'api_me');
}

const FLOWS = { rad: radiologist, desk: frontDesk, staff, admin };

export function setup() { return bootstrap(); }

export default function (ctx) {
  const me = userForVu(__VU);
  if (!isLoggedIn() && !login(me.email)) return;
  for (let i = 0; i < 3; i++) { FLOWS[me.short](ctx); think(2); if (!isLoggedIn()) return; }
  if (Math.random() < 0.05) { formPost('/logout/', {}, 'logout'); markLoggedOut(); } // sign out, sign back in next time
}

export function handleSummary(data) { return buildSummary(data, 'mixed'); }
