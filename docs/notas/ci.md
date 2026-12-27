# The CI of the ten services

The first half of Task 6: every pull request says by itself whether the ten services are still fine. Here, how it is organized so that five languages don't need five pipelines, what blocks a pull request and what only informs, what a cache saves once measured, and where a CI is green without having checked anything. The workflow is [`ci.yaml`](../../.github/workflows/ci.yaml); the decisions and the actions that were left out, in [ADR 0014](../adr/0014-the-ci-of-the-services.md) and [ADR 0035](../adr/0035-a-ci-of-actions.md). The images, the whole shop and the manifests are the second half, in [ci-platform.md](ci-platform.md).

## What it is

- **A workflow** is a file with jobs; **a job** runs on a machine of its own, new each time (a *runner*), and is **a check** of the pull request, green or red.
- **A matrix** is one job written once and run with different values: here, ten services at the same time.
- **An annotation** is a message that a job leaves on a line of the code, and that the pull request shows next to it. An error is red and a warning is yellow, but the color blocks nothing: a job is red only if one of its steps ends with an exit code other than 0.
- **A required check** is one without which GitHub doesn't let anyone merge. That is the only thing that blocks. A red check that isn't required is a notice.

## How it is organized

**The same shape for the ten.** The differences between languages stay in the `Dockerfile.dev` of each service, where they already were. Its stage `reports` runs everything and leaves the same files in all of them, and what each check says is in those:

| File | What it holds |
|---|---|
| `test/` | The report of the tests, in the format of the language |
| `coverage.txt` | The coverage, one number |
| `test.log`, `lint.log`, `format-check.log`, `race.log`, `vulncheck.log` | What each command printed |
| `test.exit`, `lint.exit`, `format-check.exit`, `race.exit`, `vulncheck.exit` | Its exit code |

The stage `test` has the least coverage of the service too. A service of a sixth language would be those files, an entry in the matrix and, in `.github/reviewdog.yaml`, how to read its linter.

**A check that fails doesn't fail there.** A `docker build` gives either its files or an error, never both. With the tests run the usual way, there would be a report every time except when a test fails. So each command leaves its exit code in a file and the stage always ends well. The stages with a name (`test`, `lint`, `race`, `format-check`, `vulncheck`) read that file and do fail. They are the ones that people use, and the next steps of the job: each one is an action that builds its stage, which finds the work done and only gives the verdict. There are no scripts in the workflow ([ADR 0035](../adr/0035-a-ci-of-actions.md)).

**One run of the tests** gives the report and the coverage. They were two stages that ran them twice.

**Always the ten,** not only those that a pull request touches. It takes as long as the slowest one, about a minute, and the machines are free for a public repository. A filter of paths saves that minute and brings two ways of failing without a word: a path that nobody thought of, and a required check that never runs and leaves the pull request waiting for good.

**`main` runs it too,** to see the result of the merge and to leave its cache to the pull requests that come after.

## What blocks and what informs

| Blocks: red | Only informs: yellow, and the job green |
|---|---|
| A test that fails, or a service that doesn't compile | What the linter finds |
| Not one test run | A file without format |
| The coverage under the minimum of the service | |
| A data race in Go: two goroutines that use the same memory at once | |
| A service of `src/` that nobody checked | A known vulnerability that the code in Go reaches |

**The race detector** is the tests again with `-race`, in a stage of their own. It needs a C compiler, which the Alpine image doesn't bring. It works on Alpine: it was checked with a race made on purpose, which the normal tests pass.

**Each coverage is the total that its own tool gives:** statements in Go and Node, instructions in Java, lines in .NET, lines and branches in Python. They can't be compared between languages, only with the minimum of the service. The ten were the same in the CI, in the local stage and in the stage that there was before.

**Whoever opens the pull request sees** a check for each service; what the linter says, next to the code; the stage that failed, with the reason in the log of its step; and, in the summary of the run, the tests that failed and the tables of the images and of the platform. The CI writes no comments, so it doesn't need permission to write: it can only read, also when a pull request brings code of somebody else.

## The cache, measured

Each runner starts empty, so what Go compiles and Gradle downloads is lost every time. Those folders are cache mounts of the Dockerfile: Docker keeps them on the machine, outside the image, and nothing saves them between runs by itself. An action takes them out of Docker and GitHub keeps them.

| | Without cache | With cache |
|---|---|---|
| The whole CI | 100 to 110 s | 57 to 83 s |
| A service in Go, the slowest ones | 70 to 107 s | 36 to 52 s |
| `adservice` (Java) | 59 to 72 s | 52 to 72 s |
| Node, Python and .NET | 25 to 61 s | The same |

