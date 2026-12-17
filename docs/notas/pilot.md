# The pilot: the whole campaign, small and in kind

The fourth block of Task 12. A pilot is the whole experiment done in small before doing it for real, and what is looked for in it isn't the results but the mistakes of the method: a script that stops halfway, a run that nobody misses, a warm-up that is too short, a number that varies more than what it has to tell apart. Here, every experiment of the campaign (E1, E2, E2b and the two parts of E3) on all of its scenarios, twice, one after another, on the kind cluster, in the night of 2026-12-03: 47 runs in 5 h 27 min, with one command. The faults provoked are in the [fault catalog](../fault-catalog.md) (53 to 58); the decisions, in [ADR 0011](../adr/0011-order-and-repetition-of-the-runs.md) (the order, and when a run is repeated), [ADR 0012](../adr/0012-what-e1-compares.md) (what E1 compares) and [ADR 0013](../adr/0013-the-warm-up.md) (the warm-up); the commands, in [`campaign/README.md`](../../campaign/README.md).

None of the numbers below is a result of the campaign. They were measured on a laptop whose five nodes share one processor, with limits that are still to be sized.

## What it is

**Why a run is repeated.** The same scenario, deployed twice and measured the same way, gives two numbers. The pods land on other nodes, the machine is a bit hotter, the API server is busier. What is left to know is whether two scenarios are further apart than the same one is from itself. That needs more than one run of each.

**Why the order matters.** Over hours, things change by themselves. If A always goes first and D last, whatever the hours do is put down to D. So what is compared goes together, in blocks of minutes, the order is drawn and not chosen, and every second round goes backwards: who went first goes last, and what grows steadily costs all of them the same ([ADR 0011](../adr/0011-order-and-repetition-of-the-runs.md)). And the same thing, A with no fault, is measured at the beginning, in the middle and at the end, to see what the hours did.

**When a run is repeated.** Only when it doesn't count, for a reason written before measuring that a script checks, and that never looks at the number: the fault wasn't the one asked for, the scenario wasn't what git says, k6 sent less than it was asked to, Prometheus has holes, the machine was busy. A run that gives a strange number is a result. To repeat it until it looks right is to choose the results, also when it is done with the best of intentions and with a good reason found afterwards.

**An index that says what is missing.** What there is can't say what there isn't. The plan says which runs there have to be, and the index has a row for each one, made or not.

## How it is done

One file says what is run ([`campaign/pilot.toml`](../../campaign/pilot.toml)), and a script goes through it: it deploys the scenario from scratch, runs the experiment, takes it down, exports what Prometheus has of it, and judges whether it counts. Stopped at any moment, the same command goes on with what is missing. Nothing is written down apart from the results: what is done is what is in their directory.

**Before the first run** it checks that every image is on every node that may need it, with a pod that mounts each image as a volume and runs none. **Before each run,** that nothing is left of another one, that the machine is quiet, and that what is deployed is the commit of the campaign.

**Tried first with a plan of four short runs,** cut, killed and spoiled on purpose: the load went on without its batch (fault 53), a deleted run and one with the files of another (54), an image taken from a node (56), a Deployment scaled by hand in the middle of a run, which didn't count and was repeated. It also repeated good runs by itself, twice, because the script that reads them was wrong (55).

## E1, and which part is which

E1 is the load in steps, with no fault. In the lab, up to 60 page loads a second, one run each; the slowest pages (p95), in ms:

| | 10/s | 20/s | 30/s | 40/s | 50/s | 60/s |
|---|---|---|---|---|---|---|
| A0, without the mesh | 14.4 | 14.6 | 14.0 | 13.5 | 13.6 | 13.7 |
| A | 38.7 | 38.0 | 40.2 | 40.4 | 43.3 | 45.2 |
| B | 40.6 | 39.9 | 42.1 | 68.2 | 153.7 | 232.8 |
| B, the limit of `frontend` at 1 CPU | 39.3 | 41.5 | 43.2 | 45.9 | 49.1 | 57.1 |

- **The mesh costs the most,** and the four scenarios pay it: from 10 to 29 ms half of the pages, from 15 to 38 the slowest ones, and twice the CPU.
- **The security costs little or nothing** while no limit is reached: in the pilot, at 20 a second, B takes 3 % more than A, and D 6 % more than C.
- **A limit that is too low costs everything,** and looks the same (fault 58). That is why what is compared is the step at the rate of the campaign, and the share of time that the limit stops someone goes next to it ([ADR 0012](../adr/0012-what-e1-compares.md)).

