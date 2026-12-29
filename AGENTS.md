# TFM — Memoria de contexto y hoja de ruta

> Lo que hace falta para seguir el trabajo: qué se mide, qué está decidido y qué falta. No se vuelve a discutir lo decidido sin un motivo nuevo. El porqué y cómo se probó cada cosa están en las notas ([`docs/notas/`](docs/notas/README.md)), las decisiones ([`docs/adr/`](docs/adr/README.md)) y el catálogo de fallos ([`docs/fault-catalog.md`](docs/fault-catalog.md)). La versión larga de este documento, con la historia de cada tarea, está en git: [commit `ee2300a8`](https://github.com/pgr866/microservices-demo/blob/ee2300a8/AGENTS.md).

## 0. Resumen del proyecto

**Título:** Evaluación de seguridad y resiliencia en orquestación de microservicios: un análisis experimental de rendimiento, aislamiento y recuperación ante fallos con Kubernetes.

**Objetivo personal: aprender Kubernetes a fondo.** El objetivo académico es el del título, y el experimento es el vehículo del aprendizaje: cada concepto se estudia, se rompe a propósito y se mide.

**Sistema bajo prueba:** fork de [Online Boutique de Google](https://github.com/GoogleCloudPlatform/microservices-demo): 10 microservicios en 5 lenguajes.

**Stack:** Azure (AKS), Terraform, GitHub Actions (OIDC), Argo CD, Kubernetes + Cilium, Istio, `kind`, Kustomize, Kyverno, Chaos Mesh, Prometheus, Grafana, k6, Trivy, cosign.

**Restricciones:** 3 meses a dedicación casi completa y **91 $ de Azure** (unos 83 €; Azure for Students, caducan el 12 de noviembre de 2027), con 6 CPU por región y 4 por familia de máquinas, que no se pueden ampliar (no se pasa a pago por uso: quitaría el freno de gasto). El 90 % del trabajo va en `kind` (gratis); Azure, solo para comprobar la infraestructura y para la campaña.

### Principios de trabajo

1. **Primero a mano, luego con herramientas.**
2. **Aprender rompiendo:** cada tema acaba en un fallo provocado y diagnosticado, en el catálogo.
3. **Cada tema se escribe:** una nota corta en `docs/notas/` (qué es, cómo falla, cómo se mide). Es la base de la memoria.
4. **CI, CD y Terraform no se recortan.**
5. **Decisiones en ADRs,** con el motivo.
6. **Commits sin coautoría:** sin la línea `Co-Authored-By` ni ninguna otra atribución, sin que haga falta recordarlo.
7. **Lo que está en el repositorio, el usuario tiene que poder explicarlo.** Si no merece la pena entenderlo, sobra.

---

## 1. Diseño experimental

### Factores (diseño 2×2)

| | Resiliencia OFF | Resiliencia ON |
|---|---|---|
| **Seguridad OFF** | **A** base | **C** resiliencia |
| **Seguridad ON** | **B** seguridad | **D** ambas |

Cada factor es un *component* de Kustomize; cada escenario, un overlay con su namespace (`boutique-a`, `-b`, `-c`, `-d`). Dos variantes: **A0**, A sin mesh, solo en E1 (dice cuánto cuesta el propio mesh); y **C′**, C sin circuit breaker, solo en E2b (sin ella, H4c no se puede contrastar).

- **El mesh (Istio) está en los 4** (petición del tutor), igual en todos: si solo estuviera en C y D, su latencia se confundiría con la resiliencia. Sin reintentos (taparían los fallos), 1 s para abrir una conexión y 1 s por llamada al catálogo (así el proxy se rinde antes que `frontend`, y el circuit breaker lo cuenta; fallo 20).
- **Seguridad (B y D):** Pod Security `restricted`; NetworkPolicy que cierra todo y abre quién llama a quién; requests y limits por servicio, `LimitRange` y quota; seccomp; sin token de la API; Kyverno (requests y limits, imágenes por digest, sin token, y la firma del CD en toda imagen del pod), siempre con `Deny` y `failurePolicy: Fail`; mTLS `STRICT` y `AuthorizationPolicy` por identidad. Istio ya cifra en los 4: `STRICT` añade rechazar a quien no está en el mesh.
- **Resiliencia (C y D):** 2 réplicas de los diez servicios sin estado (`redis-cart` se queda en 1: con 2 se partirían los carritos), repartidas por nodo; PDB `minAvailable: 1`; `startupProbe` cada segundo; pausa `preStop` de 5 s; y circuit breaker del catálogo (fuera tras 5 fallos seguidos, 30 s la primera vez, nunca más de la mitad).
- **En A y C la app va sin requests ni limits.** Sin eso, el experimento del vecino ruidoso no tiene sentido. Los del proxy son iguales en los 4.
- **La quota es idéntica en B y D,** para 2 réplicas, con los proxies dentro y hueco para un pod de más por Deployment (con la quota justa, un sustituto espera a que el viejo termine, y H4b mediría eso).
- **Mismas imágenes en los 4** durante todo el experimento.

### Hipótesis

Los números son del piloto en `kind` ([nota](docs/notas/pilot.md)): dicen que se puede medir, no cuánto saldrá en AKS.

- **H1: la seguridad no degrada de forma relevante la latencia ni el consumo.** El número (ADR 0012): el p95 de E1 a la tasa de la campaña y la CPU por página, B / A y D / C dentro de cada ronda, con un test de equivalencia y un margen de ±10 %. Un resultado nulo es válido. Piloto: p95 1,02-1,07; con el calentamiento de 3 min, 1,00. **Un límite mal puesto parece el coste de la seguridad** (fallo 58).
- **H2: la seguridad bloquea el 100 % del movimiento lateral.** Un pod no autorizado lee los carritos de Redis en A y C (40 de 40) y no en B y D (0 de 40), parado por la NetworkPolicy. Quien puede crear pods con la identidad de `cartservice` pasa: la frontera es RBAC, y va a limitaciones.
- **H3: limits y quotas mitigan al vecino ruidoso.** El número (ADR 0010): cuántas veces más lentas son las páginas más lentas del testigo (p95) mientras dura el vecino que en los 2 min anteriores de la misma ejecución. Piloto: A 5,6-8,5; C 3,9-5,6; B y D, 1,00-1,05.
- **H4:** (a) **la resiliencia reduce el tiempo de recuperación (MTTR) y los errores;** (b) **lo que la seguridad añade al recrear un pod se mide, no se da por nulo:** lo que tarda Kyverno con el pod nuevo (ADR 0022 y 0025), 0 en A y C, milisegundos en `kind`, y 4-6 s si esa copia de Kyverno no ha visto la imagen, que en AKS, con 3 copias, puede pasar: se mide tal cual (ADR 0029); (c) **el circuit breaker reduce los errores durante un fallo gris** (C frente a C′).

### Experimentos

- **E1, rendimiento:** tres escalones de 2 min, a la mitad, una vez y una vez y media la tasa de la campaña, en A0, A, B, C y D. Se compara el de en medio.
- **E2, fallo:** `pod-kill` de Chaos Mesh con `gracePeriod: 0` sobre `productcatalogservice` ([motivos](docs/notas/resilience.md)): solo un pod nuevo pasa por la admisión, y el del catálogo arranca enseguida, así que se mide Kubernetes y no el servicio.
- **E2b, fallo gris:** durante 90 s, una réplica del catálogo y sus llamantes no se oyen, y Kubernetes la ve sana. Cuenta la fracción de compras del testigo que fallan mientras dura (ADR 0007). `kind`: 100 % en A y B, 81-88 % en C′, 8-12 % en C, 13-16 % en D.
- **E3, aislamiento:** el intruso (H2), sin carga, con un control que sí tiene que entrar y alguien que firme cada «no» (fallo 49); y el vecino ruidoso (H3), `stress-ng` con un hilo por CPU durante 2 min junto a un pod de `frontend`, que reserva 200m y no dice límite: se lo pone el `LimitRange` de B y D, y es lo único que cambia (ADR 0009).

### Metodología

- **Carga:** k6 a tasa constante (con usuarios fijos se subestima la latencia, fallo 35), al ~60 % de la saturación de A calibrada en AKS (ADR 0006), la misma en los 4. Un **testigo** aparte entra, ve un producto, lo añade y compra cada 0,5 s.
- **k6 corre dentro del clúster,** en su namespace, en el mesh y en el pool `carga`, y llama al Service de `frontend`, nunca a la entrada pública. Una ejecución con iteraciones perdidas no vale (fallo 36).
- **Una ejecución:** 3 min de calentamiento (ADR 0013), 5 de medida y el fallo en el minuto 2. El escenario se despliega desde cero antes y se borra después; **solo existe el que se mide** (ADR 0008).
- **Dos MTTR, desde el momento en que Chaos Mesh actuó:** hasta que el pod nuevo está listo (ADR 0002) y hasta que el testigo vuelve a ser atendido como antes (ADR 0005).
- **5 rondas (3 + 2 en dos sesiones), los 4 escenarios en cada una.** El orden sale de una semilla y cada segunda ronda va al revés (ADR 0011). Con 3 rondas ningún contraste puede salir.
- **Una ejecución solo se repite si no vale, nunca por su número** (ADR 0011 y 0036): no acabó, k6 no envió todo o Prometheus no tiene su CPU. Tres intentos como mucho, y todos se guardan.
- **Análisis, fijado antes de medir** (ADR 0032 y 0037, [nota](docs/notas/analysis.md)): H1, TOST emparejado por ronda; H2, H3, H4a y H4c, Mann-Whitney exacto; Holm dentro de cada hipótesis; H4b, descrita. Las comparaciones son B-A y D-C, C-A y D-B, y C-C′: cada una más encarece las otras.
- **La campaña se congela en un `git tag`,** sin producción, y no mide nada que no sea ese commit. Se lanza desde GitHub, un job aprobado por ronda (`experiment.yaml`, ~3 h 20 min cada una), y lo medido se guarda en el almacén del estado de Terraform. Plan B, la misma orden desde el portátil.
- **Fijado e igual en los 4:** `REQUEST_TIMEOUT` (5 s), `MAX_WORKERS`, sin reintentos, los plazos del proxy, los números del circuit breaker, el servicio objetivo y el tipo de fallo.
- **Nada de lo que mide comparte máquina con la tienda** (pool `app`, con taint). En AKS, todo lo demás va en una sola, `carga`, porque solo hay 6 CPU (ADR 0017).
- **Sin autoescalado en lo que se mide;** el de `frontend` está en producción (ADR 0034 y 0040).

---

## 2. Estado y lo que falta

| Tarea | Estado | Dónde se cuenta |
|---|---|---|
| 1-3. Los servicios y sus pruebas | ✅ Código congelado | Sección 3 |
| 4. Kubernetes en `kind`, tema a tema | ✅ | Notas `workloads` a `mesh-security`, fallos 1-24 |
| 5 y 7. Terraform | 🔄 Falta la sesión 2 | `terraform`, `azure-session` |
| 6. CI | ✅ | `ci`, `ci-platform` |
| 8. Escenarios (Kustomize) | 🔄 Faltan los límites de la campaña | `kustomize`, `scenarios` |
| 9. Probes y autoescalado | ✅ | `autoscaling` |
| 10. CD | 🔄 Falta la sesión 2 | `cd` |
| 11. Pipeline de Infra | 🔄 Falta usarlo de verdad | `terraform` |
| 12. Experimento y análisis | 🔄 Falta AKS | `load`, `chaos`, `isolation`, `pilot`, `analysis`, `experiment` |
| 13. Argo CD | ✅ | `argocd` |
| 14. Observabilidad | 🔄 Falta la memoria en AKS | `observability` |

**Ahora: la sesión de Azure 2** (paso 5 de abajo). La revisión a fondo terminó el 28 de diciembre de 2026 ([PR 75](https://github.com/pgr866/microservices-demo/pull/75)): el proyecto se repasó carpeta a carpeta y se quitó lo que sobraba. Los servicios (`src/`) no entran, estaban revisados de antes. Se cambia algo solo con un motivo, y **si cambia algo que se mide,** se repite antes en `kind` el plan corto (`campaign/lab/short.toml`, ~23 min) o el piloto entero.

### Orden (decidido): en Azure no se desarrolla, se comprueba

1. ✅ Todo lo que se puede en local.
2. ✅ **Sesión de Azure 1** (5 de diciembre de 2026, 56 min de máquinas, ~0,52 €): la red, el mesh, las políticas, Chaos Mesh y las métricas funcionan sobre el Cilium gestionado. No hace falta el plan B (el Istio de AKS).
3. ✅ **La revisión a fondo** (arriba).
4. 🔄 **Los README en español.** ✅ La traducción (29 de diciembre de 2026): tienen `README.md` y `README.es.md` las carpetas principales y las subcarpetas donde hay algo que explicar, no todas (decidido por el usuario). Más adelante: bien explicado cada archivo de la carpeta, con lo importante de los apuntes; y al final, los de inglés al mismo nivel.
5. **Sesión de Azure 2,** medio día (2-3 €), con los pasos de [`terraform/README.md`](terraform/README.md#a-session). Abajo, su lista.
6. **La reunión con el tutor,** con la presentación ampliada. Ahí se decide si se hace la versión HTTP: solo si insiste.
7. **La campaña,** dos sesiones en días distintos, sin tocar nada. Antes, el `git tag`.

La memoria y la defensa las lleva el usuario por su cuenta: no son tareas de aquí.

**Antes de la sesión 2** se puede pedir gratis el `plan` de `infra.yaml`, que no crea nada: su versión corta aún no ha corrido en GitHub. El CD corto sí, el 28 de diciembre: 14 imágenes firmadas en 6 min 40 s, y su PR fusionada.

### Para la sesión 2

- **Antes de nada, borrar** lo que quedó del registro de Azure: su grupo, vacío, y un permiso de la identidad en él (ADR 0027).
- **Que GitHub cree y destruya** con `infra.yaml`, con la red del portátil detrás. Nunca se ha hecho: la sesión 1 fue con la cuenta del usuario.
- **Calibrar la tasa** y mirar qué se satura allí (en `kind`, el proxy de `frontend`, fallo 38).
- **Fijar requests, limits y quota** (abajo).
- **El CD entero:** producción, su dirección pública, el nombre gratuito de Azure, Let's Encrypt (puede negarse: esos nombres cuentan como `azure.com`; su servidor de pruebas es un valor), el staging al lado y un cambio que llega solo.
- **Una ronda corta** con `experiment.yaml`, que será la primera vez que ese job corre.
- **La memoria de Prometheus** y los recursos de k6 a la tasa de la campaña.

**Los límites de la campaña (Tarea 8).** Los de hoy no valen: a 50 páginas/s frenan a `frontend` en el 92 % de sus periodos. Criterio (ADR 0012 y 0013): ningún contenedor de B y D frenado en más del 5 % de sus periodos, ni en el último escalón de E1 ni con el testigo; `currencyservice` necesita 500m o más, aunque de media use menos (fallo 57). Cuánta CPU usa cada uno sale de E1 en A. Al cambiarlos: recalcular la quota, revisar los 200m del vecino (son el valor por defecto del `LimitRange`) y mirar si caben, también el staging junto a producción.

### Qué cabe en AKS

De los 1.900m que da cada máquina: en la más llena de la tienda, 1.860 con D y el vecino (lo suma `ci/check.sh`); en la de las herramientas, 1.749. **Quedan 40m por máquina de la tienda para los requests de la Tarea 8, y 151 en la otra.** Producción reserva 2.890 de los 3.280m libres entre las dos de la tienda, y el staging, 330.

### Presupuesto

Tres máquinas, las 6 CPU que hay: dos `D2ds_v4` para la tienda y una `E2ds_v4` para lo demás. Con el balanceador, **0,40 €/h** (en Belgium Central, la reserva, un 8 % más).

| Concepto | Estimación |
|---|---|
| Sesión 1, hecha | ~0,52 € |
| Sesión 2 | ~2,50 € |
| Campaña (~20 h de máquinas en dos sesiones) | ~8 € |
| Margen | ~70 € |

**Se destruye entre sesiones:** encendido serían ~290 €/mes. Quedan solo el almacén del estado y el aviso de gasto, que llega con 8-24 h de retraso: lo que frena es el límite de la cuenta. Si se acaba el presupuesto, la campaña se repite en `kind` y se dice como limitación.

**Si el tiempo aprieta, cede en este orden** (nunca CI, CD ni Terraform, ni el circuit breaker, que pidió el tutor, ni las 5 rondas): el catálogo de fallos, solo cualitativo → `AuthorizationPolicy` → el factorial, reducido a A frente a D → A0 → lo opcional.

### Ramas

Una por bloque de trabajo, desde `main`, y se fusiona por PR con *merge commit*. `main` no admite commits directos ni excepciones, y pide el check `ci`. **Quien hace la rama la lleva hasta el final:** push y PR con `gh -R pgr866/microservices-demo` (es un fork, y `gh` apunta por defecto al de Google), título y descripción en inglés, ~6 viñetas; esperar a que Actions salga en verde, y si falla, arreglarlo en la rama; *merge commit* con el mensaje por defecto; actualizar `main` en local; dejar Argo CD leyendo `main` (`kind/up.sh`) y comprobar que todo queda sano; y solo entonces borrar la rama en GitHub y en local.

- **GitHub puede pausar los workflows de un fork que usa mucho Actions,** sin ningún error (pasó el 5 de diciembre de 2026): la PR se queda esperando. Se reactivan en la página de Actions. Agrupar los push.

---

## 3. Sistema bajo prueba (Tareas 1-3)

Todo lo exclusivo de Google Cloud se eliminó, y la carga de Locust se sustituyó por k6. Cada servicio tiene su README con todos sus comandos, sus pruebas, su `Dockerfile` endurecido, su `Dockerfile.dev` y su devcontainer.

### Reglas para cualquier cambio en un servicio

1. Compila, arranca y pasa sus tests.
2. Sin código específico de GCP ni OpenTelemetry. Sin código muerto ni variables que nadie lee.
3. **Tests solo de lógica real y alcanzable sin red,** con fakes en memoria. Las pruebas con los servicios reales van en `e2e/`.
4. El código generado, fuera del linter y de la cobertura. Nunca se tocan las cabeceras de licencia.
5. **`Dockerfile` de producción:** base por digest, con la versión de Alpine en la etiqueta y la misma en el builder y en la final; imagen final mínima y sin gestor de paquetes; dependencias verificadas por hash; usuario numérico sin privilegios (`65532` en distroless, `1000` en Alpine); `HEALTHCHECK NONE`; ningún `COPY` con `--chown` en el stage final.
6. **`Dockerfile.dev` multietapa,** con las mismas etapas en los 10: `test`, `lint`, `format`, `format-check`, `dependencies`, `codegen`, `reports` y, en Go, `race` y `vulncheck` (`cartservice` no tiene `format-check` ni `codegen`). `reports` ejecuta todas las comprobaciones sin fallar y deja lo que dijo cada una; las demás leen de ahí su veredicto. Son las que usa el CI. La última, `dev`, es la de Compose y el devcontainer.
7. **Cada servicio deja a propósito un único hallazgo del linter,** para demostrar que funciona. No corregirlo: su README dice cuál es.

| Servicios | Tests | Linter y formato | Cobertura mínima |
|---|---|---|---|
| `productcatalogservice`, `shippingservice` (Go) | `go test` | golangci-lint | 50 % |
| `checkoutservice`, `frontend` (Go) | `go test` | golangci-lint | 70 % |
| `paymentservice`, `currencyservice` (Node) | Jest | ESLint, Prettier | 70 % |
| `emailservice`, `recommendationservice` (Python) | pytest | ruff | 70 % |
| `adservice` (Java) | JUnit, JaCoCo | Checkstyle, google-java-format | 50 % |
| `cartservice` (C#) | xunit, Coverlet | `dotnet format` | 70 % |

Donde es del 50 %, casi todo lo que falta es el arranque del servidor: se prefiere bajar el mínimo a excluir código.

### Comportamiento que afecta al experimento

- **Puertos:** `frontend` 8082, `paymentservice` 50052, `recommendationservice` 8081, `shippingservice` 50051, `emailservice` 8080.
- **Errores gRPC,** iguales en todos: petición inválida → `InvalidArgument`; estado del sistema → `FailedPrecondition`; dependencia caída o saturada → `Unavailable`; otro fallo → `Internal`. El código de una dependencia nunca se reenvía. `frontend` los traduce a HTTP, y en un 5xx muestra un mensaje genérico. En el análisis, 503 y 504 cuentan juntos.
- **Plazo:** `frontend` corta cada petición a los 5 s, y el plazo baja por toda la cadena.
- **Apagado ordenado** con SIGTERM en los 10: terminan lo que tienen en 10 s.
- **Logs** en JSON. **Nunca** llevan número de tarjeta, CVV, email ni ID de sesión.
- **Redis:** cada carrito es un hash con caducidad de 48 h, y se escribe de forma atómica. Con Redis caído, falla al instante. El health check de `cartservice` no depende de Redis. Sin contraseña a propósito: limitar quién llega es cosa de la NetworkPolicy.
- **`frontend`:** CSP, CSRF, cookies `HttpOnly` y `SameSite=Lax`, y `Secure` y HSTS solo si la petición llegó por TLS, que lo dice la entrada pública.

### Pruebas de punta a punta ([`e2e/`](e2e/README.md))

Una sola batería, en k6, que entra por HTTP en `frontend`: en cada PR con las imágenes de producción, en el staging como Job, y sus funciones son las que usa la carga (`e2e/lib/shop.js`). **Un script de k6 que se rompe a mitad sale con 0:** por eso todos van dentro de `whole()`.

### Entorno de desarrollo

`compose.yaml` levanta los 10 servicios con recarga automática. Lo que no es obvio:

- Construir un devcontainer pide `BUILDX_BAKE_ENTITLEMENTS_FS=0` en el host.
- Tras cambiar `package.json`: `docker compose down -v <servicio>` y luego `up --build`.
- `adservice`: parar su contenedor antes de lanzar las etapas de Gradle, que comparten el bloqueo de `.gradle/`. Sin formato al guardar: el del editor da otro estilo.
- C#: el hallazgo del linter no sale en *Problems*, y guardar `CartService.cs` lo quita.
- Go: `go.lintTool` es `golangci-lint`; con `golangci-lint-v2` busca un programa con ese nombre.
- En Windows, el repo se clona dentro de WSL2.

---

## Tarea 4 — Kubernetes en `kind` ✅

- **Las versiones de AKS, no las últimas** (ADR 0001): Kubernetes 1.36.4, Cilium 1.19 sin kube-proxy, Istio 1.32 por Helm (no el add-on de AKS). `kind/up.sh` crea el clúster entero: 1 control plane y 4 workers en tres pools (`sistema`, `carga` y dos `app`).
- **Istio con sidecars nativos e `istio-cni`** (sin él, Pod Security rechaza los pods, fallo 17). El proxy reserva 20m y 64 MiB, con un límite de 1 CPU, igual en los 4.
- **Kyverno 1.20:** `ValidatingPolicy`, porque ya no aplica las `ClusterPolicy`. Escalarlo a 0 borra sus webhooks y desactiva todo: nunca durante la campaña.
- **No se toca** el límite de llamadas gRPC (fallo 5) ni la memoria de la JVM de `adservice`.

## Tareas 5 y 7 — Terraform 🔄

- **Tres carpetas, cada una con su estado** (ADR 0018): `budget`, `cluster` y `argocd`; y el arranque, `terraform/bootstrap.sh`, que crea el almacén del estado, la identidad de GitHub y los permisos. El arranque corto (27 de diciembre) aún no se ha ejecutado contra la cuenta.
- **Spain Central,** con Belgium Central de reserva; las tres máquinas, en la misma zona. Lo que la cuenta no puede tener se rechaza en el plan (`limits.tf`).
- **Nada cambia solo:** la versión de Kubernetes con su parche, y las actualizaciones de Azure, apagadas.
- **Argo CD se instala en su carpeta y se va con el clúster** (ADR 0039). Lo que cambia en AKS entra con un parámetro, `aks`, y `values/aks/`.
- **Ningún identificador de la cuenta en git** (lo mira el CI). El plan sí se ve en un log público de GitHub; un error de estado bloqueado enseña el usuario y el ordenador que lo tienen.
- **Antes de crear, mirar la doble verificación:** sin ella se puede crear y no borrar. Y el portátil, abierto y enchufado: con la tapa cerrada, la red no salta.

## Tarea 6 — CI ✅

- **Todo en `ci.yaml`,** con actions fijadas por SHA o una sola orden de Docker, y sin caché de lo que se compila (ADR 0035 y 0042). Cuatro jobs (los 10 servicios, `shop`, `platform` y `analysis`) y un check final, `ci`: un job nuevo va en su `needs`, o no bloquea nada.
- **Bloquean:** los tests, la cobertura, las carreras de datos, la tienda entera y todo lo de `platform`. **Informan:** linter, formato, Trivy y `govulncheck`.
- **`ci/check.sh`** llama a cada herramienta y se para en la primera que dice que no. Un escenario nuevo va en sus listas `holds`.
- **Nadie actualiza las versiones fijadas:** se hace a mano. Una imagen de terceros que corre en B y D se cambia en dos PR: primero la copia (`ci/mirrors.txt`), que firma el CD, y luego quien la usa. Redis 8.12.2 (28 de diciembre de 2026) tiene 9 vulnerabilidades altas, todas de BusyBox.

## Tarea 8 — Escenarios (Kustomize) 🔄

- **Componentes** `mesh`, `chaos`, `security` y `resilience` sobre una base común, que lleva también las imágenes (`images-ghcr`). Un overlay por escenario, cada uno crea su namespace. Dos no se miden: `production` y `staging`.
- **Reglas** ([por qué](kustomize/README.md)): ninguna etiqueta en los selectores; ningún nombre de namespace dentro de un objeto (fallo 28); los parches nombran su objeto; los escenarios nunca fijan imágenes; nadie escribe un escenario con `replace`, `edit` ni `set` (fallo 31).

## Tarea 9 — Probes y autoescalado ✅

- `timeoutSeconds: 3` en las probes de `cartservice` y `adservice`, en la base; la `startupProbe`, en la resiliencia (fallo 2).
- El autoescalador mira la CPU de la app y no la del pod: el proxy gasta más (fallo 71). En producción, git no dice cuántos pods tiene `frontend`: así Argo CD no se pelea con él (fallo 72).

## Tarea 10 — CD 🔄

- **Al fusionar en `main` algo que entra en una imagen,** `cd.yaml` construye las 10, prueba la tienda con ellas, las sube al registro de GitHub con las de terceros que corren en B y D, las analiza y **las firma todas o ninguna** (`ci/publish.sh`, ADR 0023 y 0038). La firma es sin clave, con la identidad del job, y solo vale la del workflow en `main`.
- **El CD abre una PR con los digests,** y fusionarla es aprobar el despliegue (ADR 0024 y 0028). Su CI espera a que el usuario pulse «Approve workflows to run». Volver atrás es revertirla.
- **`kind` y AKS corren las mismas imágenes,** del registro de GitHub (ADR 0027).
- **Producción** (ADR 0040): un escenario propio, `boutique-production`, con todas las medidas en uso: lo de D sin Chaos Mesh, la entrada pública con TLS (un Gateway de Istio, ADR 0026), el autoescalador y un circuit breaker para cada servicio. Sigue a `main` sola. Solo la hay si se pide ([una orden](argocd/README.md#production)), y la campaña se niega con ella.
- **El staging,** a mano y en una sesión (`staging.yaml`, ADR 0030 y 0039): B con las imágenes de esa PR, sus pruebas, y se borra.
- **Una vulnerabilidad crítica sin arreglo** pararía el CD: si pasa, se acepta con su motivo en un fichero.

## Tarea 11 — Pipeline de Infra 🔄

`infra.yaml`, a mano: `plan`, `create` y `destroy`, con Terraform tal cual (ADR 0039). Dos aprobaciones para crear y una para destruir. GitHub entra sin contraseña: Azure cree lo que firma un job del entorno `azure`, que solo admite `main` y pide aprobación. Esas dos reglas son de GitHub: si alguien las quita, Azure sigue abriendo. No puede decir que no queda nada: se mira con `az resource list`.

## Tarea 12 — Experimento 🔄

- **`campaign/campaign.py run <plan>`** hace la campaña entera, o lo que falte: despliega cada escenario desde cero, lanza `k6/run.sh`, lo borra, exporta de Prometheus y dice si vale (ADR 0036). `analysis/run.sh` saca el informe.
- **Los fallos,** `chaos/inject.py` (E2 y E2b) y `isolation/e3.py` (E3): los crean, apuntan cuándo y qué pasó, y los borran (ADR 0041).
- **Un commit por campaña.** Para AKS falta su plan: `sessions = [3, 2]`, la tasa y los escalones calibrados allí.
- Antes de medir en `kind` mucho rato, reiniciar su API server, que engorda con cada despliegue ([`kind/README.md`](kind/README.md)).

## Tarea 13 — Argo CD ✅

- **Las herramientas siguen a git solas; los escenarios, no** (ADR 0008): se levantan y se borran con `argocd/scenario.py`.
- **`Synced` y `Healthy` no dicen que la tienda funcione** (fallos 43 y 48): por eso existe `scenario.py check`.
- **La revisión se escribe en un solo sitio:** en git siempre `main`; en el clúster, la rama que se prueba o el tag de la campaña.
- **Quitar un escenario de la lista se llevaría su tienda** (fallo 46): el `ApplicationSet` no puede borrar.

## Tarea 14 — Observabilidad 🔄

- **Sin instrumentar el código:** todo sale del kubelet, los proxies, Cilium, Kyverno, `istiod` y k6.
- **Las consultas son *recording rules*** ([`observability/rules.yaml`](observability/rules.yaml)). Las tres métricas propias, que pidió el tutor: segundos hasta que un pod está listo (ADR 0002), periodos frenados por el límite (ADR 0003) y réplicas expulsadas (ADR 0004).
- **Prometheus solo guarda lo que algo lee.** Una consulta nueva necesita su métrica en las listas de `values/prometheus-values.yaml`, o sale vacía sin ningún error (fallo 33).
- Las reglas del API server no existen: en AKS son dos copias, y sus contadores saltan (fallo 59).

---

## Limitaciones a mencionar en la memoria

- **Cobro sin compensación:** `PlaceOrder` cobra y después envía. Si el envío falla, el cobro no se deshace (haría falta una *saga*; `paymentservice` no tiene reembolsos). Es el diseño original.
- **Latencia del mesh:** los proxies añaden latencia en los 4 escenarios por igual. No sesga las comparaciones, pero los valores absolutos la incluyen. En `kind`, a 20 páginas/s, la mediana de una página pasó de 11 a ~30 ms y la CPU de la tienda subió ~70 % (bloque del mesh); en AKS, con la variante A0 de E1.
- **Circuit breaker solo en llamadas síncronas:** con colas de mensajes la resiliencia sería otra (broker, reintentos del consumidor); queda como trabajo futuro, igual que la versión HTTP de la tienda.
- **Sin gestión de secretos:** la app no tiene secretos.
- **Redis es un SPOF** en los 4 escenarios (1 réplica, sin replicación).
- **Aislamiento blando:** namespaces con NetworkPolicy son multi-tenancy blanda, no aislamiento fuerte (nodos compartidos).
- **La identidad la da quien crea el pod:** un pod con la etiqueta y la cuenta de servicio de `cartservice` pasa la NetworkPolicy, `STRICT` y la `AuthorizationPolicy` y lee los carritos. Lo impiden RBAC (ningún servicio tiene token ni permiso para crear pods) y la confianza en quien despliega: el administrador, Argo CD e `istiod`, que puede crear Deployments en cualquier namespace para desplegar Gateways y firma los certificados.
- **La herramienta que provoca los fallos puede romperlo todo:** el controlador de Chaos Mesh puede borrar cualquier pod y leer cualquier Secret del clúster, y su agente es root en los nodos de la tienda. Solo se limita a los escenarios porque él mismo respeta una anotación. Es aceptable en un clúster que dura una sesión, no en uno de producción.
- **El job del staging entra en el clúster como administrador:** la identidad de GitHub lo es, para instalar Argo CD, y lo que lo limita es lo que dice el propio job, tres órdenes de `kubectl` sobre el staging, y la revisión de la PR que lo cambie. Una identidad más estrecha necesitaría un rol de Kubernetes con su número, que no puede ir en git (ADR 0030).
- **Quien puede hacer push a `main` manda en el clúster:** la cuenta de servicio de Argo CD puede todo, y los límites de sus proyectos los respeta él mismo. Frenan un error, no a una persona; lo que protege es quién puede escribir en el repositorio.
- **El aislamiento se prueba contra un destino y un recurso:** el intruso solo intenta llegar a `redis-cart` (las demás llamadas van por las mismas reglas, pero no se miden una a una), y el vecino solo disputa la CPU, no la memoria, el disco ni la red.
- **La carga y quien mide comparten máquina** en AKS (6 CPU en total): k6, Prometheus, Argo CD, Istio y Kyverno están en una, y la tienda en otras dos. Si les faltara CPU se vería, pero no es una máquina por papel. También están ahí las dos réplicas del DNS.
- **Lo que Microsoft gestiona no se elige:** el parche de Cilium, la imagen del sistema de las máquinas y lo que hay en el *control plane* pueden cambiar entre las dos sesiones de la campaña. Se apuntan en cada una, y la sesión es un bloque del análisis.
- **Sin OpenTelemetry ni trazas:** decisión de alcance para no alterar lo medido.
- **Un único clúster y un único proveedor:** los resultados dependen del hardware y del Cilium gestionado de AKS.

## Stretch y opcionales

- **SLOs y alertas** (el primero si sobra tiempo; 2-3 días): 1-2 SLOs (p. ej. compras completadas por el usuario testigo y p95), reglas de Alertmanager por *burn rate* y un runbook corto por alerta. E2 y E2b deberían dispararlas.
- Gestión de secretos con External Secrets Operator y Azure Key Vault (la app no tiene secretos: con uno de demostración).
- Operación del día a día: actualización de versión sin cortar el servicio (en AKS haría falta una máquina más de las que deja la cuenta) y copia y restauración con Velero.
- Argo Rollouts (despliegue canary con análisis de métricas), mejor después del TFM.
- Loki + Alloy; Tetragon.
- Mini-operador con Kubebuilder (un CRD que declare un escenario del experimento): el mejor ejercicio para entender controllers.
- Preparar CKA/CKAD/CKS (el temario encaja; el examen cuesta ~400 $, aparte del presupuesto de Azure).
- Postgres gestionado para `productcatalogservice` (solo demostrativo).

## Descartado (no reconsiderar sin motivo nuevo)

- Entornos efímeros por PR (el staging de la Tarea 10 cubre lo mismo) y clúster efímero por merge.
- Releases formales: basta con `git tag` al congelar el SHA de la campaña.
- Flux, o Flux además de Argo CD.
- El plan de Terraform comentado en cada PR (ADR 0018), checkov y tflint (Tarea 6).
- Copiar `src/` a un repo nuevo.
- Guardar el carrito en una base de datos: no hay cuentas de usuario, así que Redis con caducidad es el diseño correcto.
- Testcontainers para `cartservice` (lo cubren `cart-concurrent.js` y `redis-down.js`).
- Hubble L7, ACNS y OpenTelemetry. (El mesh también añade latencia, pero es objeto de estudio y está igual en los 4 escenarios; Hubble L7 solo observaría.)
- Mesh como tercer factor (2×2×2) o solo en C y D (ver sección 1). Linkerd (versiones estables de pago), el mesh de Cilium (en AKS gestionado no se configuran circuit breakers) y el add-on de Istio de AKS como primera opción (`kind` y AKS deben ser idénticos; queda de reserva, Tarea 4). Istio ambient: el add-on de AKS no lo soporta y sobre el Cilium gestionado exige ajustes que quizá no se puedan tocar.
- Tres proyectos (gRPC, HTTP y colas): se hace solo Online Boutique en gRPC. Si el tutor lo sigue pidiendo, se migra a HTTP después de la campaña y se repite (el pipeline de Experimento lo hace barato), lo que da una comparación de protocolos con la misma lógica de negocio.
- Workflow y Schedule de Chaos Mesh (su reloj empieza con el objeto, no con k6, y no comprueban que el fallo ocurra) y su dashboard.
- k6 Operator (basta un Job) y `vm.overcommit_memory` (sin `fork` no hace falta).
- ingress-nginx: retirado desde marzo de 2026; se usa Gateway API.
- Escalar a 0 los escenarios que no se miden, sincronización automática en los escenarios durante la campaña y `Replace=true` en Argo CD (ADR 0008).
- Kyverno con `failurePolicy: Ignore` (un Kyverno caído abriría B y D sin que nadie lo vea) y sus `ClusterPolicy` (desde la 1.20 no se aplican; se usan `ValidatingPolicy`).

## Verificación continua

- Tras cada fase, `e2e/run.sh` en verde y el overlay correspondiente desplegando los 10 servicios.
- Ningún workflow ni documento debe referenciar ficheros borrados.
