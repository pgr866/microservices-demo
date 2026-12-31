# El CI y el CD

*[English](README.md)*

- **CI** (*Continuous Integration*): comprobar cada cambio de forma automática antes de fusionarlo en `main`. Importa porque lo que entra en `main` se despliega: Argo CD lo lee de ahí.
- **CD** (*Continuous Delivery*): llevar lo fusionado hasta donde se ejecuta. Aquí es construir, probar, analizar, publicar y firmar las imágenes, para que en B y D **solo corra lo que el proyecto construyó, probó y analizó**.

Aquí está lo que ejecutan los pipelines además de las comprobaciones de cada servicio, que están en su `Dockerfile.dev`. Todo corre en Docker, así que da lo mismo en cualquier máquina. Quién lo lanza y cuándo, en [los workflows](../.github/workflows/README.es.md).

| Archivo | Qué es |
|---|---|
| [`run.sh`](run.sh) | Ejecuta `check.sh` en la imagen que tiene las herramientas |
| [`check.sh`](check.sh) | Las comprobaciones de la plataforma: los manifiestos, Terraform, los scripts y los workflows, cada cosa con la herramienta que entiende de ella, y si D cabe en las máquinas de AKS |
| [`scan.sh`](scan.sh) | Busca vulnerabilidades y secretos en las imágenes, con Trivy. En el CI solo informa; en el CD para la firma |
| [`publish.sh`](publish.sh) | El CD: sube las imágenes, las analiza y las firma, todas o ninguna |
| [`mirrors.txt`](mirrors.txt) | Las imágenes de terceros que corren en B y D, y de dónde viene cada una |
| [`Dockerfile`](Dockerfile) | Las herramientas, cada una por su digest |

## Las comprobaciones de la plataforma

```sh
ci/run.sh       # ~20 s; la primera vez, descarga las herramientas, los esquemas y los providers
```

Comprueba **lo que se despliega en el clúster, sin clúster y sin cuenta de Azure**. Llama a cada herramienta y se para en la primera que dice que no; su último título dice cuál fue.

| Qué mira | Con qué |
|---|---|
| Que cada escenario se construye, y tiene lo que ponen sus factores y nada más | `kubectl kustomize` y las listas `holds` |
| Que cada campo de cada objeto existe y es de su tipo, también los de Istio y Kyverno | kubeconform |
| Malas prácticas conocidas. Se salta solo lo que es a propósito | kube-linter |
| Que las políticas dejan entrar a los pods de B y D, y rechazan uno malo | Kyverno |
| **Que D con el vecino ruidoso cabe en las máquinas de AKS** ([qué suma](../terraform/README.es.md#qué-cabe)) | Una suma |
| Las reglas de Prometheus, Terraform, los scripts y los workflows | promtool, terraform, k6, shellcheck, actionlint |
| Que no hay ningún identificador de la cuenta de Azure en git | `git grep` |

**Lo que solo dice un clúster:** Pod Security, la quota y el LimitRange en acción, dónde cae cada pod y si la tienda funciona. Para eso están kind y las pruebas de [`e2e/`](../e2e/README.es.md).

**Un escenario nuevo** va en las listas `holds` de `check.sh`, con lo que tiene que tener.

**Una versión nueva de una herramienta** va en `Dockerfile`, con su digest. `kubectl` sigue al clúster; Helm, al que lleva dentro Argo CD; la línea de órdenes de Kyverno, a Kyverno. Nadie actualiza solo lo que está fijado: se hace a mano.

## Las imágenes

```sh
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh      # las diez imágenes, y las pruebas de la tienda con ellas
ci/scan.sh /tmp/reports boutique/frontend:e2e                       # las vulnerabilidades de una de ellas
```

Cuando se fusiona en `main` algo que entra en una imagen, [`cd.yaml`](../.github/workflows/cd.yaml), en orden y parándose en lo primero que falla:

1. construye las diez imágenes, prueba la tienda con ellas y las sube a `ghcr.io/pgr866/boutique`, con una copia de las de terceros que corren en B y D, en `others/`;
2. las analiza y **las firma todas o ninguna,** cada una una sola vez: una vulnerabilidad crítica, un secreto o una imagen en la que Trivy no vio ningún paquete lo para;
3. abre una pull request con sus digests ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)). Su CI espera a que el autor pulse «Approve workflows to run», y **fusionarla es aprobar que se desplieguen**. Volver atrás es revertirla.

