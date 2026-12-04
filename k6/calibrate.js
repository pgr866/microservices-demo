// The load of load.js at a rate that goes up in steps. Two uses:
//
// - The calibration of the campaign (ADR 0006), against scenario A until the shop saturates: the rate
//   of the campaign is 60 % of the last step it held.
// - E1, the cost of each scenario without a fault (ADR 0012), the same steps against each one, every
//   one of them (STOP=false).
//
// RATES: the steps, page loads a second (20, 40... 300). WARMUP: before the first one (3m): a shop just
// deployed is slower, and the first step is what the others are compared with. STEP: how long each
// lasts (2m), of which the first SETTLE (30s) is left out, while the shop adjusts to the new rate. STOP
// (true): end the run at the first step that fails, instead of loading a saturated shop for nothing.
//
// The warm-up goes at the rate of the first step, or, if every step is run (STOP=false), of the last
// one: what a shop does after so many calls has to have happened before the first step, and at a low
// rate it happens in the middle of one (ADR 0013).
//
// A step holds if, after its first 30 s:
//   1. Less than 1 % of the requests failed.
//   2. The p95 of the requests is at most twice that of the first step: the shop answers as fast as
//      when idle, give or take, rather than queueing.
//   3. k6 sent the rate asked: no iteration dropped. Otherwise, with the shop answering, the step
//      measured k6, not the shop, and the calibration isn't valid: give k6 more CPU (fault 36).
import { page } from './lib/mix.js';
import { WARMUP, baseOptions, submetrics } from './lib/run.js';

const RATES = (__ENV.RATES || '20,40,60,80,100,120,140,160,180,200,220,240,260,280,300').split(',').map(Number);
const seconds = (text) => {
  const [, n, unit] = /^(\d+)(s|m)$/.exec(text);
  return Number(n) * (unit === 'm' ? 60 : 1);
};
const STEP = seconds(__ENV.STEP || '2m');
const SETTLE = seconds(__ENV.SETTLE || '30s');
const FIRST = seconds(WARMUP); // when the first step starts
const STOP = (__ENV.STOP || 'true') === 'true';

const FAILED = 0.01;
const SLOWER = 2;

const name = (i) => `s${String(i + 1).padStart(2, '0')}`;

// Each step is two k6 scenarios at the same rate, one after the other: sNN_settle and sNN, so that
// the summary and the series of each step leave its first seconds out. The VUs of a latency up to
// 1 s, the p95 at which the run stops, up to twice that on demand: not those of a stall up to
// frontend's deadline, as in load.js. k6 creates up front the VUs of its largest step, and those
// of 300 page loads a second for 5 s, ~1.5 GiB, got it killed for lack of memory before it sent a
// single request (fault 36).
const shapeOf = (rate) => ({ executor: 'constant-arrival-rate', rate, timeUnit: '1s', preAllocatedVUs: rate, maxVUs: 2 * rate });
const scenarios = { warmup: { ...shapeOf(STOP ? RATES[0] : Math.max(...RATES)), duration: WARMUP } };
RATES.forEach((rate, i) => {
  const shape = shapeOf(rate);
  scenarios[`${name(i)}_settle`] = { ...shape, startTime: `${FIRST + i * STEP}s`, duration: `${SETTLE}s` };
  scenarios[name(i)] = { ...shape, startTime: `${FIRST + i * STEP + SETTLE}s`, duration: `${STEP - SETTLE}s` };
});

// Every step in the summary; and, with STOP, the run ends at a step past saturation beyond doubt:
// 5 % failed, a p95 of 1 s, or a second's worth of iterations dropped. Looser than the criterion,
// since k6 checks them every few seconds from the first requests of a step, few and noisy; whether
// a step held is decided at the end, over the whole step and against the first (handleSummary).
const thresholds = submetrics(
  RATES.flatMap((_, i) => [
    `http_req_duration{scenario:${name(i)}}`,
    `http_req_failed{scenario:${name(i)}}`,
    `http_reqs{scenario:${name(i)}}`,
    `iterations{scenario:${name(i)}}`,
    `dropped_iterations{scenario:${name(i)}}`,
  ]),
);
if (STOP) {
  RATES.forEach((rate, i) => {
    const abort = (threshold) => ({ threshold, abortOnFail: true, delayAbortEval: '10s' });
    thresholds[`http_req_failed{scenario:${name(i)}}`] = [abort('rate<0.05')];
    thresholds[`http_req_duration{scenario:${name(i)}}`] = [abort('p(95)<1000')];
    thresholds[`dropped_iterations{scenario:${name(i)}}`] = [abort(`count<${rate}`)];
  });
}

export const options = {
  ...baseOptions('calibration'),
  scenarios,
  noCookiesReset: true,
  thresholds,
};

export default function () {
  page();
}

// One line per step and the verdict: the last step held, from the first, and 60 % of it.
export function handleSummary(data) {
  const m = (key) => data.metrics[key]?.values;
  const steps = [];
  for (const [i, rate] of RATES.entries()) {
    const s = name(i);
    const duration = m(`http_req_duration{scenario:${s}}`);
    if (!duration || duration.count === 0) break; // not reached
    const iterations = m(`iterations{scenario:${s}}`)?.count ?? 0;
    // The seconds the step was measured: all of them, but the last one if the run stopped there.
    const measured = Math.min(STEP - SETTLE, data.state.testRunDurationMs / 1000 - (FIRST + i * STEP + SETTLE));
    steps.push({
      step: s,
      rate,
      sent: iterations / measured,
      dropped: m(`dropped_iterations{scenario:${s}}`)?.count ?? 0,
      failed: m(`http_req_failed{scenario:${s}}`)?.rate ?? 0,
      p50: duration.med,
      p95: duration['p(95)'],
      p99: duration['p(99)'],
    });
  }
  let saturation = null;
  let reason = 'every step held: raise RATES';
  // The shop first: a saturated shop also leaves k6 short of VUs, as its pages take longer.
  for (const step of steps) {
    if (step.failed >= FAILED) reason = `${(100 * step.failed).toFixed(1)} % failed at ${step.rate}`;
    else if (step.p95 > SLOWER * steps[0].p95) reason = `p95 ${step.p95.toFixed(0)} ms at ${step.rate}, over ${SLOWER} x ${steps[0].p95.toFixed(0)} ms`;
    else if (step.dropped > 0) reason = `k6 dropped iterations at ${step.rate} with the shop answering: not valid, give k6 more CPU`;
    else {
      saturation = step.rate;
      continue;
    }
    break;
  }
  const campaign = saturation === null ? null : Math.floor(0.6 * saturation);
  const lines = steps.map(
    (s) =>
      `${s.step}  ${String(s.rate).padStart(4)} asked  ${s.sent.toFixed(1).padStart(6)} sent  ${String(s.dropped).padStart(4)} dropped` +
      `  ${(100 * s.failed).toFixed(2).padStart(6)} % failed  p50 ${s.p50.toFixed(1)} ms  p95 ${s.p95.toFixed(1)} ms  p99 ${s.p99.toFixed(1)} ms`,
  );
  lines.push(`saturation: ${saturation ?? 'none'} page loads a second (${reason}); campaign: ${campaign ?? 'none'}`);
  const compact = { steps, saturation, campaign, reason, metrics: Object.fromEntries(Object.entries(data.metrics).map(([k, v]) => [k, v.values])) };
  return { stdout: `${lines.join('\n')}\nSUMMARY ${JSON.stringify(compact)}\n` };
}
