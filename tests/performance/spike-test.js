import { validateTarget, smokeEvaluatorFlow } from './common.js';

export const options = {
  scenarios: {
    evaluator_spike: {
      executor: 'ramping-vus',
      startVUs: 1,
      stages: [
        { duration: '1m', target: 10 },
        { duration: '20s', target: 50 },
        { duration: '2m', target: 50 },
        { duration: '30s', target: 1 },
        { duration: '1m', target: 1 },
        { duration: '20s', target: 100 },
        { duration: '2m', target: 100 },
        { duration: '1m', target: 0 },
      ],
    },
  },
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<1000', 'p(99)<2000'] },
};

export function setup() { validateTarget(); }
export default function () { smokeEvaluatorFlow({ write: false }); }
