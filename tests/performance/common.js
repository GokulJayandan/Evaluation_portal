import http from 'k6/http';
import { check, fail } from 'k6';

const baseUrl = (__ENV.PERF_BASE_URL || '').replace(/\/$/, '');
const approved = __ENV.PERF_TARGET_APPROVED === 'staging';
const credentialsPath = __ENV.PERF_USERS_FILE || '';
const credentialFile = credentialsPath ? JSON.parse(open(credentialsPath)) : [];
const credentials = Array.isArray(credentialFile)
  ? credentialFile
  : Object.values(credentialFile.accounts || {}).filter((account) => account.role === 'EVALUATOR');

export const eventId = __ENV.EVENT_ID || '';
export const teamId = __ENV.TEAM_ID || '';

export function validateTarget({ needsCredentials = true } = {}) {
  if (!baseUrl || !approved) fail('Set PERF_BASE_URL and PERF_TARGET_APPROVED=staging after confirming this is an approved isolated staging target.');
  let parsed;
  try { parsed = new URL(baseUrl); } catch { fail('PERF_BASE_URL must be a valid absolute URL.'); }
  const hostname = parsed.hostname.toLowerCase();
  if (hostname === '4c.in' || hostname.endsWith('.4c.in') || hostname.endsWith('.invalid')) fail('Refusing production or placeholder target.');
  const local = ['localhost', '127.0.0.1', '::1'].includes(hostname);
  if (parsed.protocol !== 'https:' && !(local && __ENV.PERF_ALLOW_LOCAL === 'yes')) fail('HTTPS is required; local HTTP requires PERF_ALLOW_LOCAL=yes.');
  if (needsCredentials && credentials.length === 0) fail('PERF_USERS_FILE must point to a private JSON credential manifest.');
  if ((eventId && !/^[0-9a-f-]{36}$/i.test(eventId)) || (teamId && !/^[0-9a-f-]{36}$/i.test(teamId))) fail('EVENT_ID and TEAM_ID must be UUIDs from the synthetic seed.');
}

function endpoint(path) { return `${baseUrl}${path}`; }
function expectOk(response, label, codes = [200]) {
  check(response, { [`${label} returned ${codes.join('/')}`]: (r) => codes.includes(r.status) });
  return response;
}
function requestId() { return `${__VU}-${__ITER}-${Date.now()}-${Math.random()}`; }

export function loginEvaluator(index = Math.max(__VU - 1, 0) % Math.max(credentials.length, 1)) {
  const account = credentials[index % credentials.length];
  const response = expectOk(http.post(endpoint('/api/v1/auth/login'), JSON.stringify({
    identifier: account.identifier,
    password: account.password,
  }), { headers: { 'Content-Type': 'application/json' }, tags: { operation: 'login' } }), 'evaluator login');
  const body = response.json();
  return { csrf: body.csrf_token, user: account };
}

export function smokeEvaluatorFlow({ write = __ENV.PERF_SMOKE_WRITE === 'yes' } = {}) {
  const { csrf } = loginEvaluator();
  expectOk(http.get(endpoint('/health/live'), { tags: { operation: 'health_live' } }), 'liveness');
  expectOk(http.get(endpoint('/api/v1/events'), { tags: { operation: 'event_list' } }), 'event list');
  if (!eventId || !teamId) fail('EVENT_ID and TEAM_ID are required for workflow coverage.');
  expectOk(http.get(endpoint(`/api/v1/events/${eventId}/teams`), { tags: { operation: 'teams' } }), 'team list');
  const criteria = expectOk(http.get(endpoint(`/api/v1/events/${eventId}/criteria`), { tags: { operation: 'criteria' } }), 'criteria').json();
  if (write) submitEvaluation(csrf, criteria, teamId);
  return criteria;
}

export function submitEvaluation(csrf, criteria, selectedTeamId = teamId) {
  const mine = expectOk(http.get(endpoint(`/api/v1/events/${eventId}/my-evaluations`), { tags: { operation: 'my_evaluations' } }), 'own evaluations').json();
  const existing = mine.find((item) => item.team_id === selectedTeamId);
  const scores = criteria.map((criterion) => ({
    criterion_id: criterion.id,
    score: String(Math.min(1, Number(criterion.max_score))),
    comment: 'Synthetic performance test score',
  }));
  const payload = { team_id: selectedTeamId, scores };
  if (existing) payload.expected_revision = existing.revision;
  const draftKey = `perf-save-${requestId()}`;
  const draft = expectOk(http.put(endpoint(`/api/v1/events/${eventId}/teams/${selectedTeamId}/my-evaluation`), JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': draftKey },
    tags: { operation: 'draft_save' },
  }), 'draft save');
  const submittedPayload = { ...payload, expected_revision: draft.json().revision };
  const submitKey = `perf-submit-${requestId()}`;
  const submitPath = endpoint(`/api/v1/events/${eventId}/teams/${selectedTeamId}/submit`);
  const options = { headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Idempotency-Key': submitKey }, tags: { operation: 'submit' } };
  const submitted = expectOk(http.post(submitPath, JSON.stringify(submittedPayload), options), 'submit');
  check(submitted, { 'submitted evaluation has a revision': (r) => Number(r.json().revision) > 0 });
  const replay = http.post(submitPath, JSON.stringify(submittedPayload), options);
  expectOk(replay, 'idempotent replay');
  check(replay, { 'idempotent replay returns the same evaluation': (r) => r.json().id === submitted.json().id });
}

export function adminLeaderboard() {
  const identifier = __ENV.ADMIN_IDENTIFIER || '';
  const password = __ENV.ADMIN_PASSWORD || '';
  if (!identifier || !password) fail('Set synthetic ADMIN_IDENTIFIER and ADMIN_PASSWORD for leaderboard smoke coverage.');
  const login = expectOk(http.post(endpoint('/api/v1/auth/login'), JSON.stringify({
    identifier,
    password,
    ...( __ENV.ADMIN_OTP ? { otp: __ENV.ADMIN_OTP } : {}),
  }), { headers: { 'Content-Type': 'application/json' }, tags: { operation: 'admin_login' } }), 'admin login');
  const board = expectOk(http.get(endpoint(`/api/v1/admin/events/${eventId}/leaderboard`), { tags: { operation: 'leaderboard' } }), 'leaderboard');
  check(board, { 'leaderboard matches the selected event': (r) => r.json().event_id === eventId });
  return login.json().csrf_token;
}
