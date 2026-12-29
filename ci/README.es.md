# El CI y el CD

*[English](README.md)*

Lo que ejecutan los pipelines además de las comprobaciones de cada servicio, que están en su `Dockerfile.dev`. Todo corre en Docker, así que da lo mismo en cualquier máquina. Cómo está pensado está en las notas del [CI](../docs/notas/ci-platform.md) y del [CD](../docs/notas/cd.md).

| Archivo | Qué es |
|---|---|
| [`run.sh`](run.sh) | Ejecuta `check.sh` en la imagen que tiene las herramientas |
| [`check.sh`](check.sh) | Las comprobaciones de la plataforma: los manifiestos, Terraform, los scripts y los workflows, cada cosa con la herramienta que entiende de ella, y si D cabe en las máquinas de AKS |
| [`scan.sh`](scan.sh) | Busca vulnerabilidades y secretos en las imágenes, con Trivy. En el CI solo informa; en el CD para la firma |
| [`publish.sh`](publish.sh) | El CD: sube las imágenes, las analiza y las firma, todas o ninguna |
| [`mirrors.txt`](mirrors.txt) | Las imágenes de terceros que corren en B y D, y de dónde viene cada una |
| [`Dockerfile`](Dockerfile) | Las herramientas, cada una por su digest |

## Las comprobaciones de la plataforma

```bash
ci/run.sh       # ~20 s; la primera vez, descarga las herramientas, los esquemas y los providers
```

Se para en la primera herramienta que dice que no, y su último título dice cuál fue.

**Un escenario nuevo** va en las listas `holds` de `check.sh`, con lo que tiene que tener.

**Una versión nueva de una herramienta** va en `Dockerfile`, con su digest. `kubectl` sigue al clúster; Helm, al que lleva dentro Argo CD; la línea de órdenes de Kyverno, a Kyverno.

## Las imágenes

```bash
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh      # las diez imágenes, y las pruebas de la tienda con ellas
ci/scan.sh /tmp/reports boutique/frontend:e2e                       # las vulnerabilidades de una de ellas
```

Cuando se fusiona en `main` algo que entra en una imagen, [`cd.yaml`](../.github/workflows/cd.yaml):

1. construye las diez imágenes, prueba la tienda con ellas y las sube a `ghcr.io/pgr866/boutique`, con una copia de las de terceros que corren en B y D, en `others/`;
2. las analiza y **las firma todas o ninguna,** cada una una sola vez: una vulnerabilidad crítica, un secreto o una imagen en la que Trivy no vio ningún paquete lo para;
3. abre una pull request con sus digests ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)). Su CI espera a que el autor pulse «Approve workflows to run», y fusionarla es aprobar que se desplieguen.

Para probar el CD contra un registro de este ordenador, con una clave de prueba. Escribe el componente de las imágenes: al final hay que dejarlo como estaba.

```bash
docker run -d --rm -p 127.0.0.1:5000:5000 --name registry registry:3
docker build --target cosign --tag ci-cosign ci
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/k" -w /k -e COSIGN_PASSWORD= -e HOME=/tmp ci-cosign generate-key-pair
export IMAGES=localhost:5000/boutique TAG=test COSIGN_PASSWORD=
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
ci/publish.sh --key cosign.key --tlog-upload=false --use-signing-config=false --allow-http-registry
git restore kustomize/components/images-ghcr && rm cosign.key cosign.pub
```

## El staging

```bash
gh workflow run staging.yaml      # durante una sesión en Azure; el autor lo aprueba
```

Despliega el escenario B con las imágenes de la pull request de los digests en `boutique-staging`, prueba la tienda y lo borra ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).
