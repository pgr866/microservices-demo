# 0035. A CI of actions, with no scripts inside

- Status: Accepted; nobody checks that every job is waited for, nor that every service is in the matrix, since [0038](0038-the-tools-check-and-sign.md); the stages and the images are built with a command, and not with an action, and what the linter says is only printed, since [0042](0042-a-ci-without-a-cache-of-what-is-compiled.md)
- Date: 2026-12-22

## Context

`ci.yaml` had 522 lines, and 182 of them were shell. The stages of each `Dockerfile.dev` did the checks and left what each one said in files ([ADR 0014](0014-the-ci-of-the-services.md)), and the workflow read those files, decided, wrote a message of its own for each case and drew a table with everything. Whoever opened the file found programs without tests of their own, in the place that is hardest to try. The author asked for actions instead.

Most of that shell did again what was already there: the stages `test`, `race`, `format-check` and `vulncheck`, written for people, read the same files and do fail.

## Decision

**Each step of `ci.yaml` is an action, or one command that also works on any machine with Docker.**

| What | Who does it now |
|---|---|
| Tests, data races, format, `govulncheck` | `docker/build-push-action`, with the stage of that name. The stage `reports`, built before, has already done the work: these only read the verdict |
| The least coverage | The stage `test` of each service, with its number (`MINIMUM_COVERAGE`). It is the same on a computer as in the CI |
| That there is some test | The same: without tests the coverage is 0, or there is none |
| What the linter says, next to the code | `reviewdog`, with how to read each linter in `.github/reviewdog.yaml` |
| The ten images | `docker/bake-action`, which reads `e2e/compose.yaml` |
| That every job passed | `re-actors/alls-green`, the only step of the job `ci` |
| That every job is waited for, every service is in the matrix, and tests and data races block | The check `ci` of `ci/checks.py`, tried with 13 ways of letting something through |

**The actions that bring their own linter or run the tests themselves stay out,** for the reasons of ADR 0014: they may not have the version of the Dockerfile. **So does `fail-on-empty` of `dorny/test-reporter`:** it only looks at whether there is a file, and Go leaves one without any test.

What ADR 0014 says of the stages, of what blocks and of the cache stays. This one replaces that the workflow reads the results, and where the minimums are.

## Consequences

- The workflow is about half as long, and what blocks is the same: each thing was broken again to see it in red.
- **There is no table with the ten services.** The summary has the tests that failed, and the tables of the images and of the platform, which their scripts write.
- **A red step says less.** It names the stage that failed, and why is in its log: the coverage that there is and the one there should be, or the line that doesn't compile.
- **A file without format, or a vulnerability that the code reaches, has no notice on its line:** its step shows the error, and the job stays green. The linter still has one.
- **If somebody takes `platform` out of the `needs` of `ci`, it says so in red and blocks nothing,** because it is the job that looks. Before, the job `ci` looked at itself. The others it does block.
- One action more of somebody else, `alls-green`, which gets no permission but to read.
