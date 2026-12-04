// The load and the witness of the campaign (../k6) against the shop, once: every page of the mix, and a whole
// purchase. Their own scripts end as passed whatever happens, because in a run what happens is the result, and
// nothing else executes them outside of the cluster.
import { check } from 'k6';
import { PAGES } from '../k6/lib/mix.js';
import { ok } from '../k6/lib/run.js';
import witness from '../k6/witness.js';
import load from '../k6/load.js';
import { whole } from './lib/whole.js';

export const options = {
  vus: 1,
  iterations: 1,
  thresholds: { checks: ['rate==1'], http_req_failed: ['rate==0'] },
};

export default whole(() => {
  for (const [name, , page] of PAGES) {
    check(page(), { [`${name} works`]: ok });
  }
  load();
  witness();
});
