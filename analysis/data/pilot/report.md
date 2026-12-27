# The analysis of pilot: 2 rounds

## H1. The security doesn't make the shop slower nor dearer

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| slowest pages, ms: B against A | 2 and 2 | × 1.026 (0.965 to 1.091); 2 of 2 rounds inside the margin | 0.0442 | 0.0883 | **inconclusive** |
| slowest pages, ms: D against C | 2 and 2 | × 1.056 (0.968 to 1.151); 2 of 2 rounds inside the margin | 0.1025 | 0.1025 | **inconclusive** |
| CPU for each page, ms: B against A | 2 and 2 | × 0.980 (0.964 to 0.997); 2 of 2 rounds inside the margin | 0.0098 | 0.0295 | **equivalent** |
| CPU for each page, ms: D against C | 2 and 2 | × 0.965 (0.955 to 0.975); 2 of 2 rounds inside the margin | 0.0074 | 0.0295 | **equivalent** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| slowest pages, ms: A | 37.3 | 36.2 | 38.4 | 2 |
| slowest pages, ms: A0 | 15.1 | 15 | 15.2 | 2 |
| slowest pages, ms: B | 38.3 | 36.8 | 39.7 | 2 |
| slowest pages, ms: C | 36.8 | 36.1 | 37.5 | 2 |
| slowest pages, ms: D | 38.8 | 38.6 | 39 | 2 |
| CPU for each page, ms: A | 36.5 | 36.3 | 36.6 | 2 |
| CPU for each page, ms: A0 | 21.1 | 20.5 | 21.7 | 2 |
| CPU for each page, ms: B | 35.7 | 35.5 | 36 | 2 |
| CPU for each page, ms: C | 41.7 | 41.6 | 41.8 | 2 |
| CPU for each page, ms: D | 40.3 | 40.2 | 40.3 | 2 |

| described, with no verdict | how many times (90 % interval) |
| --- | --- |
| slowest pages, ms; the security: B / A and D / C together | × 1.041 (1.027 to 1.054) |
| slowest pages, ms; the resilience: C / A and D / B together | × 1.000 (0.878 to 1.139) |
| slowest pages, ms; whether they mix: D / C over B / A, and 1 is that they don't | × 1.029 (0.887 to 1.193) |
| slowest pages, ms; the mesh: A / A0 | × 2.466 (1.957 to 3.106) |
| CPU for each page, ms; the security: B / A and D / C together | × 0.973 (0.970 to 0.976) |
| CPU for each page, ms; the resilience: C / A and D / B together | × 1.135 (1.109 to 1.162) |
| CPU for each page, ms; whether they mix: D / C over B / A, and 1 is that they don't | × 0.985 (0.959 to 1.012) |
| CPU for each page, ms; the mesh: A / A0 | × 1.728 (1.495 to 1.998) |

## H2. The security stops the intruder

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| share of the attempts that read the carts: B against A | 2 and 2 | 0 against 1 | 0.3333 | 0.6667 | **can't be shown with so few** |
| share of the attempts that read the carts: D against C | 2 and 2 | 0 against 1 | 0.3333 | 0.6667 | **can't be shown with so few** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| share of the attempts that read the carts: A | 1 | 1 | 1 | 2 |
| share of the attempts that read the carts: B | 0 | 0 | 0 | 2 |
| share of the attempts that read the carts: C | 1 | 1 | 1 | 2 |
| share of the attempts that read the carts: D | 0 | 0 | 0 | 2 |

## H3. The limits protect from a noisy neighbor

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| times slower the slowest pages with the neighbor: B against A | 2 and 2 | 0.85 against 7.92 | 0.3333 | 0.6667 | **can't be shown with so few** |
| times slower the slowest pages with the neighbor: D against C | 2 and 2 | 1.03 against 5.26 | 0.3333 | 0.6667 | **can't be shown with so few** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| times slower the slowest pages with the neighbor: A | 7.92 | 7.83 | 8.02 | 2 |
| times slower the slowest pages with the neighbor: B | 0.85 | 0.85 | 0.85 | 2 |
| times slower the slowest pages with the neighbor: C | 5.26 | 4.88 | 5.64 | 2 |
| times slower the slowest pages with the neighbor: D | 1.03 | 1.02 | 1.04 | 2 |

| described, with no verdict | how many times (90 % interval) |
| --- | --- |
| times slower the slowest pages with the neighbor; the security: B / A and D / C together | × 0.145 (0.108 to 0.195) |
| times slower the slowest pages with the neighbor; the resilience: C / A and D / B together | × 0.896 (0.763 to 1.051) |
| times slower the slowest pages with the neighbor; whether they mix: D / C over B / A, and 1 is that they don't | × 1.830 (1.176 to 2.849) |

## H4a. The resilience shortens the recovery

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| seconds until the user is served again: C against A | 2 and 2 | 0 against 3.65 | 0.3333 | 1.0000 | **can't be shown with so few** |
| seconds until the user is served again: D against B | 2 and 2 | 0 against 3.95 | 0.3333 | 1.0000 | **can't be shown with so few** |
| seconds until the new pod is ready: C against A | 2 and 2 | 4.5 against 3 | 0.3333 | 1.0000 | **can't be shown with so few** |
| seconds until the new pod is ready: D against B | 2 and 2 | 4.5 against 3 | 0.3333 | 1.0000 | **can't be shown with so few** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| seconds until the user is served again: A | 3.65 | 3.3 | 4 | 2 |
| seconds until the user is served again: B | 3.95 | 3.8 | 4.1 | 2 |
| seconds until the user is served again: C | 0 | 0 | 0 | 2 |
| seconds until the user is served again: D | 0 | 0 | 0 | 2 |
| seconds until the new pod is ready: A | 3 | 3 | 3 | 2 |
| seconds until the new pod is ready: B | 3 | 3 | 3 | 2 |
| seconds until the new pod is ready: C | 4.5 | 4 | 5 | 2 |
| seconds until the new pod is ready: D | 4.5 | 4 | 5 | 2 |

## H4b. What the security adds to the recovery

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| seconds until the user is served again: A | 3.65 | 3.3 | 4 | 2 |
| seconds until the user is served again: B | 3.95 | 3.8 | 4.1 | 2 |
| seconds until the user is served again: C | 0 | 0 | 0 | 2 |
| seconds until the user is served again: D | 0 | 0 | 0 | 2 |

## H4c. The circuit breaker saves purchases in a gray failure

|  | runs | how much | p | after Holm | verdict |
| --- | --- | --- | --- | --- | --- |
| share of the purchases that failed: C against C′ | 2 and 2 | 0.108 against 0.842 | 0.3333 | 0.3333 | **can't be shown with so few** |

| each scenario | median | from | to | runs |
| --- | --- | --- | --- | --- |
| share of the purchases that failed: A | 1 | 1 | 1 | 2 |
| share of the purchases that failed: B | 0.997 | 0.994 | 1 | 2 |
| share of the purchases that failed: C | 0.108 | 0.099 | 0.116 | 2 |
| share of the purchases that failed: C′ | 0.842 | 0.807 | 0.878 | 2 |
| share of the purchases that failed: D | 0.15 | 0.144 | 0.156 | 2 |
