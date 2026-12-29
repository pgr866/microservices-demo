# 0043. The rate of the campaign, and the requests and limits of B and D

- Status: Accepted. Gives the numbers that [0006](0006-calibration-of-the-rate.md), [0012](0012-what-e1-compares.md) and [0013](0013-the-warm-up.md) left for AKS
- Date: 2026-12-29

## Context

Three things of the campaign could only be fixed on the machines where it will be measured: how many page loads a second, what each service of B and D reserves, and the limit of each one. The limits until now came from the first shop in kind, and at 50 page loads a second that of `frontend` stopped it in 92 % of its periods (fault 7): H1 would have measured the limit and not the security.

What there is to reserve changed too. Azure puts its own pods in each machine, and they reserve **300m of the 1,900m, 60m more than in the first session**: its agent `azure-cns` went from 40m to 100m. With the old requests, scenario D and the noisy neighbor asked for 1,920m, and a pod would have been left without a place.

## Decision

**The rate is 48 page loads a second,** 60 % of the 80 with which A saturated. At 90 the slowest pages (p95) took 84 ms, more than twice the 34 ms of the first step. The steps went from 10 to 10, and not from 20 to 20 as ADR 0006 says, which gives the same answer. What filled up was the machine of `frontend`, which spent a third of its time waiting for a CPU; k6 used 0.12 of its one, and lost nothing.

**The steps of E1 are 24, 48 and 72.** The plan is [`campaign.toml`](../../campaign/campaign.toml): five rounds, 17 h.

**What each service reserves is about what it used in A at 70 a second,** and never less than 50m. In all 1,110m for one pod of each of the ten services, 90m less than before.

**The limits leave room for the bursts:** at least three times what each one uses on average, and 500m for `currencyservice` (ADR 0013) and for `cartservice` and `adservice`, whose runtimes also clean their memory all at once. That of memory of `currencyservice` goes from 128 to 256 MiB, because in A it got to 179.

| | Used in A at 70/s | Reserves | Limit |
|---|---|---|---|
| `frontend` | 228m | 250m | 800m |
| `currencyservice` | 112m | 150m | 500m |
| `recommendationservice` | 99m | 130m | 400m |
| `productcatalogservice` | 96m | 130m | 400m |
| `cartservice` | 91m | 130m | 500m |
| `adservice` | 20m | 100m | 500m |
| `checkoutservice` | 9m | 70m | 300m |
| `shippingservice`, `emailservice`, `paymentservice`, `redis-cart` | 3-9m | 50m | 200m |

**The noisy neighbor stays as it was,** with 200m reserved, which is the limit that the `LimitRange` gives by default (ADR 0009).

## Consequences

- **The criterion holds.** In B, no container was stopped in more than 1 % of its periods, neither at 72 a second nor at 48 with the witness; the most allowed is 5 %. In D, with the load and the witness, neither.
- **It fits, with 70m to spare** in the fullest machine: 1,830m of 1,900m. `ci/check.sh` adds it up, with what Azure reserves now. Azure may change it again before the campaign: it is the first thing to look at in each session.
- **The quota grows only in limits,** from 45 to 52 CPUs and from 16 to 17 GiB. What may be reserved doesn't change.
- **Production reserves 2,690m of the 3,160m** that the two machines of the shop have free, and the staging, 330m.
- **What was measured in kind before isn't comparable with what is measured from now on,** in B and D: they have other limits.