## What the pilot gave

All 47 runs counted and none was repeated. Every table comes from `campaign/tables.py`, from the files of the runs. The two values are the two rounds.

**H1, the security doesn't cost:** the slowest pages at 20 a second, and the CPU for each page.

| | A0 | A | B | C | D | B / A | D / C |
|---|---|---|---|---|---|---|---|
| Slowest pages, ms | 15.2, 15.0 | 36.2, 38.4 | 36.8, 39.7 | 36.1, 37.5 | 38.6, 39.0 | 1.02, 1.04 | 1.07, 1.04 |
| CPU for each page, ms | 20.5, 21.7 | 36.3, 36.6 | 35.5, 36.0 | 41.6, 41.8 | 40.2, 40.3 | 0.98, 0.98 | 0.97, 0.96 |

**H2, the security stops the intruder:** it read the carts in 20 of 20 attempts in A and in C, and in 0 of 20 in B and in D, stopped each time by a NetworkPolicy.

**H3, the limits protect from the neighbor:** how many times slower the slowest pages were while it was on.

| A | B | C | D | A with no neighbor |
|---|---|---|---|---|
| 8.0, 7.8 | 0.85, 0.85 | 5.6, 4.9 | 1.02, 1.04 | 0.98, 1.02, 1.02 |

**H4a and H4b, a pod-kill of the catalog:**

| | A | B | C | D |
|---|---|---|---|---|
| Until the user is served again, s | 4.0, 3.3 | 3.8, 4.1 | 0, 0 | 0, 0 |
| Purchases that failed | 8, 6 | 7, 8 | 0, 0 | 0, 0 |
| Until the new pod is ready, s | 3, 3 | 3, 3 | 4, 5 | 4, 5 |
| To create the pod, admission included, ms | 71, 74 | 104, 148 | 80, 68 | 96, 107 |

**H4c, the gray failure:** the share of the purchases that failed while it was on.

| A | B | C′ | C | D |
|---|---|---|---|---|
| 100, 100 % | 100, 99 % | 81, 88 % | 12, 10 % | 14, 16 % |

- **The two recovery times say different things.** With the resilience, the user doesn't notice, and the new pod takes 1 to 2 s longer to be ready. Whoever only looked at the pod would say that the resilience makes the recovery worse.
- **What the security adds to the recovery is 16 to 75 ms** to create the pod, of 3 to 4 s. It can be measured in the API server. The user can't notice it.

**Against the earlier blocks,** done on other days with one or two runs each, everything is where it was: the pod-kill cost A and B 4 to 5 s and ~9 purchases, the gray failure 81 to 83 % in C′ and 8 to 13 % in C and D, the neighbor 5.6 to 8.5 times in A and ~4 in C. All but one: B with the neighbor was 1.00 to 1.05, and here 0.85. That one isn't a result, but a fault of the method.

**The same numbers, three times.** Each one worked out from the files of the run, from the CSV and from the raw counters of Prometheus. The requests that failed, those that were sent and the seconds until a pod is ready are the same to the last one, in all the runs. The slowest pages of a step differ 2 % at most from the histogram of k6 in Prometheus, and the CPU, 7 %, since the kubelet only reads it every 15 to 20 s.

## What the pilot found wrong

**The warm-up was too short** (fault 57). In every run of B, 26 to 30 s into the measurement, the shop went slow for 2 to 4 s, and in every run of D at 110 to 114 s. Never in A or C. After about ten thousand calls the engine of `currencyservice` compiles again all that it runs for each of them, and the CPU limit of the container has to pay for that and for the service at once. It happens once for each pod. With 1 min of warm-up it fell in what is measured: in the step of E1 that is compared, in B, and in the 2 min before the neighbor, which is why it seemed to make B faster.

Now the warm-up is 3 min, and that of E1 goes at the rate of its last step ([ADR 0013](../adr/0013-the-warm-up.md)). Checked with six runs more:

