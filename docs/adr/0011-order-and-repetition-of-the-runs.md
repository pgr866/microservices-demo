# 0011. The order of the runs, and when one is repeated

- Status: Accepted; when a run doesn't count, and going on at another commit, replaced by [0036](0036-the-campaign-in-two-scripts.md)
- Date: 2026-12-03

## Context

The campaign is the same 22 runs (E1 to E3, each on its scenarios) done several times over many hours. Two things can spoil it without any run going wrong:

- **The order.** Things change with the hours: a machine that gets hot, an API server that grows, another VM the next day. If A always goes first and D last, whatever grows with time is put down to D.
- **The choice of what is repeated.** Over dozens of runs some don't count: the fault didn't happen, k6 didn't send what it was asked to, something else was using the machine. They have to be done again. But a run is also easy to repeat because its number isn't the one expected, with a good reason found afterwards. The results are then those of whoever chose, not those of the shop.

Both are decided before measuring, and a script applies them (`campaign/campaign.py`), not a person who has seen the number.

## Decision

**The order.**

- **A round** is every experiment once on each of its scenarios. The rounds go one after another, and never all the repetitions of a scenario together: what changes in an hour falls on a round, not on a scenario.
- **Within a round, each experiment is a block:** its scenarios one right after another, since they are what is compared. Minutes apart, not hours.
- **The order of the blocks, and of the scenarios within each, is drawn** from a seed written in the plan: nobody chooses it, and the same seed gives it again.
- **Every second round goes through each block backwards.** Who went first in one goes last in the next, so over the two each scenario had, on average, the same place, and what grows steadily with time costs all of them the same. The campaign has three rounds in its first session and two in the second: the pairs are the first two of each one, and the third round of the first has no pair.
- **A reference run,** A with the load and no fault, opens each session and closes each round. It is in no hypothesis: it says whether the cluster at the end is the one it was at the beginning, and what each number gives when nothing happens.

**When a run doesn't count.** Only for one of these, which a script reads from its files, and none of which is its number:

1. k6/run.sh said so: the scenario wasn't what git says, before or after, or something was synced meanwhile; the fault wasn't the one asked for.
2. k6 didn't get to its end, or didn't send all that it was asked to.
3. It isn't the run that its directory says (name, scenario, rate, fault, commit), or another one was going on at the same time.
4. Prometheus is missing readings of more than a tenth of its time. Not of the intruder, which goes without a load, for half a minute, and whose answer isn't there.
5. In kind only, where the desktop and the nodes are one machine: what isn't the cluster used more than 1 CPU of the 8 on average, or the machine had less than 1.5 GiB left at some moment.
6. It was cut before its end.

**A number that can't be read is none of them.** If the script that reads the files fails with one, the run counts, the index says so, and it is the script that is put right: the files are what they are.

**Anything else counts.** A number that is ten times the others, a hypothesis that it contradicts, a user that was never served again: they are results. The analysis works with medians and ranks, so that a strange one doesn't decide by itself, and they are in the index for whoever reads it. A reason to repeat that isn't in this list, if one turns up, goes in a new ADR and is applied to every run, also to those already done.

**What is done with it.**

- **It is repeated at once,** in the same place of the order: at the end, it would be compared with runs of hours before.
- **Three attempts at most,** the first included. After them it stays missing, says so in the index, and the campaign goes on. Three failures aren't bad luck: someone has to look.
- **Four failed attempts in a row,** which are then of two runs at least, stop the campaign: what is wrong is the cluster.
- **A run that was cut is one of the three.** Otherwise, cutting a run that looks bad would be the way to have it again for free.
- **Every attempt is kept,** with its files and its row in the index, with why it doesn't count. The analysis only takes the one that does.
- **What didn't get to measure isn't an attempt:** a machine that isn't quiet yet, or a scenario that couldn't be deployed. It waits, or tries again, and after a while it stops.

**One commit.** A campaign is measured at the commit it began at. To go on at another one, the reason has to be given, and stays with the results.

## Consequences

- The index isn't a log of what was done, but what there is against what the plan says there has to be: a run that nobody made has a row, `missing`.
- The order is random with a constraint, not random alone: with two to five rounds, a plain draw can easily put the same scenario last every time.
- A steady drift is cancelled between scenarios, not removed: it still makes each number vary more from round to round. The session, or the round, goes in the analysis as a block. A drift that isn't steady isn't cancelled: that is what the reference runs are for.
- A scenario that breaks the cluster would be measured three times before it is left: up to half an hour lost.
