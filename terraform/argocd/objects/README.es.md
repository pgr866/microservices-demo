# Un chart para unos objetos

*[English](README.md)*

Terraform instala charts de Helm, no archivos sueltos. Este pone en el clúster los objetos que le da [`main.tf`](../main.tf), tal cual.

| Archivo | Qué es |
|---|---|
| [`Chart.yaml`](Chart.yaml) | El nombre del chart |
| [`templates/`](templates/README.es.md) | Su única plantilla |
| [`.helmignore`](.helmignore) | Los README, que Helm leería como manifiestos |
