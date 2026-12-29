# El clúster

*[English](README.md)*

Lo que se crea en cada sesión y se destruye al terminarla: desde que existe, 0,40 € la hora. Los pasos: [`terraform/`](../README.es.md#una-sesión).

| Archivo | Qué es |
|---|---|
| [`main.tf`](main.tf) | La red, el clúster y sus tres máquinas |
| [`limits.tf`](limits.tf) | Lo que esta cuenta no puede tener, para que diga que no el plan antes que Azure |
| [`variables.tf`](variables.tf) | Lo que se puede cambiar: la región, la zona, la versión de Kubernetes y las máquinas |
| [`versions.tf`](versions.tf) | Las versiones, y dónde se guarda el estado |
| [`.terraform.lock.hcl`](.terraform.lock.hcl) | La versión exacta del provider y su huella. Lo escribe Terraform |
