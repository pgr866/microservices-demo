# What the tests share

*[Español](README.es.md)*

The functions that the end-to-end tests ([`e2e/`](../README.md)) and the load of the campaign ([`k6/`](../../k6/README.md)) use alike.

| File | What it is |
|---|---|
| [`shop.js`](shop.js) | A function for each page and form of the shop, with its products and its currencies |
| [`whole.js`](whole.js) | Makes a script that breaks halfway fail. Without it, k6 would end as passed |
| [`kustomization.yaml`](kustomization.yaml) | Puts `shop.js` in the cluster, in the ConfigMap `shop-lib`, for the load of the campaign |
