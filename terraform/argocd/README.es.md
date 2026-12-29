# Argo CD en AKS

*[English](README.md)*

Instala Argo CD en el clúster de AKS y le da los tres archivos de [`argocd/`](../../argocd/README.es.md). Lo demás lo trae él de git.

| Archivo | Qué es |
|---|---|
| [`main.tf`](main.tf) | Argo CD, y lo que se le da: la revisión que despliega, y que es AKS |
| [`objects/`](objects/README.es.md) | El chart con el que Terraform aplica esos archivos |
| [`versions.tf`](versions.tf) | Las versiones, y dónde se guarda el estado |
| [`.terraform.lock.hcl`](.terraform.lock.hcl) | La versión exacta del provider y su huella. Lo escribe Terraform |
