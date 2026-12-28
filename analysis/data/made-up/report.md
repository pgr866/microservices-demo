# The analysis of made-up: 5 rounds

## H1. The security doesn't make the shop slower nor dearer

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| slowest pages, ms: B against A | 5 and 5 | × 1.030 (1.025 to 1.036); 5 of 5 rounds inside the margin | under 0.0001 | under 0.0001 | **equivalent** |
| slowest pages, ms: D against C | 5 and 5 | × 1.203 (1.193 to 1.213); 0 of 5 rounds inside the margin | 1.0000 | 1.0000 | **not equivalent** |
| CPU for each page, ms: B against A | 5 and 5 | × 1.070 (1.016 to 1.127); 3 of 5 rounds inside the margin | 0.1580 | 0.3161 | **inconclusive** |
| CPU for each page, ms: D against C | 5 and 5 | × 1.009 (1.005 to 1.013); 5 of 5 rounds inside the margin | under 0.0001 | under 0.0001 | **equivalent** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| slowest pages, ms: A | 38.6 | 37.2 | 40.1 | 5 |
| slowest pages, ms: A0 | 15.2 | 14.9 | 15.6 | 5 |
| slowest pages, ms: B | 39.9 | 38.5 | 41.1 | 5 |
| slowest pages, ms: C | 38.1 | 36.9 | 39.4 | 5 |
| slowest pages, ms: D | 45.9 | 44.8 | 47 | 5 |
| CPU for each page, ms: A | 36.8 | 35.9 | 37.6 | 5 |
| CPU for each page, ms: A0 | 21.3 | 20.8 | 21.9 | 5 |
| CPU for each page, ms: B | 39.5 | 36.2 | 42.4 | 5 |
| CPU for each page, ms: C | 42 | 41.1 | 42.8 | 5 |
| CPU for each page, ms: D | 42.3 | 41.3 | 43.4 | 5 |

| described, with no verdict | how many times (90 % interval) |
| --- | --- |
| slowest pages, ms; the security: B / A and D / C together | × 1.113 (1.105 to 1.121) |
| slowest pages, ms; the resilience: C / A and D / B together | × 1.065 (1.060 to 1.071) |
| slowest pages, ms; whether they mix: D / C over B / A, and 1 is that they don't | × 1.167 (1.163 to 1.171) |
| slowest pages, ms; the mesh: A / A0 | × 2.537 (2.508 to 2.568) |
| CPU for each page, ms; the security: B / A and D / C together | × 1.039 (1.011 to 1.068) |
| CPU for each page, ms; the resilience: C / A and D / B together | × 1.109 (1.080 to 1.138) |
| CPU for each page, ms; whether they mix: D / C over B / A, and 1 is that they don't | × 0.943 (0.898 to 0.990) |
| CPU for each page, ms; the mesh: A / A0 | × 1.724 (1.718 to 1.731) |

## H2. The security stops the intruder

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| share of the attempts that read the carts: B against A | 5 and 5 | 0 against 1 | 0.0079 | 0.0159 | **differ** |
| share of the attempts that read the carts: D against C | 5 and 5 | 0 against 1 | 0.0079 | 0.0159 | **differ** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| share of the attempts that read the carts: A | 1 | 1 | 1 | 5 |
| share of the attempts that read the carts: B | 0 | 0 | 0 | 5 |
| share of the attempts that read the carts: C | 1 | 1 | 1 | 5 |
| share of the attempts that read the carts: D | 0 | 0 | 0 | 5 |

## H3. The limits protect from a noisy neighbor

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| times slower the slowest pages with the neighbor: B against A | 5 and 5 | 1.01 against 7.2 | 0.0079 | 0.0159 | **differ** |
| times slower the slowest pages with the neighbor: D against C | 5 and 5 | 1.02 against 1.02 | 0.9841 | 0.9841 | **not shown** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| times slower the slowest pages with the neighbor: A | 7.2 | 5.8 | 8.4 | 5 |
| times slower the slowest pages with the neighbor: B | 1.01 | 0.98 | 1.05 | 5 |
| times slower the slowest pages with the neighbor: C | 1.02 | 0.99 | 1.04 | 5 |
| times slower the slowest pages with the neighbor: D | 1.02 | 0.98 | 1.05 | 5 |

| described, with no verdict | how many times (90 % interval) |
| --- | --- |
| times slower the slowest pages with the neighbor; the security: B / A and D / C together | × 0.377 (0.355 to 0.400) |
| times slower the slowest pages with the neighbor; the resilience: C / A and D / B together | × 0.379 (0.356 to 0.405) |
| times slower the slowest pages with the neighbor; whether they mix: D / C over B / A, and 1 is that they don't | × 7.001 (6.141 to 7.980) |

## H4a. The resilience shortens the recovery

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| seconds until the user is served again: C against A | 5 and 5 | 0 against 3.9 | 0.0079 | 0.0317 | **differ** |
| seconds until the user is served again: D against B | 5 and 4 | 0 against 4.25 | 0.0159 | 0.0476 | **differ** |
| seconds until the new pod is ready: C against A | 5 and 5 | 5 against 3 | 0.0238 | 0.0476 | **differ** |
| seconds until the new pod is ready: D against B | 5 and 4 | 4 against 3.5 | 0.4048 | 0.4048 | **not shown** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| seconds until the user is served again: A | 3.9 | 3.3 | ∞ | 5 |
| seconds until the user is served again: B | 4.25 | 3.8 | 4.6 | 4 |
| seconds until the user is served again: C | 0 | 0 | 0 | 5 |
| seconds until the user is served again: D | 0 | 0 | 0.6 | 5 |
| seconds until the new pod is ready: A | 3 | 3 | 4 | 5 |
| seconds until the new pod is ready: B | 3.5 | 3 | 4 | 4 |
| seconds until the new pod is ready: C | 5 | 4 | 5 | 5 |
| seconds until the new pod is ready: D | 4 | 3 | 5 | 5 |

## H4b. What the security adds to the recovery

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| milliseconds of Kyverno with the new pod: A | 0 | 0 | 0 | 5 |
| milliseconds of Kyverno with the new pod: B | 6.05 | 5.3 | 4180 | 4 |
| milliseconds of Kyverno with the new pod: C | 0 | 0 | 0 | 5 |
| milliseconds of Kyverno with the new pod: D | 6.4 | 5.2 | 22.7 | 5 |
| seconds until the user is served again: A | 3.9 | 3.3 | ∞ | 5 |
| seconds until the user is served again: B | 4.25 | 3.8 | 4.6 | 4 |
| seconds until the user is served again: C | 0 | 0 | 0 | 5 |
| seconds until the user is served again: D | 0 | 0 | 0.6 | 5 |

## H4c. The circuit breaker saves purchases in a gray failure

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| share of the purchases that failed: C against C′ | 5 and 5 | 0.1 against 0.84 | 0.0079 | 0.0079 | **differ** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| share of the purchases that failed: A | 1 | 1 | 1 | 5 |
| share of the purchases that failed: B | 1 | 0.99 | 1 | 5 |
| share of the purchases that failed: C | 0.1 | 0.08 | 0.12 | 5 |
| share of the purchases that failed: C′ | 0.84 | 0.81 | 0.88 | 5 |
| share of the purchases that failed: D | 0.15 | 0.13 | 0.16 | 5 |
