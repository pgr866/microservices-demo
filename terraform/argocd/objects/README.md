# A chart for some objects

*[Español](README.es.md)*

Terraform installs charts of Helm, not loose files. This one puts in the cluster the objects that [`main.tf`](../main.tf) gives it, as they are.

| File | What it is |
|---|---|
| [`Chart.yaml`](Chart.yaml) | The name of the chart |
| [`templates/`](templates/README.md) | Its only template |
| [`.helmignore`](.helmignore) | The READMEs, which Helm would read as manifests |
