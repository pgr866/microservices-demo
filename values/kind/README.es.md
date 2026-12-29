# Lo que solo tiene kind

*[English](README.md)*

Dos piezas que AKS trae de serie.

| Archivo | Qué es |
|---|---|
| [`cilium-values.yaml`](cilium-values.yaml) | Cilium, la red, montada como la de AKS. La instala [`kind/up.sh`](../../kind/up.sh) |
| [`metrics-server-values.yaml`](metrics-server-values.yaml) | metrics-server, que le dice al autoescalador cuánta CPU usa cada pod |