- **In Go it takes away half,** all of it compiling: the tests, the linter and the race detector compile the same libraries.
- **In Java it saves a failure, and next to no time.** Without it, `adservice` was red in two of the first three runs with nothing wrong: Maven Central refused the download, with too many requests (429).
- **In Node, Python and .NET it isn't there.** Taking the cache out and in costs the ~10 s that it saves.
- **Docker's layers aren't kept either.** They take little to make again: what Go downloads, under a second; what npm and pip install, 4 to 9 s.
- **They are small:** 0.5 GB for the five services, of the 10 GB that GitHub gives to a repository. The key is made of the files that fix the dependencies, so the same thing is never saved twice. What nobody uses for a week is deleted.
- **A pull request doesn't see the cache of another one,** only its own and that of `main`. With a CI that only ran on pull requests, each one would begin without it. The lab ones did.

## Where a CI is green without having checked anything

Each of these was provoked, with pull requests that were closed without merging.

| What happened | What it would have said | Who notices |
|---|---|---|
| A Go service that doesn't compile | The action that shows the tests: no failures, success | The exit code of the tests decides, in the stage `test`, and the action only shows |
| A JavaScript file that doesn't parse | Its tests don't load, and the report says 9 passed and 0 failed | The exit code |
| A service without tests, in Go, Java or .NET | Exit code 0: there was nothing to fail. Node and Python do complain | The coverage: without tests it is 0, or there is none |
| Nothing in the file of the coverage, or a word | Compared as text, a word is more than 70 | It has to be a number |
| A test that fails | No report, if it fails inside `docker build` | The exit code goes in a file |
| A linter that doesn't run | No findings | Nobody, by the author's decision: finding nothing gives no warning. Its log is in its step |
| A new directory in `src/` that nobody put in the matrix, or a service that went out of it | The others, all green | Nobody since 27 December 2026 ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)): the ten are there, and there won't be more |
| The last job without `if: always()`, with eight services in red | It is skipped, and [GitHub takes a skipped check as passed](https://docs.github.com/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions) | It always runs, and only accepts jobs that ended well |
| Tests that Go remembers from an earlier run, with its cache kept | `ok (cached)`, without running them | `-count=1` |
| More than ten findings in a service | GitHub shows ten for each step | The log has them all |

What turned out as expected: a pull request that only touches a document ends in green like any other, and one with new findings and a file without format, too, with each thing in its place. A run cancelled halfway leaves `ci` in red.

**A red one says which stage failed, and its log says why:** which line doesn't compile, which tests failed, what coverage there is and what there should be, on which line the race is. The first version said it in the page of the run, with 182 lines of shell in the workflow.

Four lessons come out of it:

1. **A check is worth what it does when something is wrong.** All of these were green with the code as it is. Only breaking it says which of them check anything.
2. **Who shows isn't who decides.** A report can have a format that it doesn't understand or a case that it doesn't know. An exit code is 0 or it isn't.
3. **Nothing found and nothing looked at look the same.** Something that has to be found every time tells them apart.
4. **A cache is measured.** Put in the ten by habit, it would have done nothing in five of them.

## What it doesn't see

- **The workflow that is still apart** (Helm, inherited from Google) only runs when its files change, so `ci` can't wait for it. It goes with what it checks, as that of Terraform did.
- **Whether the ten work together.** Each one is tried alone, with copies of the contracts of the others: that is the second half.
- **A minimum of coverage that is lowered** in the same pull request that needs it, or a test that is deleted. That is for whoever reviews it.

## The actions, by their SHA

An action is code of somebody else that runs in the CI. A tag like `v3` can be moved to another code at any moment, and the SHA of a commit can't. It isn't theory: in March 2025 the tag of `reviewdog/action-setup`, which this CI uses, was moved for some hours to [a version that printed the secrets](https://github.com/advisories/GHSA-qmg3-hpqr-gqvc) of whoever used it.

A fixed SHA gets old by itself, so somebody has to update it. Renovate, a bot that opens pull requests with the new versions, understands this form: run here only to read, it found the SHA and the version of each action. **But it isn't installed in this repository:** it has its configuration, inherited from Google, and it has never opened a pull request.

## Pending

- **Renovate.** Before installing it: the configuration that it inherits merges by itself the minor updates whose checks pass, and here what is in `main` is deployed. It can't read the header of the `requirements.txt` of the two Python services either (the option `-o`).
