# 0013. The warm-up is 3 min, and what a CPU limit has to leave room for

- Status: Accepted
- Date: 2026-12-04

## Context

Every run begins with a time that isn't measured, since a shop just deployed is slower. It was 1 min: the slowest pages of the witness had settled in that time when the load was built. The pilot ran every experiment with it ([note](../notas/pilot.md)), and in all the runs of B and D there was a moment, later than that, when the shop went slow for 2 to 4 s (fault 57 of the [catalog](../fault-catalog.md)).

It is `currencyservice`. After ~10,400 calls, the engine of Node.js compiles again, all at once, what it runs for each of them. That work counts against the CPU limit of the container, 200m, and the service stops for up to 1 s. It happens once for each pod, and only where there is a limit: in B and D. With its one replica, B gets there after 88 s of load; D, with two that get half of the calls each, after 172 s.

With 1 min of warm-up it fell within what is measured, and in a different place of each scenario: in B, in the step of E1 that is compared, and in the 2 min before the noisy neighbor, which then seemed to make the shop 15 % faster. It isn't noise that more rounds would cancel. It is in the same place in all of them.

Alone, with the calls of the load, the stop depends on the CPU that the container may use: 1 s with 200m, up to 203 ms for a call with 300m, 90 ms with 500m, and nothing with 1 CPU or without a limit.

## Decision

**The warm-up is 3 min in every run,** of every experiment and in every scenario, also in A and C, where nothing happens: the same time for all of them. If the rate of the load and the witness together is under 28 page loads a second, it is as long as 5,000 page loads take, which is what the two replicas of D need to get past that moment.

**That of E1 goes at the rate of its last step,** and not at that of the first one (this replaces that part of [ADR 0012](0012-what-e1-compares.md)). At half the rate of the campaign it would need more than 5 min to make the same calls. The calibration, which is only for A, keeps the rate of its first step: it has no limits, and it is looking for the one that saturates it.

**A CPU limit has to leave room for what the average doesn't show.** To the criterion of ADR 0012 (no container of B and D stopped in more than 5 % of its periods at the last step of E1), two things are added for Task 8:

- **The same 5 %, in a run with the load and the witness.** The witness adds 8 page loads a second, dearer than the average one. Today's limit of `frontend` is enough at 20 a second in E1, and stops it in 18 to 26 % of its periods with the witness.
- **`currencyservice` needs 500m or more,** although it uses much less on average. The warm-up takes that moment out of what is measured, but a pod that is replaced in the middle of a run has it again.

## Consequences

- Checked with six runs more ([`campaign/lab/warmup.toml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/campaign/lab/warmup.toml)): the stop was over before the measurement in all of them, and the times slower with the neighbor were 0.97 in B and 1.04 in D, where B had given 0.85 twice.
- There isn't much to spare: with the load and the witness, in D it ended 6 to 10 s before the measurement began. At a higher rate, which is what AKS will probably have, it comes sooner.
- A run is 2 min longer. The campaign is 117 runs: 4 h more, 17 in all, under 8 €.
- The numbers of the pilot in B and D have that moment in them, and those of the earlier blocks too. Their E1 and their neighbor aren't comparable with those of the campaign. The recovery times and what fails are counted from failures, not from slow pages, so they don't change.
- What a service does after a number of calls is a matter of its engine and of its version. With other images, it has to be looked at again: slow pages all together, at the same moment of every run of a scenario.
