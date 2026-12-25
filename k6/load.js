// The load of the campaign: RATE page loads a second, however long the shop takes to answer; WARMUP first
// and then DURATION, which is what counts. See README.md.
import { PAGES, page } from './lib/mix.js';
import { baseOptions, constantRate, submetrics, summary } from './lib/run.js';

const STATUSES = [0, 400, 403, 404, 422, 429, 500, 502, 503, 504];

export const options = {
  ...baseOptions('load'),
  // 1.2 requests a page load: adding to the cart and changing the currency (20 %) redirect.
  scenarios: constantRate('load', 20, 1.2),
  // Each virtual user keeps its cookies: a returning user, with a session, a currency and a cart.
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
