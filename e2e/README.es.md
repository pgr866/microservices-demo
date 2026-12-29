# Pruebas de punta a punta

*[English](README.md)*

La tienda entera con las imágenes de producción de los 10 servicios, cada una ejecutada como en Kubernetes (sistema de archivos de solo lectura, sin capabilities, sin escalada de privilegios), y [k6](https://k6.io) entrando por `frontend` como lo haría un usuario.

- `smoke.js`: todas las páginas y formularios. Comprueba una compra completa, el carrito, el cambio de moneda y los errores que tienen que llegar al navegador con el código correcto: producto desconocido 404, formulario inválido 422, tarjeta caducada 400, carrito vacío 400, y un POST desde otro sitio 403. También comprueba las cabeceras de seguridad, que por HTTP sin cifrar la cookie de sesión no es `Secure` y no hay HSTS y que las dos cosas están cuando la entrada pública reenvía una petición que llegó por TLS (`X-Forwarded-Proto: https`), y que el identificador de sesión nunca aparece en la página.
- `cart-concurrent.js`: 50 usuarios añaden el mismo producto al mismo carrito a la vez, y el carrito tiene que acabar con los 50 (sumas atómicas en Redis).
- `payment-hung.js`: se ejecuta con `paymentservice` en pausa, para que acepte la llamada pero no conteste nunca. El pedido tiene que fallar con 504 cuando se agota el plazo de 5 s de la petición, no enseñar ningún detalle interno y conservar el carrito. Cuando `run.sh` lo reanuda, `paymentservice` todavía procesa ese cobro pendiente, así que con `KEEP=1` su log enseña una transacción sin pedido.
- `redis-down.js`: se ejecuta con `redis-cart` parado. La página del carrito tiene que fallar al momento con 503, sin esperar a que se agote el plazo, y no enseñar ningún detalle interno.
- `load.js`: la carga y el testigo de la campaña ([`k6/`](../k6/README.es.md)), una vez: todas las páginas de la mezcla y una compra entera. Nada más los ejecuta fuera del clúster.
- `lib/whole.js`: un script que se rompe a mitad falla. Sin él, k6 escribe la excepción en su log y termina como aprobado, sin contar las comprobaciones que no llegaron a ejecutarse.
- `lib/shop.js`: las páginas y los formularios de la tienda, una función para cada uno, con los nueve productos y las monedas de la tienda. La carga y el testigo de la campaña ([`k6/`](../k6/README.es.md)) lo importan en vez de copiarlo; en el clúster les llega del ConfigMap `shop-lib`, que [`lib/kustomization.yaml`](lib/kustomization.yaml) genera para ellos.

Antes de que empiece k6, el servicio `ready` espera, hasta 120 s, a que todos los servicios contesten a su comprobación de salud (gRPC `Health/Check` con `SERVING`, `/_healthz` en `frontend`, y el puerto de `redis-cart`), como las readiness probes de Kubernetes. Si un servicio no contesta, la ejecución falla y dice cuál es.

## Ejecutarlas

```sh
./run.sh
```

`run.sh` construye las imágenes, arranca la tienda y ejecuta las cinco pruebas (pausa `paymentservice` y para `redis-cart` para las dos últimas). Al final quita los contenedores; con `KEEP=1` la tienda se queda en marcha. Una comprobación que falla hace que k6, y con él `run.sh`, termine con un código distinto de cero, y entonces el log de cada servicio está en `logs/`, porque si no, se iría con los contenedores.

El CI la ejecuta en cada pull request, y bloquea (job `shop` de [`ci.yaml`](../.github/workflows/ci.yaml)), con `BUILD=0`: las imágenes ya construidas, tal cual, que son las que analiza después ([`ci/README.es.md`](../ci/README.es.md#las-imágenes)). [`compose.yaml`](compose.yaml) dice cómo se construyen las diez; `IMAGES` y `TAG` cambian su registro y su etiqueta.

Con la tienda en marcha (`KEEP=1`), una sola prueba:

```sh
docker compose run --rm k6 run smoke.js
```

## Ejecutarlas en Kubernetes

`kustomization.yaml` ejecuta `smoke.js` y después `cart-concurrent.js`, las pruebas que no necesitan que se provoque ningún fallo, como un Job (`job.yaml`, con la copia de k6 que el CD guarda y firma: B y D piden la firma) en el namespace de la tienda que se prueba y contra su Service `frontend`, con los mismos scripts desde un ConfigMap. Su NetworkPolicy deja que k6 llegue a `frontend` (y al DNS, y a `istiod` por su proxy de Istio) también bajo la política `deny-all` del escenario protegido, y deja que Prometheus lea su proxy. El Job corre en el pool de nodos `carga`, como k6 en la campaña: tolera el taint de ese pool y lo elige por su etiqueta ([`kind/README.es.md`](../kind/README.es.md#pools-de-nodos)). Desde la raíz del repositorio:

```sh
kubectl apply -k e2e -n <namespace>
kubectl logs -f job/e2e -n <namespace> --pod-running-timeout=2m
kubectl wait --for=condition=complete --timeout=10s job/e2e -n <namespace>
kubectl delete -k e2e -n <namespace>
```

`kubectl wait` falla si no pasaron todas las comprobaciones. El Job no se reintenta (`backoffLimit: 0`); para volver a ejecutarlo, bórralo antes.
