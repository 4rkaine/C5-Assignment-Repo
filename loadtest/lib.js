// Shared helpers for the k6 scripts: config, login, request wrappers, thresholds, summary output.
import http from 'k6/http';
import { check, sleep, fail } from 'k6';

export const BASE = (__ENV.BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
export const CODE = __ENV.OTP_CODE || '9999';
export const SEEDED_ORDERS = parseInt(__ENV.SEEDED_ORDERS || '1000000', 10);
export const SEEDED_PATIENTS = parseInt(__ENV.SEEDED_PATIENTS || '300000', 10);
export const THINK = parseFloat(__ENV.THINK || '1'); // multiplier on think time; 0 = no pauses

// ---- users (created by `manage.py seed_loadtest`) -------------------------------------------
const MIX = [['rad', 50], ['desk', 25], ['staff', 20], ['admin', 5]];
export const roleOf = (short) => ({ rad: 'radiologist', desk: 'front_desk', staff: 'staff', admin: 'admin' }[short]);

// vu (1-based) -> a distinct user, with roles interleaved so a ramp-up has a mixed population.
export function userForVu(vu, pool) {
  const list = pool || MIX;
  const total = list.reduce((a, [, n]) => a + n, 0);
  let pos = ((vu - 1) * 37) % total; // 37 is coprime with 100: a permutation of 0..99
  for (const [short, n] of list) {
    if (pos < n) return { short, email: `lt-${short}-${String(pos + 1).padStart(2, '0')}@loadtest.test` };
    pos -= n;
  }
}

export const rnd = (a, b) => a + Math.random() * (b - a);
export const rint = (a, b) => Math.floor(rnd(a, b + 1));
export const pick = (arr) => arr[Math.floor(Math.random() * arr.length)];
export function think(base = 1) { if (THINK > 0) sleep(rnd(0.5, 1.5) * base * THINK); }
export function weighted(items) { // [[weight, value], ...]
  let t = items.reduce((a, [w]) => a + w, 0), r = Math.random() * t;
  for (const [w, v] of items) { if ((r -= w) < 0) return v; }
  return items[items.length - 1][1];
}

// ---- HTTP wrappers ----------------------------------------------------------------------------
const OK = http.expectedStatuses({ min: 200, max: 399 });
const OK_RACE = http.expectedStatuses({ min: 200, max: 399 }, 409); // concurrent users can win the same order

function csrfToken() {
  const c = http.cookieJar().cookiesForURL(BASE + '/').csrftoken;
  return c && c.length ? c[0] : '';
}
const origin = () => BASE;

export function get(path, endpoint, extra = {}) {
  return http.get(BASE + path, { tags: { endpoint }, responseCallback: OK, ...extra });
}
export function formPost(path, fields, endpoint, race = false) {
  return http.post(BASE + path, { ...fields, csrfmiddlewaretoken: csrfToken() }, {
    tags: { endpoint }, responseCallback: race ? OK_RACE : OK,
    headers: { Referer: BASE + '/', Origin: origin() },
  });
}
export function api(method, path, body, endpoint, race = false) {
  const headers = { 'Content-Type': 'application/json', Accept: 'application/json',
    'X-CSRFToken': csrfToken(), Referer: BASE + '/', Origin: origin() };
  return http.request(method, BASE + '/api/v1' + path, body === null ? null : JSON.stringify(body),
    { tags: { endpoint }, headers, responseCallback: race ? OK_RACE : OK });
}
export const json = (r) => { try { return r.json(); } catch (e) { return null; } };

// ---- login through the real UI: email form -> code form -> worklist ------------------------------
let loggedIn = false;
export const isLoggedIn = () => loggedIn;
export function markLoggedOut() { loggedIn = false; }

function loginOnce(email) {
  get('/', 'login_page');
  let r = formPost('/', { email }, 'login_email');
  if (r.status !== 200) return { ok: false, why: `email step HTTP ${r.status}` };
  r = formPost('/login/verify/', { code: CODE }, 'login_verify');
  const ok = r.status === 200 && /\/orders\/?(\?|$)/.test(r.url);
  return { ok, why: ok ? '' : `verify step ended at ${r.url} (HTTP ${r.status})` };
}

export function login(email) {
  let last = '';
  for (let i = 0; i < 3; i++) { // same user logging in twice at once invalidates the other's code; retry
    const res = loginOnce(email);
    if (res.ok) { loggedIn = true; get('/static/web/app.css', 'static_assets'); get('/static/web/app.js', 'static_assets'); return true; }
    last = res.why; sleep(rnd(0.3, 1));
  }
  check(null, { ['login succeeded (' + last + ')']: () => false });
  return false;
}

// If a page bounced to the login form the session is gone: log in again next iteration.
export function sessionOk(r) {
  const ok = !/\/\?next=|\/login\/verify\//.test(r.url);
  if (!ok) loggedIn = false;
  return ok;
}

// ---- thresholds -------------------------------------------------------------------------------
const num = (k, d) => parseInt(__ENV[k] || d, 10);
const LIMITS = { read: num('P95_READ_MS', 800), search: num('P95_SEARCH_MS', 1000), write: num('P95_WRITE_MS', 1500), auth: num('P95_AUTH_MS', 1500), static: 500 };
export const KIND = {};           // endpoint name -> read|search|write|auth|static
export function endpoints(spec) { // {kind: [names]}
  for (const [kind, names] of Object.entries(spec)) names.forEach((n) => { KIND[n] = kind; });
  return Object.keys(KIND);
}
export function thresholds() {
  const t = { http_req_failed: ['rate<0.01'], checks: ['rate>0.99'] };
  for (const [name, kind] of Object.entries(KIND)) {
    t[`http_req_duration{endpoint:${name}}`] = [`p(95)<${LIMITS[kind]}`];
    t[`http_req_failed{endpoint:${name}}`] = ['rate<0.05'];
  }
  return t;
}
export const summaryTrendStats = ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'];

// ---- summary: terminal table + files the runner collects -------------------------------------------
const f1 = (x) => (x === undefined || x === null || isNaN(x) ? '-' : x.toFixed(x < 10 ? 2 : 0));
const pad = (s, n) => String(s).padEnd(n);
const lpad = (s, n) => String(s).padStart(n);
const vals = (m) => (m ? m.values || m : {});
const thOk = (m) => !m || !m.thresholds || Object.values(m.thresholds).every((t) => (typeof t === 'object' ? t.ok : !t));

export function buildSummary(data, testName) {
  const M = data.metrics, ts = new Date().toISOString(), runId = __ENV.RUN_ID || ts;
  const dur = vals(M.http_req_duration), reqs = vals(M.http_reqs), failed = vals(M.http_req_failed);
  const checks = vals(M.checks), vus = vals(M.vus_max), iters = vals(M.iterations);
  const seconds = (data.state && data.state.testRunDurationMs ? data.state.testRunDurationMs : 0) / 1000;
  const common = [runId, ts, testName, BASE];
  const rows = [], lines = [];
  const row = (scope, endpoint, v, fail, limit, ok) => rows.push([...common, scope, endpoint, v.count || '', (fail * 100).toFixed(2),
    f1(v.avg), f1(v.med), f1(v['p(90)']), f1(v['p(95)']), f1(v['p(99)']), f1(v.max), limit, ok ? 'pass' : 'FAIL',
    vus.max || '', Math.round(seconds)].join(','));

  lines.push('', '='.repeat(104), ` ${testName}  ->  ${BASE}`, '='.repeat(104));
  lines.push(` duration ${Math.round(seconds)}s   peak VUs ${vus.max || '-'}   iterations ${iters.count || 0}   requests ${reqs.count || 0}   ` +
    `throughput ${f1(reqs.rate)} req/s`);
  lines.push(` failed requests ${(failed.rate * 100 || 0).toFixed(2)}%   checks passed ${(checks.rate * 100 || 0).toFixed(2)}%   ` +
    `p95 overall ${f1(dur['p(95)'])} ms`, '');
  lines.push(` ${pad('endpoint', 30)}${lpad('reqs', 8)}${lpad('err%', 7)}${lpad('avg', 7)}${lpad('p50', 7)}${lpad('p90', 7)}${lpad('p95', 8)}${lpad('p99', 8)}${lpad('max', 8)}${lpad('limit', 8)}  result`);
  lines.push(' ' + '-'.repeat(102));
  let allOk = thOk(M.http_req_duration) && thOk(M.http_req_failed) && thOk(M.checks);
  Object.keys(KIND).sort().forEach((name) => {
    const d = M[`http_req_duration{endpoint:${name}}`], fl = M[`http_req_failed{endpoint:${name}}`];
    if (!d) return;
    const v = vals(d), fv = vals(fl), e = fv.rate || 0;
    v.count = (fv.passes || 0) + (fv.fails || 0);
    const ok = thOk(d) && thOk(fl), limit = LIMITS[KIND[name]];
    allOk = allOk && ok;
    lines.push(` ${pad(name, 30)}${lpad(v.count || 0, 8)}${lpad((e * 100).toFixed(1), 7)}${lpad(f1(v.avg), 7)}${lpad(f1(v.med), 7)}${lpad(f1(v['p(90)']), 7)}` +
      `${lpad(f1(v['p(95)']), 8)}${lpad(f1(v['p(99)']), 8)}${lpad(f1(v.max), 8)}${lpad(limit, 8)}  ${ok ? 'pass' : 'FAIL'}`);
    row('endpoint', name, v, e, limit, ok);
  });
  row('overall', 'all', dur, failed.rate || 0, '', allOk);
  lines.push('', ` RESULT: ${allOk ? 'PASS' : 'FAIL'}  (times in ms, measured from the load generator, so they include the network path to the server)`,
    '='.repeat(104), '');
  const text = lines.join('\n');
  const out = { stdout: text };
  if (__ENV.RUN_DIR) {
    out[`${__ENV.RUN_DIR}/rows.csv`] = rows.join('\n') + '\n';
    out[`${__ENV.RUN_DIR}/summary.json`] = JSON.stringify(data, null, 2);
    out[`${__ENV.RUN_DIR}/summary.txt`] = text;
  }
  return out;
}

// Called once before the VUs start: checks the server is reachable and logs in as an admin
// to fetch ids the scenarios need (procedures, radiologists).
export function bootstrap() {
  const r = http.get(BASE + '/', { tags: { endpoint: 'setup_probe' } });
  if (r.status !== 200) fail(`Cannot reach ${BASE}/ (HTTP ${r.status}). Is the server up, and is BASE_URL right? ${r.error || ''}`);
  const email = 'lt-admin-01@loadtest.test';
  if (!loginOnce(email).ok) {
    fail(`Login as ${email} failed. Did you run "manage.py seed_loadtest"? Over plain http with DEBUG off the session cookie is ` +
      `Secure and will not be sent back: use https (tunnel) or set DJANGO_SECURE_COOKIES=0. Also check DJANGO_ALLOWED_HOSTS and DJANGO_CSRF_TRUSTED_ORIGINS include this host.`);
  }
  const hdr = { headers: { Accept: 'application/json' }, tags: { endpoint: 'setup_probe' } };
  const procs = json(http.get(BASE + '/api/v1/procedures/?active=1&page_size=200', hdr));
  const rads = json(http.get(BASE + '/api/v1/radiologists/', hdr));
  const procedures = ((procs && procs.results) || []).map((p) => p.id);
  const radiologists = (Array.isArray(rads) ? rads : (rads && rads.results) || []).filter((u) => /@loadtest\.test$/.test(u.email)).map((u) => u.id);
  if (!procedures.length || !radiologists.length) fail('No procedures/radiologists found: run seed_loadtest first.');
  return { procedures, radiologists };
}
