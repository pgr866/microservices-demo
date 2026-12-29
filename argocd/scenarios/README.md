# The list of scenarios

*[Español](README.es.md)*

A chart of Helm that writes the list of scenarios of Argo CD and, when it is asked for, production. It is a chart only to say the revision in one place ([`../scenarios.yaml`](../scenarios.yaml)).

| File | What it is |
|---|---|
| [`Chart.yaml`](Chart.yaml) | The name of the chart |
| [`values.yaml`](values.yaml) | The revision that they read, whether it is AKS, and whether there is a production: `false` unless somebody asks for it |
| [`templates/`](templates/README.md) | The scenarios and production |
| [`.helmignore`](.helmignore) | The READMEs, which Helm would read as manifests |