Las publicadas están en la [página de paquetes](https://github.com/pgr866?tab=packages) (`boutique/…`). Es el registro de GitHub (**GHCR**), el mismo para kind y para AKS, y público: así es gratis y Kyverno lee las firmas sin contraseña.

- **Trivy** compara la lista de paquetes de una imagen con las vulnerabilidades conocidas, que descarga cada día.
- **En el CI solo informa:** una vulnerabilidad se publica cualquier día sobre código que nadie ha tocado, y bloquear pararía la pull request de quien no la causó. Quien bloquea es el CD.
- **«No he mirado» nunca es «no hay nada»:** si Trivy no ve ningún paquete en una imagen, no pasa.

### La firma

- **Qué es:** un dato criptográfico ligado al **digest** de la imagen (la huella de su contenido), que dice quién la publicó. Si cambia un bit, cambia el digest y la firma ya no vale.
- **Sin clave que robar** (*keyless*): el job pide a GitHub un papel firmado que dice quién es ([OIDC](../terraform/README.es.md#github-entra-sin-contraseña)), **Sigstore** lo cambia por un certificado de diez minutos, **cosign** firma, y la firma queda en un registro público que no se puede reescribir.
- **Qué dice:** «construida por el CD de `main`, probada y analizada sin nada crítico, por exactamente este digest». No que la imagen sea segura para siempre.
- **La frontera es quién firma, no quién sube:** cualquier workflow puede subir una imagen, pero solo `cd.yaml` en `main` produce la firma que [Kyverno](../kustomize/policies/README.es.md) cree.
- Cada imagen lleva además su **SBOM** (*Software Bill of Materials*): la lista de todo lo que contiene.

**Comprobarla** como lo hace Kyverno, con la imagen de `frontend` que hay en git:

```sh
docker build --quiet --target cosign --tag ci-cosign ci
IMAGEN=$(kubectl kustomize kustomize/overlays/b | grep -o 'ghcr.io/pgr866/boutique/frontend@.*')
docker run --rm ci-cosign verify --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity https://github.com/pgr866/microservices-demo/.github/workflows/cd.yaml@refs/heads/main "$IMAGEN"
```

### Probar el CD en este ordenador

Contra un registro local, con una clave de prueba. Escribe el componente de las imágenes: al final hay que dejarlo como estaba.

```sh
docker run -d --rm -p 127.0.0.1:5000:5000 --name registry registry:3
docker build --target cosign --tag ci-cosign ci
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/k" -w /k -e COSIGN_PASSWORD= -e HOME=/tmp ci-cosign generate-key-pair
export IMAGES=localhost:5000/boutique TAG=test COSIGN_PASSWORD=
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
ci/publish.sh --key cosign.key --tlog-upload=false --use-signing-config=false --allow-http-registry
git restore kustomize/components/images-ghcr && rm cosign.key cosign.pub
```

## El staging

Un entorno de prueba donde se despliegan las imágenes de la pull request de los digests **antes de fusionarla**.

```sh
gh workflow run staging.yaml -R pgr866/microservices-demo      # durante una sesión en Azure; el autor lo aprueba
```

- **Es el escenario B, en `boutique-staging`,** porque tiene toda la seguridad de producción, que es lo que rompe un cambio de imágenes.
- **Lo despliega Argo CD,** con el último commit de la pull request. Cuando todo está sano corren las pruebas de [`e2e/`](../e2e/README.es.md) dentro del clúster, y al acabar se borra, pase o no ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).
- **Es una limitación:** el job entra en el clúster como administrador, y lo que lo limita es lo que dice el propio job.

Cómo está pensado, en las notas del [CI](../docs/notes/ci-platform.md) y del [CD](../docs/notes/cd.md).
