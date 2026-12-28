# 0042. A CI without a cache of what is compiled, and with the commands of the READMEs

- Status: Accepted. Changes the cache of [0014](0014-the-ci-of-the-services.md) and the actions of Docker of [0035](0035-a-ci-of-actions.md). What blocks a pull request doesn't change
- Date: 2026-12-28

## Context

`ci.yaml` had 264 lines and nine different actions, and the author has to be able to explain each one. Three things took more room than they were worth:

- **The cache of what Go compiles and Gradle downloads.** It took two actions, twice: one to move those folders out of Docker and into it, and the other to keep them in GitHub.
- **The actions of Docker,** with six or seven lines each to say what `docker build` says in one.
- **`reviewdog`,** a tool and its action to put what the linter says next to the code, with a file that told it how to read each of the five.

## Decision

**No cache of what is compiled.** It was worth it when the ten services were the whole CI, and it halved the time of those in Go. Now the slowest job is `shop`, and half a minute more in a service changes nothing.

| | With the cache | Without it |
|---|---|---|
| To build the ten images | 49 to 67 s, and some 20 to bring it and keep it | 99 to 157 s (the last 6 runs of the CD) |
| A service in Go | 49 to 109 s, depending on the day | 82 to 116 s |
| The whole CI | 2 min 15 s to 2 min 55 s | 3 min to 4 min 3 s (the first 3 runs) |

**The stages are built with `docker build`, almost as in the README of each service, and the ten images with `docker compose build`,** the same command as in the CD.

**What the linter says is printed in its step,** with a `cat` of what the stage `reports` left. Its stage, `lint`, isn't built as those of the format and `govulncheck` are: as each service has a finding left on purpose, it always fails, and it left ten errors in every run that only said «exit code 1». It was tried.

**When the shop fails, the log of each service is printed on the page of the run,** and not kept in a file to download.

**The cache of `platform` stays.** It is one action, and what it keeps are the schemas and the providers of Terraform, whose servers have refused a download.

## What is lost

- **Between one and two minutes** in each pull request, all of them in `shop`.
- **What avoided a refused download in `adservice`.** Maven Central said no (429) in two of the first three runs of the CI, on 4 December. The CD, which has never had a cache, has built the images 12 times without it. If it happens, the job is run again; if it happens often, the cache comes back, only for `adservice`.
- **What the linter says, next to the code.** It has to be looked for in the log of its step.

## Consequences

- From 264 lines to 177, one file less, and from nine actions to four: `checkout`, `cache`, the report of the tests and `alls-green`.
- **Tried with a test that fails and a data race made on purpose:** the stage is red and says which one. And with the five languages as they are.