- **In E1** the stop came before the 95th second of the load in B and before the 175th in D, in the warm-up. At 20 a second, A and B took the same, 36.8 ms, and so did C and D, 36.2. It is one run of each: what it says is that the comparison isn't moved by that moment any more, not that the security is free.
- **With the neighbor,** it came at 86 s in B and at 168 s in D, also before the measurement. B, which had seemed to go faster with the neighbor, 0.85 times in both rounds, gave 0.97; D, 1.04, as before.
- **There isn't much to spare:** in D, with two replicas that share the calls, it ended 6 to 10 s before the measurement began. At a higher rate it comes sooner, and the ADR says what to do at a lower one.

**The rate of the other experiments isn't that of E1.** The witness adds 8 page loads a second to the 20 of the load, and dearer ones. With today's limits that is enough for `frontend` to be stopped in 18 to 26 % of its periods in B, and its witness sees 64 ms where that of A sees 45, before anything happens. E1 doesn't show it, without a witness. So the limits (Task 8) have to hold both.

**The ejections were nothing, and not 0,** in the scenarios without a circuit breaker. The proxies only have that counter for a service that has one, and it had looked otherwise because C was up at the same time as A. Now the rule gives 0 to every service that is called.

**Where a pod lands wasn't written down,** but in the runs of the neighbor. The scheduler decides it anew with each deployment, so it is the first thing to look at when the same scenario gives two numbers. Now each run keeps it.

**The batch began before Argo CD had read the last push.** In the six runs of the check, started right after it, the first one didn't count: Argo CD had synced the rules of Prometheus in the middle. It was repeated by itself, as it is written. Now the batch waits until everything that comes from git is at its commit, and not only the scenarios.

## What the hours did

Scenario A with no fault, at 22:26, 1:05 and 3:45:

| | Beginning | Middle | End |
|---|---|---|---|
| Half of the pages, ms | 27.6 | 28.6 | 26.0 |
| Slowest pages, ms | 37.3 | 38.9 | 36.6 |
| API server, MiB | 1398 | 1539 | 1527 |
| Prometheus, MiB | 535 | 574 | 476 |
| Argo CD, MiB | 852 | 859 | 818 |

**Nothing got worse.** The machine had between 1.9 and 3.8 GiB left at the worst moment of each run. The API server, which had gone from 1.0 to 2.0 GiB in the lab, settled between 1.4 and 1.6 over 47 deployments, and the batch didn't have to start it again: what makes it grow is opening and closing sessions, with their 37 CRDs, more than deploying scenarios. Prometheus kept up to 51,600 series, with the pods of the last hours, and let go of them every two.

**From the afternoon to the night, it wasn't the same.** In the afternoon, the same A at the same rate had used a quarter less CPU for each page, and its witness had seen 39 ms instead of 45; in B, the limit of `frontend`, the same one, stopped it in 1 to 9 % of its periods instead of 18 to 26. Within the night, the latencies of A and its CPU for each page stayed within 7 % of their middle value. That is why a session measures the four scenarios, and why two sessions are never added up as if they were one.

## How much a number varies, and how many rounds that asks for

| | The same thing, from one round to the other | What is compared |
|---|---|---|
| Slowest pages of E1 | 3.3 % | The security: 3 % (B / A), 6 % (D / C) |
| Times slower with the neighbor | 5 % | 9 times less in B than in A, 5 times less in D than in C |
| Until the user is served again | 0.27 s | The resilience: 3.7 s. The security: 0.3 s |
| Purchases that fail in the gray failure | 2 points of 100 | The circuit breaker: 73 points |

- **H2, H3, H4a and H4c are so far apart that five rounds are enough.** Every value of a scenario was over every one of the other already with two. With five of each, the test that the campaign uses (Mann-Whitney, which only looks at who is over whom) gives a probability of 0.008 that it was by chance, and it holds after correcting for the two or three comparisons of each hypothesis.
- **With three it would never be enough.** Three against three give 0.1 at best, however far apart they are. To go down from 5 to 3 to save time would be to do without the tests.
- **H4b can't be told from 0 at the user's end,** and doesn't have to: what the campaign will say is that it is under half a second or so, and how much it is in the API server.
- **H1 is the one that depends on the rounds,** because it has to show that two things are the same. Simulated with the spread of the pilot, five rounds show the equivalence within 10 % almost always if the security costs 3 %, as in B / A (86 to 100 % of the campaigns), and in 50 to 100 % of them if it costs 6 %, as in D / C. The range is whether a round moves both scenarios alike, which the two of the pilot suggest (the quotients vary 1.7 %, and the scenarios alone, 3.3 %) and two rounds can't prove. The CPU for each page varied so little in the pilot that it would come out in 99 to 100 % of them; but the check gave 0.90 for D / C, with one run of each, so two rounds may have known little of its spread. So five are enough for B / A, and D / C may be left open, which would be said as it is. Both together, ten quotients, are the main effect of the security, and have more to spare.

