# Las políticas de Kyverno

*[English](README.md)*

Lo que Kyverno le pide a cada pod nuevo de B y D. Se instalan una sola vez para todo el clúster, y solo actúan en los namespaces con la etiqueta `security=on`. Si Kyverno no contesta, el pod no entra.

| Archivo | Qué es |
|---|---|
| [`kyverno-policies.yaml`](kyverno-policies.yaml) | Cada contenedor dice qué CPU y qué memoria necesita, su imagen va por digest, y el pod no tiene token |
| [`verify-images.yaml`](verify-images.yaml) | Cada imagen tiene la firma de nuestro CD |
| [`kustomization.yaml`](kustomization.yaml) | Junta los dos. Lo aplica Argo CD |
