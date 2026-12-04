// A script of k6 that breaks halfway ends as passed: k6 writes the exception in its log, the checks that never ran
// don't count, and those that did were right. With whole(), breaking is one more check, which fails and says why.
import { check } from 'k6';

export const whole = (test) => (data) => {
  try {
    test(data);
  } catch (e) {
    check(null, { [`it runs to the end (${e})`]: () => false });
  }
};
