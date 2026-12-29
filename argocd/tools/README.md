# The tools

*[Español](README.es.md)*

A chart of Helm that writes an application of Argo CD for each tool. It is a chart only to say the revision in one place ([`../tools.yaml`](../tools.yaml)).

| File | What it is |
|---|---|
| [`Chart.yaml`](Chart.yaml) | The name of the chart |
| [`values.yaml`](values.yaml) | The revision that they read, and whether it is AKS: the values to render it by hand |
| [`templates/`](templates/README.md) | An application for each tool |
| [`.helmignore`](.helmignore) | The READMEs, which Helm would read as manifests |

```sh
helm template argocd/tools                  # what Argo CD would get in kind
helm template argocd/tools --set aks=true   # and in AKS
```
