# 0014. The CI of the services: the stages check, the workflow only reads

- Status: Accepted; the workflow no longer reads the results, and the minimums of coverage are in the stages, since [0035](0035-a-ci-of-actions.md); there is no cache of what is compiled, nor `reviewdog`, since [0042](0042-a-ci-without-a-cache-of-what-is-compiled.md)
- Date: 2026-12-04

## Context

Ten services in five languages need the same of a CI: tests, coverage, linter and format. Each service already had a stage of its `Dockerfile.dev` for each thing, with its tools in a fixed version. Task 6 had a list of actions to show the results, one or two for each language. Looked at one by one:

| Action | What was wrong with it |
|---|---|
| `gwatts/go-coverage-action` | It runs the tests itself, with the Go of the runner. Its last version is of March 2024 |
| `ArtiomTr/jest-coverage-report-action` | Its last version is of September 2024, and it writes comments, which needs permission to write |
| `irongut/CodeCoverageSummary` | Its last version is of July 2022 |
| `madrapps/jacoco-report` | Nothing wrong, but only for Java, and it also writes comments |
| `golangci/golangci-lint-action`, `astral-sh/ruff-action` | They install a linter of their own, which may not be that of the Dockerfile |
| `reviewdog/action-eslint` | It installs ESLint again on the runner and runs it with the Node that is there |
| `dorny/test-reporter` | It reads reports and is alive, but a Go service that doesn't compile is a success for it |

## Decision

**Each service does its checks in its `Dockerfile.dev`, and leaves the same files:** reports, one number for the coverage, what each command printed and its exit code. The workflow has no language in it but for the formats of two of those files ([note](../notes/ci.md)).

**The exit code of each tool decides,** and the actions only show. `dorny/test-reporter` stays to show the tests in the summary of the run. `reviewdog`, which was for Java and .NET, puts in the code what the five linters say. The coverage needs no action: the stage writes the total that its tool gives, and it is compared with the minimum.

**Tests, coverage and data races block; linter and format inform.** The format was decided before. A linter that blocks makes people silence it, and here there is a finding in each service that has to stay.

**All the services in every pull request,** and one last check, `ci`, that sums up the others and is the only one to be required.

**Only the cache that pays for itself:** what Go compiles and what Gradle downloads.

## Consequences

- What the CI says can be had on any machine with Docker, with the same commands and the same numbers.
- The stages `test` and `coverage` are now one, `test`.
- A new service needs an entry in the matrix, and the CI fails without it.
- The minimums of coverage are in the workflow. The table of [`services.md`](../services.md) repeats them.
- A pull request that only touches a document waits for the ten services, about a minute.
- Whatever joins the CI later goes in the same workflow and in the `needs` of `ci`.
