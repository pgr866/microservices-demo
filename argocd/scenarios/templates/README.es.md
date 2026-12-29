# Los escenarios y producción

*[English](README.md)*

Qué tiendas puede haber. De qué está hecha cada una está en [`kustomize/overlays/`](../../../kustomize/overlays/README.es.md).

| Archivo | Qué es |
|---|---|
| [`scenarios.yaml`](scenarios.yaml) | Una aplicación para cada escenario, y otra para el staging. No siguen a git solas: [`scenario.py`](../../scenario.py) despliega una cuando una ejecución lo pide |
| [`production.yaml`](production.yaml) | Producción y su entrada pública, solo mientras `production` es `true`. Estas dos sí siguen a git |
