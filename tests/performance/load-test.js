import { validateTarget, smokeEvaluatorFlow } from './common.js';

const maxVus = Number(__ENV.MAX_VUS || 100);
export const options = {
  stages: [
    { duration: '1m', target: 5 },
    { duration: '1m', target: 10 },
    { duration: '2m', target: 25 },
    { duration: '2m', target: 50 },
    { duration: '2m', target: maxVus },
    { duration: '3m', target: maxVus },
    { duration: '1m', target: 0 },
  ],
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<1000', 'p(99)<2000'] },
};

export function setup() { validateTarget(); }
export default function () { smokeEvaluatorFlow({ write: true }); }
