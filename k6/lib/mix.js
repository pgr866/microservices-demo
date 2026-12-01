// The page mix of the campaign load: one page load per iteration, picked by weight, through the
// shop's pages and forms of e2e/lib/shop.js. Between them they reach the ten services: the catalog,
// currency, cart and ads on almost every page, recommendations on products and the cart, shipping on
// the cart, and checkout, payment, shipping and email on each order.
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

// Each VU keeps its cookies across its iterations (noCookiesReset in load.js): a returning user,
// with a session and a cart of their own. This counts what is in the cart, so that an order is
// only placed with something in it (an empty cart is a 400, an error of the user's).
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

// [name, weight, page]: the share of page loads of each, out of 100. Mostly browsing, as in
// Google's Locust load this replaces; adding to the cart (a POST that redirects to the cart page)
// three times as often as ordering, so that a cart holds a few products when it is paid.
// Changing the currency redirects to the home page.
export const PAGES = [
  ['home', 20, () => home(params('home'))],
  ['product', 45, () => product(pick(PRODUCTS), params('product'))],
  ['cart', 10, () => cart(params('cart'))],
  ['add_to_cart', 15, add],
  ['set_currency', 5, () => setCurrency(pick(CURRENCIES), params('set_currency'))],
  ['checkout', 5, buy],
];

const TOTAL = PAGES.reduce((sum, [, weight]) => sum + weight, 0);

// One page load, picked by weight.
export function page() {
  let r = Math.random() * TOTAL;
  for (const [, weight, load] of PAGES) {
    r -= weight;
    if (r < 0) return load();
  }
  return PAGES[0][2]();
}
