// The user who watches (usuario testigo): RATE times a second, a new user goes through the same
// purchase, the home page, a product, adding it to the cart and placing the order, and stops at
// the first page that fails, as a person would. Apart from the load, in a pod of its own, at its
// own pace: what it measures is what a user lives through while the load and the faults run.
// Each page leaves one line of JSON in the log, for the second recovery time (k6/mttr.py).
import exec from 'k6/execution';
import { Counter } from 'k6/metrics';
import { ADDRESS, SUNGLASSES, VALID_CARD, addToCart, checkout, home, product } from '../e2e/lib/shop.js';
import { baseOptions, constantRate, ok, params, submetrics, summary } from './lib/run.js';

const STEPS = [
  ['home', () => home(params('home'))],
  ['product', () => product(SUNGLASSES, params('product'))],
  ['add_to_cart', () => addToCart(SUNGLASSES, 1, params('add_to_cart'))],
  ['checkout', () => checkout(VALID_CARD, ADDRESS, params('checkout'))],
];

// Purchases started, by outcome: completed, or failed at a step.
const journeys = new Counter('journeys');

export const options = {
  ...baseOptions('witness'),
  // Five requests a purchase: four pages, and the cart page after adding to it (a redirect).
  scenarios: constantRate('witness', 2, 5),
  thresholds: submetrics([
    'http_req_duration{scenario:witness}',
    'http_req_failed{scenario:witness}',
    'http_reqs{scenario:witness}',
    'dropped_iterations{scenario:witness}',
    'journeys{scenario:witness,outcome:completed}',
    'journeys{scenario:witness,outcome:failed}',
    ...STEPS.map(([name]) => `http_req_duration{scenario:witness,name:${name}}`),
  ]),
};

// k6 empties the cookies of a VU before each iteration: each purchase is a new user, with a new
// session and an empty cart.
export default function () {
  for (const [step, load] of STEPS) {
    const start = Date.now();
    const res = load();
    // When the page was asked for and how long it took, redirect included, to the millisecond.
    console.log(
      JSON.stringify({
        t: start,
        ms: Date.now() - start,
        phase: exec.scenario.name,
        step,
        status: res.status,
        error: res.error_code || undefined,
      }),
    );
    if (!ok(res)) {
      journeys.add(1, { outcome: 'failed', step });
      return;
    }
  }
  journeys.add(1, { outcome: 'completed' });
}

export function handleSummary(data) {
  return summary(data, 'witness');
}