**To find out by measuring what the spread is takes rounds too.** Two rounds of five scenarios are little to know it by, and that of AKS will be another, with machines of its own. What the first session gives will say it; the number of rounds isn't changed for what the comparison gives.

## What the campaign needs

**The analysis** of the plan, written and tried with these data in its own block ([note](analysis.md), [ADR 0032](../adr/0032-the-analysis-of-the-campaign.md)), finds what it needs in `measures.csv`: a row for each number, with its experiment, scenario, factors, round, session and place in the order. What it fixed:

- **The ANOVA of aligned ranks is for latencies and CPU.** In E2 and H2 whole scenarios are 0 in every run, or 1: the count is the result, and Mann-Whitney compares it.
- **A0 and C′ stay out of it,** since they aren't one of the two factors. They are compared only with A and with C.
- **The block is the round,** which holds the four scenarios a few minutes apart, and not the session, which is made of rounds. Here there was only one session.
- **The comparisons are within a round** (B / A, D / C), written down before measuring, two to four for each hypothesis, with Holm within each one. H1, paired by round; the others, not paired: with five pairs, a paired rank test can't ever show anything.
- **Two rounds can't show a difference,** however far apart: Mann-Whitney of two against two gives 1 in 3 at best. What the pilot says is in the [note](analysis.md#what-the-pilot-says).

**How long it takes.** A round was 2 h 40 min, and with the new warm-up it is 3 h 20. The campaign is five rounds in two sessions, three and two: 10 h the first one and 7 the second, 17 in all, plus half an hour to bring up and take down each cluster. With ~4 machines at ~0.4 $ an hour it is under 8 €, half of what was planned for it. So the money isn't what decides the rounds. The 10 hours of a session in a row are: the batch can be stopped between two runs, but the machines that it goes on with the next day are others.

## How it fails

| Event | What happened | Why |
|---|---|---|
| The batch killed in the middle of a run (fault 53) | The load went on, and the checks of the scenario were all right | A Job belongs to the cluster, not to who created it |
| A run deleted, the files of A in the place of C (fault 54) | Nothing, for whoever reads what there is | Only the plan knows what is missing |
| A mistake in the script that reads a number (fault 55) | A good run, measured again | Whether it counts and what it gives were one question |
| An image missing from a node (fault 56) | Nothing, until a pod lands there | |
| A service after its ten thousandth call (fault 57) | Stopped for up to a second, only with a CPU limit | The compiler of its engine shares the limit |
| E1 over 30 a second in B (fault 58) | Five times slower than A | The limit of `frontend`, not the security |

Four lessons come out of it:

1. **A pilot is worth what it finds wrong.** 47 good runs, and the most useful one to look at was the one that said that a noisy neighbor makes the shop faster. It was the same in both rounds: a number that repeats isn't a right number.
2. **What is decided before measuring can't be decided for the number.** The order, what doesn't count, how many times, what is compared and how close is "the same".
3. **What there is says nothing of what is missing.** Neither in Kubernetes nor in a directory of results.
4. **To measure is to know how much the same thing varies.** The difference between two runs is only worth something next to that.

## What kind says, and what it doesn't

- **It says** that the whole campaign runs by itself, for hours, and says what doesn't count; what the mechanisms do (the intruder stopped by the network, the neighbor by its limit, the replica taken out by the circuit breaker); and which comparisons are far apart.
- **It doesn't say how much.** Not the milliseconds, nor the times slower with the neighbor, nor the cost of the mesh. Five nodes that share eight threads aren't five machines.
- **Nor how much it will vary in AKS,** where each deployment may put the pods on nodes with two CPUs each, and each session gets other machines.

## Pending

- **The pipeline** that launches it from GitHub Actions: each run is a command of its own (`--run`), and so is each session.
- **AKS:** the rate and the steps of E1, the limits and the quota sized for them (Task 8), and what changes from one session to another.
