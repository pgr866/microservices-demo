# Lo que comparten las pruebas

*[English](README.md)*

Las funciones que usan por igual las pruebas de punta a punta ([`e2e/`](../README.es.md)) y la carga de la campaña ([`k6/`](../../k6/README.es.md)).

| Archivo | Qué es |
|---|---|
| [`shop.js`](shop.js) | Una función para cada página y formulario de la tienda, con sus productos y sus monedas |
| [`whole.js`](whole.js) | Hace que falle un script que se rompe a mitad. Sin él, k6 terminaría como aprobado |
| [`kustomization.yaml`](kustomization.yaml) | Pone `shop.js` en el clúster, en el ConfigMap `shop-lib`, para la carga de la campaña |
