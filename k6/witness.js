// The user who watches (usuario testigo): RATE times a second, a new user opens the home page and a product,
// adds it to the cart and pays, and stops at the first page that fails, as a person would. In a pod of its
// own, so that the load can't slow it down. Each page leaves one line of JSON in the log, which mttr.py and
// slowdown.py read.
import exec from 'k6/execution';
import { ADDRESS, SUNGLASSES, VALID_CARD, addToCart, checkout, home, product } from '../e2e/lib/shop.js';
import { baseOptions, constantRate, ok, params, submetrics, summary } from './lib/run.js';

const STEPS = [
  ['home', () => home(params('home'))],
  ['product', () => product(SUNGLASSES, params('product'))],
  ['add_to_cart', () => addToCart(SUNGLASSES, 1, params('add_to_cart'))],
  ['checkout', () => checkout(VALID_CARD, ADDRESS, params('checkout'))],
];

export const options = {
  ...baseOptions('witness'),
  // Five requests a purchase: the four pages, and the cart, where adding to it redirects.
  scenarios: constantRate('witness', 2, 5),
  thresholds: submetrics([
    'http_req_duration{scenario:witness}',
    'http_req_failed{scenario:witness}',
    'http_reqs{scenario:witness}',
    'dropped_iterations{scenario:witness}',
    ...STEPS.map(([name]) => `http_req_duration{scenario:witness,name:${name}}`),
  ]),
};

// k6 empties the cookies before each purchase: a new user, with an empty cart.
export default function () {
  for (const [step, load] of STEPS) {
    const start = Date.now();
    const res = load();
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
    if (!ok(res)) return;
  }
}

export function handleSummary(data) {
  return summary(data, 'witness');
}
