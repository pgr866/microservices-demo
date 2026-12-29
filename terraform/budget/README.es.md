# El aviso de gasto

*[English](README.md)*

Un correo al 50 y al 80 % del crédito. Solo avisa, y con 8-24 h de retraso: lo que frena es el límite de gasto de la cuenta.

| Archivo | Qué es |
|---|---|
| [`main.tf`](main.tf) | El presupuesto y sus correos |
| [`variables.tf`](variables.tf) | El crédito, en euros, y desde qué día cuenta |
| [`versions.tf`](versions.tf) | Las versiones, y dónde se guarda el estado |
| [`.terraform.lock.hcl`](.terraform.lock.hcl) | La versión exacta del provider y su huella. Lo escribe Terraform |
