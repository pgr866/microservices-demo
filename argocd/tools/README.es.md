# Las herramientas

*[English](README.md)*

Un chart de Helm que escribe una aplicación de Argo CD para cada herramienta. Es un chart solo para decir la revisión en un único sitio ([`../tools.yaml`](../tools.yaml)).

| Archivo | Qué es |
|---|---|
| [`Chart.yaml`](Chart.yaml) | El nombre del chart |
| [`values.yaml`](values.yaml) | La revisión que leen, y si es AKS: los valores para generarlo a mano |
| [`templates/`](templates/README.es.md) | Una aplicación para cada herramienta |
| [`.helmignore`](.helmignore) | Los README, que Helm leería como manifiestos |

```sh
helm template argocd/tools                  # lo que recibiría Argo CD en kind
helm template argocd/tools --set aks=true   # y en AKS
```
