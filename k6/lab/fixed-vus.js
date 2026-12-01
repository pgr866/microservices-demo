// The load of load.js with a fixed number of users instead of a fixed rate (a closed model), only
// to see what the campaign avoids (fault 35): VUS users, each loading a page of the same mix,
// waiting THINK seconds and loading the next. When the shop answers at once, VUS / THINK pages a
// second, RATE; when it slows down, fewer, since no user asks for a page before the last one came
// back. See ../README.md.
import { sleep } from 'k6';
import { page } from '../lib/mix.js';
import { DURATION, WARMUP, baseOptions, submetrics, summary } from '../lib/run.js';

const VUS = Number(__ENV.VUS || 10);
const RATE = Number(__ENV.RATE || 20);
const THINK = VUS / RATE;

export const options = {
  ...baseOptions('fixed-vus'),
  scenarios: {
    warmup: { executor: 'constant-vus', vus: VUS, duration: WARMUP },
    load: { executor: 'constant-vus', vus: VUS, duration: DURATION, startTime: WARMUP },
  },
  noCookiesReset: true,
  thresholds: submetrics([
    'http_req_duration{scenario:load}',
    'http_req_failed{scenario:load}',
    'http_reqs{scenario:load}',
    'iterations{scenario:load}',
  ]),
};

export default function () {
  page();
  sleep(THINK);
}

export function handleSummary(data) {
  return summary(data, 'load');
}
