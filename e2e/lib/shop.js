// One function per page or form, shared with the load and the witness of the campaign (k6/).
// Each takes the params of k6's http module last (tags, timeout...), optional.
import http from 'k6/http';

export const BASE_URL = __ENV.BASE_URL || 'http://localhost:8082';

// The nine products of the catalog (src/productcatalogservice/products.json).
export const PRODUCTS = [
  '0PUK6V6EV0',
  '1YMWWN1N4O',
  '2ZYFJ3GM2N',
  '66VCHSJNUP',
  '6E92ZMYYFZ',
  '9SIQT8TOJO',
  'L9ECAV7KIM',
  'LS4PSXUNUM',
  'OLJCESPC7Z',
];

export const SUNGLASSES = 'OLJCESPC7Z'; // category "accessories": has an ad

// The currencies frontend accepts (whitelistedCurrencies in src/frontend/main.go).
export const CURRENCIES = ['USD', 'EUR', 'CAD', 'JPY', 'GBP', 'TRY'];

export const ADDRESS = {
  email: 'someone@example.com',
  street_address: '1600 Amphitheatre Parkway',
  zip_code: '94043',
  city: 'Mountain View',
  state: 'CA',
  country: 'United States',
};

export const VALID_CARD = {
  credit_card_number: '4432801561520454',
  credit_card_expiration_month: '1',
  credit_card_expiration_year: String(new Date().getFullYear() + 1),
  credit_card_cvv: '672',
};

export const home = (params) => http.get(`${BASE_URL}/`, params);
export const product = (id, params) => http.get(`${BASE_URL}/product/${id}`, params);
export const cart = (params) => http.get(`${BASE_URL}/cart`, params);
export const emptyCart = (params) => http.post(`${BASE_URL}/cart/empty`, null, params);

export const addToCart = (productId, quantity, params) =>
  http.post(
    `${BASE_URL}/cart`,
    { product_id: productId, quantity: String(quantity) },
    params,
  );

export const setCurrency = (code, params) =>
  http.post(`${BASE_URL}/setCurrency`, { currency_code: code }, params);

export const checkout = (card = VALID_CARD, address = ADDRESS, params) =>
  http.post(`${BASE_URL}/cart/checkout`, { ...address, ...card }, params);

export const sessionCookie = () =>
  http.cookieJar().cookiesForURL(BASE_URL)['shop_session-id']?.[0];
