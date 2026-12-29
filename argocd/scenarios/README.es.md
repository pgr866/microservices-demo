# La lista de escenarios

*[English](README.md)*

Un chart de Helm que escribe la lista de escenarios de Argo CD y, cuando se pide, producción. Es un chart solo para decir la revisión en un único sitio ([`../scenarios.yaml`](../scenarios.yaml)).

| Archivo | Qué es |
|---|---|
| [`Chart.yaml`](Chart.yaml) | El nombre del chart |
| [`values.yaml`](values.yaml) | La revisión que leen, si es AKS, y si hay producción: `false` mientras nadie la pida |
| [`templates/`](templates/README.es.md) | Los escenarios y producción |
| [`.helmignore`](.helmignore) | Los README, que Helm leería como manifiestos |
