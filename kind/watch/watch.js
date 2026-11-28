// A single user who loads a product page ten times a second and prints a line each time the
// answer changes: when the shop went down, and for how long it was up or down before. Every
// 10 s it also prints the latency of the requests of those 10 s.
import http from 'k6/http';
import { sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://frontend';
// Needs productcatalogservice, currencyservice and cartservice; adservice and
// recommendationservice are optional for this page.
const PAGE = `${BASE_URL}/product/OLJCESPC7Z`;
const WINDOW_MS = 10000;

export const options = {
  scenarios: {
    watch: { executor: 'constant-vus', vus: 1, duration: '24h' },
  },
  discardResponseBodies: true,
};

// Kept across iterations: there is only one VU.
let current = null;
let win = { start: Date.now(), durations: [] };

// HH:MM:SS.mmm in UTC, the time zone of the logs of the services.
const clock = (ms) => new Date(ms).toISOString().slice(11, 23);

// The value below which a fraction q of the sorted durations fall.
const quantile = (sorted, q) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];

function printLatency(now) {
  const sorted = win.durations.sort((a, b) => a - b);
  if (sorted.length > 0) {
    const ms = (v) => `${Math.round(v)} ms`;
    console.log(
      `${clock(now)}  latency  p50 ${ms(quantile(sorted, 0.5))}  p95 ${ms(quantile(sorted, 0.95))}` +
        `  max ${ms(sorted[sorted.length - 1])}  (${sorted.length} requests)`,
    );
  }
  win = { start: now, durations: [] };
}

export default function () {
  // A state starts when the first request that saw it was sent.
  const sent = Date.now();
  if (sent - win.start >= WINDOW_MS) {
    printLatency(sent);
  }
  const res = http.get(PAGE, { timeout: '10s' });
  // 0: no HTTP answer at all (connection refused, reset or timed out).
  const status = res.status === 0 ? `0 (${res.error})` : String(res.status);
  win.durations.push(res.timings.duration);

  if (current === null) {
    console.log(`${clock(sent)}  ${status}`);
  } else if (status !== current.status) {
    const seconds = ((sent - current.since) / 1000).toFixed(1);
    console.log(
      `${clock(sent)}  ${status}  after ${seconds} s of ${current.status} (${current.count} requests)`,
    );
  }
  if (current === null || status !== current.status) {
    current = { status, since: sent, count: 0 };
  }
  current.count++;
  sleep(0.1);
}
