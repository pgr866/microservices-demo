// The load of load.js in steps, each at a higher rate than the last. Three uses:
//
// - The calibration (ADR 0006): against A, until the shop saturates. The rate of the campaign is 60 % of the
//   last step that held.
// - E1 (ADR 0012): the same few steps against each scenario, all of them (STOP=false).
// - To see the autoscaler of production work (docs/notas/autoscaling.md).
//
// RATES: the page loads a second of each step. STEP: how long each one lasts; its first 30 s don't count,
// while the shop gets used to the new rate. STOP: whether to end at the first step that fails.
import { page } from './lib/mix.js';
import { WARMUP, baseOptions, output, submetrics } from './lib/run.js';

const RATES = (__ENV.RATES || '20,40,60,80,100,120,140,160,180,200,220,240,260,280,300').split(',').map(Number);
const seconds = (text) => {
  const [, n, unit] = /^(\d+)(s|m)$/.exec(text);
  return Number(n) * (unit === 'm' ? 60 : 1);
};
const STEP = seconds(__ENV.STEP || '2m');
const SETTLE = 30;
const STOP = (__ENV.STOP || 'true') === 'true';

// A step holds if fewer than 1 % of its requests fail, its p95 is at most twice that of the first step, and
// k6 sent every iteration.
const FAILED = 0.01;
const SLOWER = 2;

const name = (i) => `s${String(i + 1).padStart(2, '0')}`;
const starts = (i) => seconds(WARMUP) + i * STEP;

// Each step is two scenarios of k6, one after the other: sNN_settle, which doesn't count, and sNN. With
// fewer virtual users than load.js: those of a stall of 5 s at 300 a second don't fit in memory (fault 36).
const shapeOf = (rate) => ({ executor: 'constant-arrival-rate', rate, timeUnit: '1s', preAllocatedVUs: rate, maxVUs: 2 * rate });
// The warm-up goes at the rate of the first step or, in E1, of the last one, so that the pause of
// currencyservice after ~10,000 calls is over before the first step (ADR 0013).
const scenarios = { warmup: { ...shapeOf(STOP ? RATES[0] : Math.max(...RATES)), duration: WARMUP } };
RATES.forEach((rate, i) => {
  scenarios[`${name(i)}_settle`] = { ...shapeOf(rate), startTime: `${starts(i)}s`, duration: `${SETTLE}s` };
  scenarios[name(i)] = { ...shapeOf(rate), startTime: `${starts(i) + SETTLE}s`, duration: `${STEP - SETTLE}s` };
});

const thresholds = submetrics(
  RATES.flatMap((_, i) => [
    `http_req_duration{scenario:${name(i)}}`,
    `http_req_failed{scenario:${name(i)}}`,
    `http_reqs{scenario:${name(i)}}`,
    `iterations{scenario:${name(i)}}`,
    `dropped_iterations{scenario:${name(i)}}`,
  ]),
);
// With STOP, the run ends when a step has failed beyond doubt. These limits are looser than those of a step
// that holds, because k6 looks at them from its first seconds, with few requests.
if (STOP) {
  RATES.forEach((rate, i) => {
    const abort = (threshold) => [{ threshold, abortOnFail: true, delayAbortEval: '10s' }];
    thresholds[`http_req_failed{scenario:${name(i)}}`] = abort('rate<0.05');
    thresholds[`http_req_duration{scenario:${name(i)}}`] = abort('p(95)<1000');
    thresholds[`dropped_iterations{scenario:${name(i)}}`] = abort(`count<${rate}`);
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

// One line per step, the last one that held and 60 % of it.
export function handleSummary(data) {
  const m = (metric, i) => data.metrics[`${metric}{scenario:${name(i)}}`]?.values;
  const steps = [];
  for (const [i, rate] of RATES.entries()) {
    const duration = m('http_req_duration', i);
    if (!duration || duration.count === 0) break; // the run ended before it
    // The last step may have been cut.
    const measured = Math.min(STEP - SETTLE, data.state.testRunDurationMs / 1000 - (starts(i) + SETTLE));
    steps.push({
      step: name(i),
      rate,
      sent: (m('iterations', i)?.count ?? 0) / measured,
      dropped: m('dropped_iterations', i)?.count ?? 0,
      failed: m('http_req_failed', i)?.rate ?? 0,
      p50: duration.med,
      p95: duration['p(95)'],
      p99: duration['p(99)'],
    });
  }
  let saturation = null;
  let reason = 'every step held: raise RATES';
  // The shop first: a saturated shop also leaves k6 short of virtual users, as its pages take longer.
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
  return output(lines, data, { steps, saturation, campaign, reason });
}
