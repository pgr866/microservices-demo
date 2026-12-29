# What the scripts of the load share

*[Español](README.es.md)*

Two pieces that the load, the witness and the calibration ([`k6/`](../README.md)) import.

| File | What it is |
|---|---|
| [`run.js`](run.js) | How long a run lasts, the warm-up apart; the labels of its metrics; how many virtual users it needs; and the summary that it leaves |
| [`mix.js`](mix.js) | The pages of the load, and how often each one is asked for. Between them they reach the ten services |
