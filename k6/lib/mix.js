// The pages of the load, one per iteration, picked by weight. Between them they reach the ten services.
import {
  ADDRESS,
  CURRENCIES,
  PRODUCTS,
  VALID_CARD,
  addToCart,
  cart,
  checkout,
  home,
  product,
  setCurrency,
} from '../../e2e/lib/shop.js';
import { ok, params } from './run.js';

const pick = (list) => list[Math.floor(Math.random() * list.length)];

// What this virtual user has in its cart: paying for an empty one is an error of the user (400), not of the shop.
let inCart = 0;

function add() {
  const res = addToCart(pick(PRODUCTS), 1 + Math.floor(Math.random() * 3), params('add_to_cart'));
  if (ok(res)) inCart++;
  return res;
}

function buy() {
  if (inCart === 0) return add();
  const res = checkout(VALID_CARD, ADDRESS, params('checkout'));
  if (ok(res)) inCart = 0;
  return res;
}

// [name, out of every 100 page loads, page]
export const PAGES = [
  ['home', 20, () => home(params('home'))],
  ['product', 45, () => product(pick(PRODUCTS), params('product'))],
  ['cart', 10, () => cart(params('cart'))],
  ['add_to_cart', 15, add],
  ['set_currency', 5, () => setCurrency(pick(CURRENCIES), params('set_currency'))],
  ['checkout', 5, buy],
];

export function page() {
  let r = 100 * Math.random();
  for (const [, weight, load] of PAGES) {
    r -= weight;
    if (r < 0) return load();
  }
}
