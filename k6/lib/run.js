// What every script of the campaign shares: the labels of its metrics, the deadline of a request,
// the shape of a run (a warm-up, then the measurement) and the summary it leaves. See ../README.md.

// The scenario under test, by its namespace, and the run: every metric of k6 carries both, in its
// summary and in Prometheus, along with the role of the process (load, witness...). Two k6 pods
// that pushed the same series without a label of their own would overwrite each other's samples.
export const NAMESPACE = __ENV.NAMESPACE || 'boutique';
export const RUN = __ENV.RUN || 'local';

// How long the warm-up and the measurement last. The rate (RATE, iterations a second) has a
// default of its own in each script.
export const WARMUP = __ENV.WARMUP || '1m';
export const DURATION = __ENV.DURATION || '5m';

// frontend cuts every request at its REQUEST_TIMEOUT, 5 s, and answers 504: k6 waits up to 10 s,
// so that the cut is always the shop's, never k6's. No retries: k6 never retries a request, and an
// arrival-rate executor never repeats an iteration that failed.
export const TIMEOUT = '10s';

export const params = (name) => ({ tags: { name }, timeout: TIMEOUT });

// An answer the user can use: 2xx, or a redirect (3xx), which k6 follows. 0 is no answer at all.
export const ok = (res) => res.status >= 200 && res.status < 400;

const seconds = (text) => {
  const units = { ms: 0.001, s: 1, m: 60, h: 3600 };
  return [...String(text).matchAll(/(\d+(?:\.\d+)?)(ms|s|m|h)/g)].reduce(
    (sum, [, n, unit]) => sum + Number(n) * units[unit],
    0,
  );
};

// Virtual users (VUs) for an arrival-rate executor. Each VU runs one iteration at a time, so k6
// needs rate x latency of them (Little's law): ~2 at 50 iterations a second and 40 ms. If the shop
// hangs until its deadline, rate x 10 s: k6 starts that many on demand, up to maxVUs, and past it
// drops iterations instead of sending them (dropped_iterations). MAX_VUS lowers the ceiling, to
// see what happens then (fault 36).
export function vus(rate) {
  return {
    preAllocatedVUs: Math.max(5, Math.ceil(rate / 2)),
    maxVUs: Number(__ENV.MAX_VUS || Math.max(20, Math.ceil(rate * (seconds(TIMEOUT) + 2)))),
  };
}

// A run at a constant arrival rate: RATE iterations a second whatever the shop's latency, first
// for WARMUP, then for DURATION. The two are k6 scenarios of their own, so the summary and the
// series of the measurement leave the warm-up out ({scenario:<measure>}).
export function constantRate(measure, defaultRate) {
  const rate = Number(__ENV.RATE || defaultRate);
  const shape = { executor: 'constant-arrival-rate', rate, timeUnit: '1s', ...vus(rate) };
  return {
    warmup: { ...shape, duration: WARMUP },
    [measure]: { ...shape, duration: DURATION, startTime: WARMUP },
  };
}

// The options every script shares. The system tags are those the analysis uses, not the URL (one
// series per product page) nor the TLS details; the trend stats are those of the summary.
export function baseOptions(role) {
  return {
    tags: { namespace: NAMESPACE, run: RUN, role },
    systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
    summaryTrendStats: ['min', 'med', 'avg', 'p(90)', 'p(95)', 'p(99)', 'max', 'count'],
    discardResponseBodies: true,
  };
}

// k6 only keeps in its summary the submetrics (a metric for the requests with some tags) that a
// threshold names. These thresholds always pass: they are there to be counted.
export function submetrics(names) {
  const always = (name) => {
    if (name.startsWith('http_req_duration')) return 'max>=0'; // a trend
    if (name.startsWith('http_req_failed')) return 'rate>=0'; // a rate
    return 'count>=0'; // a counter
  };
  return Object.fromEntries(names.map((name) => [name, [always(name)]]));
}

// The summary of a run, as one line of JSON after the word SUMMARY (k6/collect.py takes it from
// the log of the pod) and a few lines for a person: the submetrics of the measurement.
export function summary(data, measure) {
  const lines = [];
  for (const [name, metric] of Object.entries(data.metrics)) {
    if (!name.includes(`scenario:${measure}`)) continue;
    const v = metric.values;
    if (metric.type === 'trend') {
      const ms = (x) => `${x.toFixed(1)} ms`;
      lines.push(`${name}  p50 ${ms(v.med)}  p95 ${ms(v['p(95)'])}  p99 ${ms(v['p(99)'])}  max ${ms(v.max)}  (${v.count})`);
    } else if (metric.type === 'rate') {
      lines.push(`${name}  ${(100 * v.rate).toFixed(2)} %  (${v.passes} of ${v.passes + v.fails})`);
    } else {
      lines.push(`${name}  ${v.count}`);
    }
  }
  const compact = {
    namespace: NAMESPACE,
    run: RUN,
    state: data.state,
    metrics: Object.fromEntries(Object.entries(data.metrics).map(([k, m]) => [k, m.values])),
  };
  return { stdout: `${lines.sort().join('\n')}\nSUMMARY ${JSON.stringify(compact)}\n` };
}
