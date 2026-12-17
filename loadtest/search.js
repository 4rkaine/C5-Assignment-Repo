// Test 1: worklist and order search against the seeded dataset, measured as a user's browser sees it.
// Staff-side users (front desk, staff, admin) see all orders, so these queries scan the whole table.
//   VUS=20 RAMP=30s DURATION=3m  (env, all optional)  SEARCH_ROLES=all to include radiologists
import { check } from 'k6';
import { BASE, SEEDED_ORDERS, SEEDED_PATIENTS, api, bootstrap, buildSummary, endpoints, get, isLoggedIn, json, login, pick, rint,
  sessionOk, summaryTrendStats, think, thresholds, userForVu, weighted } from './lib.js';

endpoints({
  search: ['ui_search_accession', 'ui_search_accession_all', 'ui_search_mrn', 'ui_search_mrn_all', 'ui_search_name', 'ui_search_name_all', 'api_search_accession', 'api_search_name'],
  read: ['ui_worklist_default', 'ui_worklist_all', 'ui_worklist_status', 'ui_worklist_filter', 'ui_worklist_deep', 'ui_patients_search', 'api_orders_list'],
  auth: ['login_page', 'login_email', 'login_verify'],
  static: ['static_assets'],
});

const VUS = parseInt(__ENV.VUS || '20', 10);
export const options = {
  noCookiesReset: true, // keep the login session across iterations, like a browser
  scenarios: { search: { executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '15s',
    stages: [{ duration: __ENV.RAMP || '30s', target: VUS }, { duration: __ENV.DURATION || '3m', target: VUS }, { duration: '15s', target: 0 }] } },
  thresholds: thresholds(),
  summaryTrendStats,
};
const POOL = __ENV.SEARCH_ROLES === 'all' ? undefined : [['desk', 25], ['staff', 20], ['admin', 5]];

const pad = (n, w) => String(n).padStart(w, '0');
const acc = () => `LT-${pad(rint(1, SEEDED_ORDERS), 10)}`; // any order, mostly completed history
const accActive = () => `LT-${pad(rint(0, SEEDED_ORDERS / 100 - 1) * 100 + rint(4, 9), 10)}`; // seeded as assigned/reporting
const mrn = () => `LTP-${pad(rint(1, SEEDED_PATIENTS), 7)}`;
const LAST = ['Smi', 'Joh', 'Pat', 'Kum', 'Garcia', 'Nguyen', 'Khan', 'Rossi', 'Mul', 'Tan', 'Ok', 'Chen'];
const gotOk = (r, what) => check(r, { [`${what} 200`]: (x) => x.status === 200 });

const ACTIONS = [
  [14, () => get('/orders/', 'ui_worklist_default')],
  [10, () => get('/orders/?status=ordered', 'ui_worklist_status')],
  [6, () => get('/orders/?status=assigned,reporting,amending', 'ui_worklist_status')],
  [6, () => get('/orders/?priority=stat&modality=CT', 'ui_worklist_filter')],
  [8, () => get(`/orders/?before=${rint(1, SEEDED_ORDERS)}`, 'ui_worklist_deep')],
  // Searches default to ACTIVE orders (what staff do all day); "_all" looks through the full 1M-row history.
  [8, () => get('/orders/?scope=all', 'ui_worklist_all')],
  [10, () => get(`/orders/?q=${accActive()}`, 'ui_search_accession')],
  [6, () => { const q = acc(); const r = get(`/orders/?q=${q}&scope=all`, 'ui_search_accession_all');
    check(r, { 'history search ok': (x) => x.status === 200 }); return r; }], // staff only see their own center, so most random accessions are legitimately not theirs
  [8, () => get(`/orders/?q=${mrn()}`, 'ui_search_mrn')],
  [5, () => get(`/orders/?q=${mrn()}&scope=all`, 'ui_search_mrn_all')],
  [9, () => get(`/orders/?q=${pick(LAST)}`, 'ui_search_name')],
  [5, () => get(`/orders/?q=${pick(LAST)}&scope=all`, 'ui_search_name_all')],
  [6, () => get(`/patients/?q=${pick(LAST)}`, 'ui_patients_search')],
  [4, () => api('GET', '/orders/?page_size=50', null, 'api_orders_list')],
  [3, () => api('GET', `/orders/?q=${acc()}`, null, 'api_search_accession')],
  [3, () => api('GET', `/orders/?q=${pick(LAST)}&page_size=50`, null, 'api_search_name')],
];

export function setup() { return bootstrap(); }

export default function () {
  if (!isLoggedIn() && !login(userForVu(__VU, POOL).email)) return;
  for (let i = 0; i < 4; i++) {
    const r = weighted(ACTIONS)();
    if (!sessionOk(r)) break;
    gotOk(r, 'page');
    think();
  }
}

export function handleSummary(data) { return buildSummary(data, 'search'); }
