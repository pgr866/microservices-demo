// The load of the campaign: RATE page loads a second, whatever the shop's latency (a constant
// arrival rate), with the mix of lib/mix.js, against the frontend of one scenario. WARMUP first,
// then DURATION of measurement. See README.md.
import { PAGES, page } from './lib/mix.js';
import { baseOptions, constantRate, submetrics, summary } from './lib/run.js';

const STATUSES = [0, 400, 403, 404, 422, 429, 500, 502, 503, 504];

export const options = {
  ...baseOptions('load'),
  // 1.2 requests a page load: adding to the cart and changing the currency (20 %) redirect.
  scenarios: constantRate('load', 20, 1.2),
  // A returning user keeps the cookies of their session (and so their cart and currency) from one
  // page to the next.
  noCookiesReset: true,
  thresholds: submetrics([
    'http_req_duration{scenario:load}',
    'http_req_failed{scenario:load}',
    'http_reqs{scenario:load}',
    'iterations{scenario:load}',
    'dropped_iterations{scenario:load}',
    ...PAGES.map(([name]) => `http_req_duration{scenario:load,name:${name}}`),
    ...STATUSES.map((s) => `http_reqs{scenario:load,status:${s}}`),
  ]),
};

export default function () {
  page();
}

export function handleSummary(data) {
  return summary(data, 'load');
}
