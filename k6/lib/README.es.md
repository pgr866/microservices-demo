# Lo que comparten los scripts de la carga

*[English](README.md)*

Dos piezas que importan la carga, el testigo y la calibración ([`k6/`](../README.es.md)).

| Archivo | Qué es |
|---|---|
| [`run.js`](run.js) | Cuánto dura una ejecución, con el calentamiento aparte; las etiquetas de sus métricas; cuántos usuarios virtuales necesita; y el resumen que deja |
| [`mix.js`](mix.js) | Las páginas de la carga, y cada cuánto se pide cada una. Entre todas llegan a los diez servicios |
