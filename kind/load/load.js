// Background load for the hand experiments: RATE page loads a second, whatever the shop's
// latency (constant arrival rate), half of them the home page and half a product page.
import http from 'k6/http';

const BASE_URL = __ENV.BASE_URL || 'http://frontend';
const RATE = Number(__ENV.RATE || 50);
const PRODUCTS = [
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

export const options = {
  scenarios: {
    load: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1s',
      duration: '24h',
      preAllocatedVUs: Math.max(10, RATE),
      maxVUs: RATE * 20,
    },
  },
  discardResponseBodies: true,
};

export default function () {
  if (Math.random() < 0.5) {
    http.get(`${BASE_URL}/`, { timeout: '10s' });
  } else {
    const id = PRODUCTS[Math.floor(Math.random() * PRODUCTS.length)];
    http.get(`${BASE_URL}/product/${id}`, { timeout: '10s' });
  }
}
