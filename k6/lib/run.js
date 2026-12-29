// What the load, the witness and the calibration share: how long a run lasts, the labels of its metrics,
// how many virtual users it needs and the summary it leaves.

export const WARMUP = __ENV.WARMUP || '3m';
export const DURATION = __ENV.DURATION || '5m';

// How long k6 waits for a page, in seconds. frontend cuts at 5 (504), so who cuts is the shop and not k6,
// unless frontend has no CPU left to do it (fault 75).
const PATIENCE = 10;
export const params = (name) => ({ tags: { name }, timeout: `${PATIENCE}s` });

// An answer the user can use. 0 is no answer at all.
export const ok = (res) => res.status >= 200 && res.status < 400;

// RATE iterations a second, however long the shop takes: the warm-up and the measurement, as two scenarios
// of k6, so that the numbers of the second leave the first out. `requests`: those of an iteration.
//
// A virtual user (VU) does one iteration at a time. If the shop hangs, each request waits as long as k6
// lets it, and the next iterations need other VUs. They are all created before the start: one created
// during a stall comes too late, and its iteration is never sent (fault 36).
export function constantRate(measure, defaultRate, requests) {
  const rate = Number(__ENV.RATE || defaultRate);
  const vus = Math.ceil(rate * (PATIENCE * requests + 1));
  const shape = { executor: 'constant-arrival-rate', rate, timeUnit: '1s', preAllocatedVUs: vus, maxVUs: vus };
  return {
    warmup: { ...shape, duration: WARMUP },
    [measure]: { ...shape, duration: DURATION, startTime: WARMUP },
  };
}

// Every metric says which scenario, run and role it is of: without it, the two pods of k6 would write over
// each other in Prometheus. The system tags leave the URL out, which would make a series for each product.
export function baseOptions(role) {
  return {
    tags: { namespace: __ENV.NAMESPACE || 'boutique', run: __ENV.RUN || 'local', role },
    systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
    summaryTrendStats: ['min', 'med', 'avg', 'p(90)', 'p(95)', 'p(99)', 'max', 'count'],
    discardResponseBodies: true,
  };
}

// The summary of k6 only counts apart (the measurement, a page, a status) what a threshold names. These
// always pass: they are there to be counted.
export function submetrics(names) {
  const always = (name) => {
    if (name.startsWith('http_req_duration')) return 'max>=0'; // a trend
    if (name.startsWith('http_req_failed')) return 'rate>=0'; // a rate
    return 'count>=0'; // a counter
  };
  return Object.fromEntries(names.map((name) => [name, [always(name)]]));
}

// The end of the log: some lines for a person and, after the word SUMMARY, every number as JSON (collect.py).
export function output(lines, data, more = {}) {
  const metrics = Object.fromEntries(Object.entries(data.metrics).map(([name, metric]) => [name, metric.values]));
  return { stdout: `${lines.join('\n')}\nSUMMARY ${JSON.stringify({ ...more, metrics })}\n` };
}

export function summary(data, measure) {
  const ms = (x) => `${x.toFixed(1)} ms`;
  const lines = [];
  for (const [name, { type, values: v }] of Object.entries(data.metrics)) {
    if (!name.includes(`scenario:${measure}`)) continue;
    if (type === 'trend') {
      lines.push(`${name}  p50 ${ms(v.med)}  p95 ${ms(v['p(95)'])}  p99 ${ms(v['p(99)'])}  max ${ms(v.max)}  (${v.count})`);
    } else if (type === 'rate') {
      lines.push(`${name}  ${(100 * v.rate).toFixed(2)} %  (${v.passes} of ${v.passes + v.fails})`);
    } else {
      lines.push(`${name}  ${v.count}`);
    }
  }
  return output(lines.sort(), data);
}
