import { validateTarget, smokeEvaluatorFlow, adminLeaderboard } from './common.js';

export const options = {
  vus: 2,
  duration: '30s',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{operation:health_live}': ['p(95)<1000'],
  },
};

export function setup() {
  validateTarget();
  smokeEvaluatorFlow({ write: false });
  adminLeaderboard();
  return {};
}

export default function () {
  const criteria = smokeEvaluatorFlow({ write: __ENV.PERF_SMOKE_WRITE !== 'no' });
  if (!criteria.length) throw new Error('Expected at least one published criterion.');
}
