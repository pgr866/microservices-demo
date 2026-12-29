# El permiso para los fallos

*[English](README.md)*

Deja que Chaos Mesh actúe en un escenario. No cambia nada por sí mismo.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Añade una anotación al namespace. Sin ella, un fallo no elige ningún pod y no hace nada, sin avisar (fallo 39) |
