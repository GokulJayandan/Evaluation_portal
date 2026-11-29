import { validateTarget, smokeEvaluatorFlow } from './common.js';

const vus = Number(__ENV.MAX_VUS || 25);
export const options = {
  scenarios: { scoring_concurrency: { executor: 'per-vu-iterations', vus, iterations: 1, maxDuration: '10m' } },
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<1000', 'p(99)<2000'] },
};

export function setup() { validateTarget(); }
export default function () { smokeEvaluatorFlow({ write: true }); }
