# TFM — Memoria de contexto y hoja de ruta

> Documento único de contexto para retomar el trabajo. Recoge las decisiones vigentes y su motivo, para no volver a discutirlas sin un motivo nuevo. El detalle histórico está en git.

## 0. Resumen del proyecto

**Título:** Evaluación de seguridad y resiliencia en orquestación de microservicios: un análisis experimental de rendimiento, aislamiento y recuperación ante fallos con Kubernetes.

**Objetivo personal: aprender Kubernetes a fondo.** El objetivo académico es el del título, y el experimento es el vehículo del aprendizaje: cada concepto se estudia, se rompe a propósito y se mide.

**Sistema bajo prueba:** fork de [Online Boutique de Google](https://github.com/GoogleCloudPlatform/microservices-demo): 10 microservicios en 5 lenguajes (el `loadgenerator` original se sustituye por k6).

**Stack:** Azure (AKS), Terraform, GitHub Actions (OIDC), Argo CD, Kubernetes + Cilium, Istio, `kind`, Kustomize, Kyverno, Chaos Mesh, Prometheus, Grafana, k6, Trivy, cosign.

**Restricciones:** 3 meses a dedicación casi completa y **100 € de Azure**. El 90 % del trabajo va en `kind` (gratis); Azure solo para validar la infraestructura y para la campaña de medida.

### Principios de trabajo

1. **Primero a mano, luego con herramientas:** cada concepto de Kubernetes se hace una vez con `kubectl` y YAML crudo antes de usar Kustomize, Kyverno o Argo CD.
2. **Aprender rompiendo:** cada tema acaba en un fallo provocado y diagnosticado (catálogo de fallos, Tarea 12).
3. **Cada tema se escribe:** una nota corta en `docs/notas/` (qué es, cómo falla, cómo se mide). Es la base de la memoria y material de portfolio.
4. **CI, CD y Terraform no se recortan.** Crecen en paralelo con cada fase de Kubernetes, no en un bloque aparte.
5. **Decisiones en ADRs** (`docs/adr/`), con el motivo.
6. **Commits sin coautoría:** cuando el usuario pide commit y push, se hacen sin la línea `Co-Authored-By` ni ninguna otra atribución, sin que haga falta recordarlo.

---

## 1. Diseño experimental

### Factores (diseño 2×2)

| | Resiliencia OFF | Resiliencia ON |
|---|---|---|
| **Seguridad OFF** | **A** base | **C** resiliencia |
| **Seguridad ON** | **B** seguridad | **D** ambas |

Cada factor es un *component* de Kustomize; cada escenario, un overlay con su namespace (`boutique-a`, `-b`, `-c`, `-d`).

- **Service mesh (Istio) en los 4 escenarios** (petición del tutor): los 4 pagan el mismo coste de proxies y lo que cambia es su configuración según el factor. Si estuviera solo en C y D, su latencia se confundiría con el efecto de la resiliencia; como tercer factor (2×2×2) duplicaría la campaña. Configuración común (decidida en el bloque del mesh de la Tarea 4): **reintentos desactivados explícitamente** para todo el mesh, también los del proxy del servidor hacia su app (Istio reintenta 2 veces por defecto: con ellos, una réplica que rechazaba no costó al usuario ni un error, pero la mediana pasó de 30 a ~76 ms; fallo 19); reparto por petición (con gRPC, sin mesh, `frontend` mantiene una sola conexión HTTP/2 por servicio y puede mandarlo todo a una réplica; con el mesh, 50/50, fallo 14); y **plazos del proxy por debajo de `REQUEST_TIMEOUT`**: 1 s para abrir una conexión, en todo el mesh, y 1 s por llamada al servicio objetivo (fallo 20).
- **Seguridad:** Pod Security Admission `restricted`; NetworkPolicy con deny-all más reglas permitidas; requests y limits por servicio, `ResourceQuota` y `LimitRange`; `seccompProfile: RuntimeDefault`; `automountServiceAccountToken: false`; Kyverno limitado a los namespaces con seguridad ON (etiqueta `security=on`, en el propio webhook: A y C no lo pagan), con tres políticas `Deny` (requests y limits, imágenes por digest, sin token) y `verifyImages`, todas con `failurePolicy: Fail` (bloque de seguridad de la Tarea 4); mTLS `STRICT` y `AuthorizationPolicy` por identidad del mesh (la NetworkPolicy aísla por IP y puerto; esta, por identidad del servicio). El cifrado no es lo que distingue los escenarios: Istio cifra por defecto el tráfico entre pods del mesh en los 4 (modo `PERMISSIVE`); `STRICT` añade rechazar el texto plano de quien no está en el mesh. **Decidido en el bloque del mesh con seguridad de la Tarea 4:** `STRICT` con un `PeerAuthentication` en el namespace (en `istio-system` alcanzaría también a A y C); `AuthorizationPolicy` que no deja entrar nada por defecto y abre cada servicio a sus llamantes, el mismo grafo que la NetworkPolicy, por la forma corta de su cuenta de servicio (`serviceAccounts: [frontend]`, la del namespace de la regla: el mismo fichero vale en cada overlay, y con la identidad completa una regla copiada de otro escenario da 403, fallo 24); `frontend`, a cualquier identidad del mesh, como su NetworkPolicy a cualquiera. Ninguna `DestinationRule` fija `tls` (con `STRICT` corta el servicio; sin él, quita el cifrado sin que nadie lo vea; fallo 23).
- **Resiliencia:** 2 réplicas por servicio sin estado (`redis-cart` se queda en 1: con 2 se partirían los carritos); PDB `minAvailable: 1`, solo donde hay 2 réplicas (sobre una sola bloquea para siempre el `drain` de su nodo; no actúa en E2, porque un kill no es un desalojo); `topologySpreadConstraints` por nodo, `maxSkew: 1` y `DoNotSchedule`, con `matchLabelKeys: [pod-template-hash]` y `nodeTaintsPolicy: Honor` (sin lo primero los rollouts acaban desequilibrados; sin lo segundo el control plane cuenta como un nodo vacío y en `kind` se atascan), no anti-afinidad obligatoria (atasca todo rollout con tantas réplicas como nodos) ni reparto por zona (`kind` no tiene zonas); probes revisadas (`startupProbe` cada segundo en los 10 servicios, en lugar de `initialDelaySeconds`, Tarea 9); pausa `preStop` (con 5 s, cero errores en rollouts, borrados y `drain` con 2 réplicas, medido en la Tarea 4; el `terminationGracePeriodSeconds` es el de 30 s por defecto en los 4 escenarios); **circuit breaker** del mesh (`DestinationRule` con `outlierDetection` y `connectionPool`; decidido en el bloque del mesh: expulsión tras 5 fallos seguidos, 30 s la primera vez, nunca más de la mitad de las réplicas, revisión cada segundo; el tope de peticiones abiertas, provisional en 100, se fija con la tasa de la campaña). Kubernetes solo saca un pod del tráfico cuando falla su readiness probe; el circuit breaker expulsa la réplica que da errores en peticiones reales aunque siga `Ready` (*fallo gris*).
- **En A y C la app va sin requests ni limits.** El pod ya no es BestEffort, porque el sidecar lleva sus propios recursos: se fijan iguales en los 4 escenarios, así que no distinguen un factor de otro; lo que importa para H3 es que el contenedor de la app no tenga límite. La base no los lleva: están en el componente de seguridad, con sus valores por servicio (Tarea 8). Cada Deployment lleva los suyos, porque Kyverno revisa la plantilla y el `LimitRange` solo rellena pods: un servicio olvidado no recibe los valores por defecto, se rechaza (fallo 29; los de por defecto le bastaron a `adservice` a 20 y 50 páginas/s, con poco margen). Sin eso, el experimento de contención de recursos no tiene sentido.
- **Mismo SHA de imagen en los 4 escenarios** durante todo el experimento.
- **El `ResourceQuota` es idéntico en B y D**, dimensionado para 2 réplicas y con los proxies del mesh incluidos (cuentan dentro de la quota: calculada sin ellos, solo entraron 3 de los 11 pods con proxy, fallo 21; con el límite de 1 CPU por proxy, los proxies son la mayor parte de su límite de CPU). **Con hueco para un pod de más por Deployment:** con la quota justa, un rollout no avanza (no puede crear el pod nuevo antes de quitar el viejo) y el sustituto de un pod borrado espera a que el viejo termine, pausa `preStop` incluida: listo a los 6,3 s en vez de 1,2 s, y con 1 réplica vuelve el 503 que la pausa evitaba (bloque de recursos de la Tarea 4). Sin ese hueco, la quota alargaría el MTTR de D por cómo se dimensionó, no por la seguridad (H4b).

### Hipótesis

- **H1:** la seguridad (red, mTLS `STRICT`, limits y quotas, admisión) no degrada de forma relevante latencia (p95) ni consumo. Se contrasta con un test de equivalencia (TOST, con el margen fijado antes de medir, p. ej. ±10 % del p95) o tamaño del efecto con IC; un resultado nulo es válido. Los limits de CPU pueden provocar *throttling*: si H1 se rechaza, también es un resultado. En `kind`, a 20 páginas/s y sin los límites de las apps, `STRICT` y las `AuthorizationPolicy` no movieron la mediana (30-31 ms), las páginas más lentas (37-40,5 ms) ni la CPU (bloque del mesh con seguridad): lo que H1 encuentre entre A y B no vendrá de la seguridad del mesh.
- **H2:** la seguridad bloquea el 100 % del movimiento lateral (un pod no autorizado llega a `redis-cart` en A y C, no en B y D). Medido capa a capa (bloque del mesh con seguridad): la NetworkPolicy frena a cualquier intruso; la `AuthorizationPolicy`, también (sin proxy no tiene identidad); `STRICT`, solo al que no lleva proxy. Cada capa sigue frenándolo si se quita otra. Un pod con la etiqueta y la cuenta de servicio de `cartservice` pasa las tres: la frontera es quién puede crear pods en el namespace (RBAC), y va a limitaciones.
- **H3:** limits y quotas mitigan la interferencia por contención de recursos (*noisy neighbor*): la degradación del p95 del usuario testigo es mucho menor en B y D que en A y C.
- **H4:** (a) la resiliencia reduce el MTTR y los errores durante el fallo; (b) el efecto de la seguridad sobre el MTTR **se mide, no se da por nulo** (los webhooks de admisión y `verifyImages` añaden latencia al recrear pods; en `kind`, sin `verifyImages`, ~10-15 ms al crear el pod, sobre todo la quota: se mide con las métricas del API server, porque las condiciones del pod van por segundos; bloque de seguridad de la Tarea 4; con el mesh, la inyección del proxy suma ~20 ms al crear cada pod en los 4 escenarios y la seguridad ~20 ms más en B, frente a 3-4,5 s hasta que el pod está listo, bloque del mesh con seguridad); (c) el circuit breaker reduce los errores durante un fallo gris (E2b, C frente a C′).

### Experimentos

- **E1, rendimiento:** carga escalonada sin fallos. **Variante A0** (A sin mesh, solo en E1): como el mesh está en los 4, sin ella no se sabe cuánto cuesta el propio mesh, y es lo primero que preguntará el tribunal.
- **E2, fallo:** `PodChaos` con kill inmediato (`grace-period=0`) sobre un servicio **sin estado y en el camino caliente** mientras corre el usuario testigo. **Decidido en el bloque de resiliencia de la Tarea 4:** `pod-kill` (no `container-kill`) sobre `productcatalogservice` (no `currencyservice`); los motivos, en el punto de E2 de la Tarea 4. Sin mesh, matar al azar una de 2 réplicas parte las ejecuciones en dos (`frontend` usa solo una; fallo 14); con el mesh, cada réplica lleva la mitad de las peticiones (3464 y 3449 en un minuto, bloque del mesh), así que da igual cuál se mate. `redis-cart` no sirve de objetivo (SPOF en todos los escenarios): queda como fallo cualitativo aparte.
- **E2b, fallo gris:** se degrada **una sola** réplica del mismo servicio objetivo sin que deje de estar `Ready` (`NetworkChaos` de Chaos Mesh sobre ese pod, **limitado al tráfico de sus llamantes**: si también afecta a las probes del kubelet, el pod deja de estar `Ready` y ya no es un fallo gris). **El fallo tiene que ser uno que Envoy cuente como error** (conexión rechazada o cortada, p. ej. partición o pérdida alta), no solo un retraso: si la petición la corta el plazo de `frontend`, Envoy ve una cancelación del cliente y puede no contarla para expulsar la réplica. Se verifica en el piloto que la expulsión ocurre. **Un paquete descartado no es un rechazo:** con una NetworkPolicy que cerraba la réplica (bloque de red de la Tarea 4), `frontend` esperó hasta su plazo (504 a los 5 s) y la conexión no se cortó hasta los ~25 s; con carga (bloque de resiliencia, fallo 15), no se cortó en 15,6 min, hasta que el TCP de `frontend` se rindió, mientras que la misma réplica rechazando la conexión costó 1 s. Envoy solo cuenta un descarte si se rinde antes que `frontend`: **decidido en el bloque del mesh**, `connectTimeout` de 1 s en todo el mesh y un plazo de 1 s por llamada al servicio objetivo (`VirtualService`), iguales en los 4 (fallo 20). Con ellos, en 90 s de fallo gris con carga, el circuit breaker dejó en 19-21 páginas fallidas la réplica que rechaza (1322 sin él) y en 30 la que descarta (466 sin él, y 68 más al acabar): H4c se ve con claridad en `kind`. Queda comprobar en el piloto si la partición de Chaos Mesh rechaza o descarta; con esos plazos, se expulsa igual. Sin circuit breaker, parte de las peticiones siguen yendo a la réplica mala; con él, se expulsa. E2 mide la recuperación de Kubernetes; E2b, la del mesh. **Variante obligatoria C′** (C sin circuit breaker, solo en E2b): sin ella, H4c no se puede contrastar, porque A y B frente a C y D también difieren en el número de réplicas. H4c se contrasta con C frente a C′; A, B y D se miden igual para el análisis del factorial.
- **E3, aislamiento:** (i) pod no autorizado que intenta llegar a `redis-cart`; (ii) pod `stress-ng` colocado en el mismo nodo que la víctima. El manifiesto es idéntico en los 4 escenarios; los límites los pone el `LimitRange` donde exista. **El vecino tiene que pedir CPU (`requests`) en los 4:** sin ellas es BestEffort y el kernel ya protege a la víctima por peso, haya límites o no (en `kind`, un vecino BestEffort usó 7,9 CPU y el usuario no lo notó; pidiendo 4 CPU sin límite, p50 de 10 a ~65 ms y p95 de ~20 a ~120 ms; con límite de 4, p50 normal; bloque de recursos de la Tarea 4). Y el `LimitRange` de B y D tiene que admitir esa petición: si su límite por defecto queda por debajo, rechaza el pod. Decidir en la Tarea 12 cuánto pide y qué límite le pone el `LimitRange`. Sus imágenes salen de ACR firmadas y el manifiesto cumple PSA `restricted` y las políticas de Kyverno (imagen por digest, sin token; los recursos que no ponga, los pone el `LimitRange` antes de que Kyverno mire), para que en B y D no los frene la admisión y se mida solo la red o los límites. Medido con el intruso (bloque de seguridad): entra en B con los valores del `LimitRange` y solo lo para la NetworkPolicy.

### Metodología

- **Carga:** k6 con `constant-arrival-rate` (no VUs fijos: con VUs fijos, cuando el sistema cae la latencia se subestima, *coordinated omission*), calibrada al ~60 % de la saturación del escenario A y con la misma tasa en los 4. La saturación se calibra en AKS, no en `kind`.
- **Repeticiones:** N = 5 por escenario y experimento (3 + 2 entre las dos sesiones), con calentamiento y duración fija; orden alterno; se redespliega el namespace entre ejecuciones (resetea Redis).
- **Análisis:** efectos principales de cada factor y su interacción con un ANOVA de rangos alineados (ART, no paramétrico), con la sesión como bloque; comparaciones por pares con Mann-Whitney, con corrección de Holm por comparaciones múltiples; medianas e IC. Con N = 5 la potencia es baja: se informa siempre del tamaño del efecto con su IC, y un TOST no concluyente no se presenta como equivalencia. En un notebook de Python.
- **Bloqueo por sesión:** las dos sesiones de campaña repiten **los 4 escenarios** cada una (las VMs cambian de un día a otro; si no, sesión y escenario se confunden).
- **MTTR doble:** hasta pod `Ready` (kube-state-metrics) y hasta que el éxito del usuario testigo vuelve a la línea base (k6).
- **Autoescalado fuera del factorial:** nodos fijos y Cluster Autoscaler apagado durante la campaña; el HPA es una demo aparte.
- **Sin interferencia de medida:** node pools separados (`sistema`: Argo CD, Prometheus, Grafana, Chaos Mesh; `carga`: k6; `app`: el sistema bajo prueba, con taints) y los otros 3 namespaces escalados a 0 mientras se mide uno.
- **Fijado antes de medir e igual en los 4:** `REQUEST_TIMEOUT`; `MAX_WORKERS` de los servicios Python; llamadas en paralelo por producto (máx. 10, `errgroup`); sin reintentos automáticos, tampoco en el mesh (ocultarían fallos inyectados); plazos del proxy (1 s para conectar, 1 s por llamada al servicio objetivo); parámetros del circuit breaker; servicio objetivo; tipo de fallo (kill inmediato, ver E2; un `delete` normal sería otro experimento, porque con el apagado ordenado el pod termina antes sus peticiones en curso).
- **k6 corre dentro del clúster**, en su propio namespace y en el pool `carga`, con recursos fijos e iguales para los 4 escenarios (dentro de B o D le aplicarían el `LimitRange` y la quota). Ataca al `ClusterIP` de `frontend` (`frontend.<namespace>.svc.cluster.local`), nunca por la entrada pública (añadiría latencia del Gateway, DNS y TLS); las NetworkPolicy de B y D admiten su tráfico. **El namespace de k6 entra en el mesh** (con sidecar, igual en los 4): si no, con mTLS `STRICT` en B y D sus peticiones en texto plano se rechazarían. Lo mismo aplica al Job de `e2e/` y al Gateway, que llegan a `frontend` desde fuera de su namespace.
- **Imágenes ya descargadas** en los nodos de `app` antes de medir, incluidas las del mesh (p. ej. con un DaemonSet de *pre-pull*), para que el MTTR no incluya la descarga.

---

## 2. Estado actual y calendario

- ✅ **Tareas 1-3:** fork limpio, los 10 microservicios puestos a punto en local y tests de punta a punta en `e2e/` (falta engancharlos al CI). Detalle en la sección 3. Código de servicios **congelado**: no se añade nada nuevo.
- ✅ **Tarea 4:** hecha. Clúster `kind` con Cilium (`kind/`) y la tienda desplegada a mano con YAML crudo (`kubernetes-manifests/`) e imágenes propias, con el Job de `e2e/` en verde dentro del clúster; bloque de workloads, probes y ciclo de vida (nota `docs/notas/workloads.md`, fallos 1-4 de `docs/fault-catalog.md`, vigilante `kind/watch/`); bloque de recursos y QoS (nota `docs/notas/resources.md`, fallos 5-8, pods de laboratorio `kind/lab/`, carga `kind/load/` y latencia en el vigilante); bloque de scheduling (nota `docs/notas/scheduling.md`, fallos 9-11, parches y PDB de laboratorio en `kind/lab/`; puntuaciones del scheduler, pools, `drain` y nodo congelado en `kind/README.md`); bloque de red (nota `docs/notas/network.md`, fallos 12-13, NetworkPolicies, Service headless, intruso y fallo gris de laboratorio en `kind/lab/`; conexiones de un pod, DNS caído y diagnóstico de lo que bloquea una política en `kind/README.md`; `up.sh` reparte las réplicas de CoreDNS); bloque de resiliencia sin mesh (nota `docs/notas/resilience.md`, fallos 14-15; factor resiliencia a mano, `startupProbe` y reparto para cualquier servicio en `kind/lab/`; rechazo de los llamantes de una réplica y pod congelado en `kind/README.md`); bloque de seguridad sin mesh (nota `docs/notas/security.md`, fallos 16-18; token de un pod, Role demasiado amplio, factor seguridad a mano, quota de la tienda y políticas de Kyverno en `kind/lab/`; RBAC, PSA, Kyverno y su instalación en `kind/README.md`); bloque del mesh sin seguridad (nota `docs/notas/mesh.md`, fallos 19-20; Istio 1.32 por Helm con `istio-cni` y sidecars nativos, `kind/istiod-values.yaml`; circuit breaker y plazo por llamada en `kind/lab/`; instalación, lo que ve el proxy y sus contadores en `kind/README.md`); bloque del mesh con seguridad (nota `docs/notas/mesh-security.md`, fallos 21-24; mTLS `STRICT`, reglas de quién llama a quién por identidad, intruso sin proxy e impostor en `kind/lab/`; el proxy pasa la admisión de B y D con imagen por digest y límites en `kind/istiod-values.yaml`, y la quota y las NetworkPolicies de la tienda cuentan con él; cómo se monta y se prueba en `kind/README.md`); y la validación de los 4 escenarios y las variantes A0 y C′ en `kind`, en la segunda rama de la Tarea 8 (nota `docs/notas/scenarios.md`). Los ficheros de laboratorio que eran objetos completos de un factor (NetworkPolicies, quota, mTLS, reglas por identidad, PDB, circuit breaker y plazo del catálogo) están ahora en `kustomize/components/`, su única copia.
- 🔄 **Tarea 8:** casi hecha. Hecho: la base común de los 4 escenarios con Kustomize (`kustomize/base`, nota `docs/notas/kustomize.md`, fallos 25-27, laboratorios en `kind/lab/kustomize/`), lo heredado de Google en `kustomize/` reducido a `non-public-frontend`, y decidido no tocar el límite de streams gRPC (fallo 5); y los escenarios: componentes `mesh`, `security` y `resilience`, overlays A-D, A0 y C′, cada uno en el namespace que crea, la comprobación del render en `kustomize-build-ci` y su validación en `kind` (nota `docs/notas/scenarios.md`, fallos 28-31). Queda dimensionar requests, limits y quota con la tasa de la campaña (calibrada en AKS). Siguiente: Prometheus y Grafana en `kind`, con el clúster recreado con pools.
- ⏳ **Tareas 5-7 y 9-14:** diseñadas, sin implementar.
- **Ramas:** una por bloque de trabajo (una tarea corta, o un tema de una larga como la 4: clúster, workloads, recursos…), para que cada PR sea pequeña y `main` avance cada pocos días. Se crea desde `main` y se fusiona por PR con *merge commit* (sin squash, para conservar sus commits); `main` no recibe commits directos.
- **Orden (decidido):** todo lo que no cuesta dinero primero: CI, Terraform sin `apply` (`fmt`, `validate`, `plan` y escáneres) y **todo lo que se puede hacer en `kind`**, también la plataforma y el piloto: Prometheus y Grafana, Argo CD, Chaos Mesh, los scripts de k6, `verifyImages` con un registro local y el piloto completo, con el fallo gris (E2b) y C′ (C sin circuit breaker). El primer `terraform apply` es la sesión de Azure 1, en la semana 8, detrás del piloto; antes solo se crean, con `az`, el almacenamiento del estado y la identidad OIDC (Tarea 5). **Riesgo aceptado:** que el mesh funciona sobre el Cilium gestionado de AKS no se sabe hasta esa sesión; si no funciona, la instalación de Istio se rehace tarde (el add-on de AKS en lugar de Helm, Tarea 4), con el piloto ya hecho.

| Sem. | Kubernetes y experimento | CI / CD / Terraform en paralelo |
|---|---|---|
| 1 | Hipótesis y ADRs, repaso del modelo, `kind` multinodo con Cilium. Visto bueno del tutor | Auditar el CI heredado y diseñar el nuevo. Terraform: estructura de módulos y bootstrap (estado e identidad OIDC) |
| 2 | Workloads, probes y ciclo de vida a mano. Overlay A | CI track A (tests, cobertura, linters) en matriz |
| 3 | Recursos, QoS, throttling, OOM. Overlay B | CI track A completo (caché de BuildKit, `go test -race`) |
| 4 | Scheduling, PDB, `drain`. Factor resiliencia (C y D). Reproducir sin mesh la réplica desequilibrada de gRPC y el fallo gris | CI track B (Trivy, `govulncheck`, e2e, `kustomize` + `kube-linter`, `actionlint`) |
| 5 | Red: CoreDNS, NetworkPolicy, Cilium. Istio (sidecar) en `kind` con Cilium configurado como AKS, circuit breaker | Terraform: VNet, AKS con 3 pools, ACR, OIDC. `fmt`, `validate`, `plan`, tflint, checkov, `trivy config` |
| 6 | Seguridad: RBAC, PSA, Kyverno, mTLS `STRICT` y `AuthorizationPolicy`. Prometheus y Grafana en `kind` | Pipeline de Infra: levantar y destruir el entorno bajo demanda |
| 7 | Argo CD con `ApplicationSet` de 4 apps; Chaos Mesh, scripts de k6, piloto en `kind` (E2b y C′ incluidos); métricas personalizadas cerradas; `verifyImages` en `kind` (registro local) | Tramo GitOps del CD en `kind` (Argo CD tira de git; los runners de GitHub no llegan a un `kind` local). Pipeline de CD hasta donde no necesita Azure: build, tag por SHA, Trivy |
| 8 | **Sesión de Azure 1** (detrás del piloto): apply, comprobar métricas de Cilium, el mesh sobre el Cilium de AKS y la observabilidad, smoke, destroy | Pipeline de CD con ACR: push, `cosign` y SBOM, gate manual |
| 9 | **Sesión de Azure 2:** CD de extremo a extremo, Gateway API + cert-manager + TLS, calibración de carga en AKS | Pipeline de Experimento (`workflow_dispatch`) |
| 10 | **Campaña en AKS** (sesión 1 de 2: los 4 escenarios) | El pipeline de Experimento la ejecuta |
| 11 | **Campaña** (sesión 2 de 2), estadística y gráficas | Documentación de pipelines |
| 12 | Memoria final, README, ADRs, portfolio | Buffer |

El catálogo de fallos (Tarea 12) se construye de forma incremental en las semanas 2-6. La memoria lleva un borrador casi completo antes de la semana 11.

**Si el tiempo aprieta, cede en este orden** (nunca CI, CD ni Terraform, ni el circuit breaker, que pidió el tutor): N de 5 a 3 → catálogo de fallos solo cualitativo → `AuthorizationPolicy` (la seguridad de red queda en NetworkPolicy + mTLS `STRICT`) → factorial 2×2 reducido a A vs D (con D′, D sin circuit breaker, en lugar de C′ en E2b) → variante A0 → mini-operador y certificaciones (opcionales).

**Semanas 4-6 son las más cargadas** (resiliencia, red, seguridad, mesh y Terraform a la vez). Si al cerrar la semana 6 Istio no funciona en `kind`, se aplica ya el orden de recorte de arriba y no se retrasa la sesión de Azure 1.

**Plan B de Azure:** si se acaba el presupuesto, la campaña se repite en `kind` y se documenta como limitación.

### Presupuesto (≈ 4 VMs `D2s_v5`, ~0,4 $/h; confirmar con la calculadora de Azure)

Los proxies del mesh no exigen, en principio, un nodo más en `app` (medido en `kind`, bloque del mesh): ~35 MiB cada uno (~0,75 GiB los 21 de D) y, a 20 páginas/s, ~0,5 CPU entre los 11, tanto como la tienda. Lo que no cabría son sus reservas por defecto: con 100m por proxy, D reservaría 4,6 CPU frente a ~3,8 de dos `D2s_v5`; con las de 20m, 2,9. Se confirma en el piloto con la tasa de la campaña y los requests de la Tarea 8; si hiciera falta, ~5-8 € más, a cargo del margen.

| Concepto | Estimación |
|---|---|
| Sesiones de desarrollo en AKS (~50 h) | ~20 € |
| Campaña (~40 h) | ~15 € |
| ACR Basic, Blob de estado, IP, discos | ~20 € |
| Margen | ~45 € |

Un clúster 24/7 serían ~280 $/mes: **se destruye entre sesiones** (`terraform destroy`; un clúster parado sigue cobrando discos e IP). Se conservan solo el estado de Terraform y ACR. Alertas de presupuesto al 50 % y 80 % definidas en Terraform. Máximo una sesión de Azure por semana.

---

## 3. Sistema bajo prueba (Tareas 1-3, hecho)

Se modifica el fork en vez de copiar `src/` a un repo nuevo: los manifiestos y `kustomize/` ya existen y el historial de git es evidencia citable del proceso. Todo lo exclusivo de Google Cloud se eliminó. **`helm-chart/`, `terraform/` (GCP) y `src/loadgenerator/` (Locust) siguen solo como referencia y se borran antes de publicar el repo**, con lo que dependa de ellos: Locust cuando exista el script de k6 (sus manifiestos ya salieron de `kustomize/`, Tarea 8); el Terraform de GCP se sustituye en `terraform/` por el de Azure; `helm-chart/` junto con `helm-chart-ci.yaml` y sus referencias en los otros workflows.

### Qué se hizo en cada servicio

Lo mismo en los 10, con un patrón común por stack:

- **README** con todos los comandos y la misma estructura: ejecución en producción y en desarrollo, petición de prueba, configuración, tests, cobertura, linter, formato, dependencias, código generado y escaneo de vulnerabilidades.
- **Refactor:** código muerto, dependencias sin uso y warnings evitables (los que dependen del código y de las prácticas) eliminados; bugs menores corregidos (p. ej. la carrera de datos de `productcatalogservice`).
- **Tests unitarios** donde quedaba lógica que tenía sentido probar, todos en verde, y **tests de punta a punta** con k6 reutilizables en Kubernetes (ver abajo).
- **Linter sin advertencias**, salvo un hallazgo intencionado y documentado en el README (ver abajo), y **código formateado**.
- **Dependencias e imágenes** actualizadas a su última versión, sin advertencias salvo las inevitables.
- **Dockerfile de producción** rehecho y endurecido; **`Dockerfile.dev`** multietapa y un `.dockerignore` por cada Dockerfile.
- **Entorno de desarrollo:** `compose.yaml` con hot-reload y healthchecks, y devcontainer de VS Code con git, bash y las extensiones de cada lenguaje (tests, cobertura, linter y formato iguales que en el CI).
- **Trivy limpio** en las 10 imágenes.

### Reglas para cualquier cambio en un servicio

1. Compila, arranca y pasa sus tests.
2. Sin código específico de GCP ni OpenTelemetry (no hay Collector; la observabilidad es la de la Tarea 14).
3. Sin código muerto: funciones sin uso, ramas inalcanzables, variables de entorno que nadie lee.
4. **Tests solo de lógica real y alcanzable sin red**, con fakes en memoria. Lo que exige abrir un puerto queda sin cubrir a propósito. Las pruebas con los servicios reales van en `e2e/`.
5. Código generado (`genproto/`, `demo_pb2*.py`, `obj/`, `build/generated`) fuera del linter y de la cobertura. Nunca se tocan las cabeceras de licencia.
6. **Dockerfile de producción:** base fijada por digest y con la versión de Alpine en la etiqueta (`-alpine3.24`), la misma en el builder y en la final (Node copia su binario de una a otra); imagen final mínima y **sin gestor de paquetes** (`apk del apk-tools` tras el `apk upgrade`); dependencias verificadas por hash (`go.sum`, `package-lock.json`, `requirements.txt` con `--require-hashes --only-binary=:all:`); usuario numérico no-root (`65532` en distroless, `1000` en Alpine); `HEALTHCHECK NONE` (la salud la comprueban las probes); ningún `COPY` con `--chown` en el stage final.
7. **`Dockerfile.dev` multietapa**, con las mismas etapas en los 10 servicios: `test`, `coverage`, `lint`, `format`, `format-check`, `dependencies`, `codegen` y, en Go, `vulncheck` (`cartservice` no tiene `format-check` ni `codegen`). Se ejecutan con `docker build -f Dockerfile.dev --target <etapa> .` y lo generado sale con `--output type=local,dest=.`. La última etapa, `dev`, es el hot-reload de Compose. **El CI usa estas mismas etapas**; nada de `setup-<lenguaje>`. Mismas bases y digests que producción; también las imágenes de herramientas (`COPY --from=<imagen>`) fijadas por digest.

### Herramientas y umbrales de cobertura (los usa el CI)

| Servicio | Lenguaje | Tests | Linter | Umbral |
|---|---|---|---|---|
| `productcatalogservice` | Go | `go test` | golangci-lint | 50 % |
| `shippingservice` | Go | `go test` | golangci-lint | 50 % |
| `checkoutservice` | Go | `go test` | golangci-lint | 70 % |
| `frontend` | Go | `go test` | golangci-lint | 70 % |
| `paymentservice` | Node | Jest | ESLint + Prettier | 70 % |
| `currencyservice` | Node | Jest | ESLint + Prettier | 70 % |
| `emailservice` | Python | pytest | ruff | 70 % |
| `recommendationservice` | Python | pytest | ruff | 70 % |
| `adservice` | Java | JUnit + JaCoCo | Checkstyle + google-java-format | 50 % |
| `cartservice` | C# | xunit v3 + Coverlet | `dotnet format` | 70 % |

Los umbrales por debajo del 70 % son de servicios donde casi todo lo no cubierto es arranque del servidor; se prefiere bajar el umbral a excluir código propio del cómputo.

**Hallazgo intencionado del linter:** cada servicio deja a propósito **un único** hallazgo (una expresión booleana redundante; en C#, espacios de más), para demostrar que el linter funciona en CI. No corregirlo. El apartado de linter del README de cada servicio lo explica y dice que no bloquea el CI.

| Stack | Regla | Dónde |
|---|---|---|
| Go | `S1002` | lectura de `PORT` en `main()` (`server.go` en productcatalog, `main.go` en el resto) |
| Java | `SimplifyBooleanExpression` | `blockUntilShutdown()` |
| Node | `no-extra-boolean-cast` | `charge.js` (payment), guard `require.main` (currency) |
| Python | `SIM210` | `add_fields()` de `logger.py` (email), `start()` (recommendation) |
| C# | `WHITESPACE` | `RequireUserId(...)` de `EmptyCart` |

### Decisiones de comportamiento que afectan al experimento

- **Puertos** (iguales en desarrollo y producción): `frontend` 8082, `paymentservice` 50052, `recommendationservice` 8081, `shippingservice` 50051, `emailservice` 8080.
- **Errores gRPC**, iguales en todos los servicios: petición inválida → `InvalidArgument`; estado del sistema (carrito vacío) → `FailedPrecondition`; dependencia caída o saturada → `Unavailable`; otro fallo → `Internal`. Excepciones: `NotFound` en `productcatalogservice` y `DeadlineExceeded`/`Canceled` en `checkoutservice` solo cuando vence o se cancela el contexto del llamante. El código de una dependencia nunca se reenvía y nunca viaja una traza al cliente. `frontend` traduce a HTTP con la tabla de `google/rpc/code.proto`; en un 5xx muestra un mensaje genérico y el *request ID*.
- **Plazos:** `frontend` corta cada petición a `REQUEST_TIMEOUT` (por defecto `5s`) y el plazo se propaga por toda la cadena. Sin reintentos automáticos en ningún cliente ni en el mesh.
- **Apagado ordenado con SIGTERM** en los 10 servicios: dejan de aceptar peticiones, el health check pasa a `NOT_SERVING`, terminan las peticiones en curso en 10 s (por debajo de los 30 s de Kubernetes) y cortan el resto.
- **Logs:** JSON con `timestamp`, `severity` y `message`; `LOG_LEVEL` = `debug`, `info`, `warn` o `error`. **Nunca** en los logs: número de tarjeta, CVV, email ni ID de sesión (hay tests de regresión).
- **`cartservice` / Redis:** cada carrito es un hash `cart:<usuario>`; `HINCRBY` + `EXPIRE` de 48 h en una transacción (atómico con varias réplicas). Con Redis caído falla al instante (`FailFast`). Su health check no depende de Redis, para que un Redis caído no reinicie todos los pods. Sin `REDIS_ADDR` usa un almacén en memoria. Redis sin contraseña a propósito: limitar quién llega a él es el eje de la NetworkPolicy.
- **`frontend` (expuesto a internet):** CSP estricta, cabeceras de seguridad, CSRF con `http.NewCrossOriginProtection()` (k6 y curl pasan), cookies `HttpOnly`/`SameSite=Lax`/`Path=/` (`Secure` y HSTS cuando haya TLS, Tarea 10), timeouts del servidor y límite de 64 KiB al cuerpo.

### Tests de punta a punta (`e2e/`)

Falta engancharlos al CI (Tarea 6).

Una sola batería que entra por HTTP en `frontend` y prueba los contratos entre servicios (copias del `.proto`, traducción de errores, propagación del plazo). Escrita en k6 porque el mismo código sirve como smoke test del staging (Tarea 10) y como base de los recorridos y del usuario testigo (Tarea 12): `lib/shop.js` tiene una función por página o formulario.

| Script | Qué comprueba |
|---|---|
| `smoke.js` | Todas las páginas y formularios, errores incluidos (404, 422, 400, 403 CSRF), cabeceras de seguridad, cookie de sesión. |
| `cart-concurrent.js` | 50 usuarios con la misma sesión añaden 1 unidad a la vez y el carrito acaba con 50 (atomicidad en Redis). |
| `payment-hung.js` | `paymentservice` en pausa: 504 al agotarse el plazo de 5 s, sin detalles internos, carrito conservado. |
| `redis-down.js` | `redis-cart` parado: 503 al instante, sin detalles internos. |

`e2e/compose.yaml` usa las imágenes de producción con el endurecimiento de Kubernetes, y `run.sh` construye, levanta y ejecuta los cuatro scripts (`KEEP=1` deja la tienda en marcha). **En Kubernetes** (`e2e/kustomization.yaml`): un Job con k6 que ejecuta `smoke.js` y `cart-concurrent.js` contra el `Service` `frontend` de su namespace, con su propia `NetworkPolicy` (salida solo a `frontend:8082` y DNS) para funcionar con el deny-all, y `securityContext` restringido. `trivy config` del Job solo marca `KSV-0110` (no fija namespace, a propósito) y `KSV-0125` (k6 viene de Docker Hub; se resuelve sirviéndolo desde ACR en la Tarea 10).

### Escaneo de vulnerabilidades

`trivy image --scanners vuln,secret --image-config-scanners misconfig` sobre las 10 imágenes (hoy: 0 vulnerabilidades, 0 secretos, 0 *misconfigurations*), más `govulncheck` en los 4 servicios Go. Versiones fijadas: Trivy `0.76.2`, k6 `2.3.0`, `redis:8.10.2-alpine` (digest en `compose.yaml`); el resto, en los Dockerfile.

### Entorno de desarrollo

`compose.yaml` levanta los 10 servicios más `redis-cart` con hot-reload (etapa `dev`). Cada servicio tiene healthcheck (gRPC Health con `grpcurl` y un `grep` de `SERVING`, porque `grpcurl` también sale con 0 en `NOT_SERVING`; `frontend`, `/_healthz`) y arranca cuando sus dependencias están `service_healthy`. Devcontainers por servicio en `.devcontainer/<servicio>/`, sobre el mismo `compose.yaml`, con git y bash integrados y las extensiones de cada lenguaje configuradas para que el editor dé lo mismo que el CI (verificado en los 10):

| Stack | Extensiones | Lo que no es obvio |
|---|---|---|
| Go | `golang.go` | `gopls` fijado en la etapa `dev` y `/go` del usuario `dev` (si no, la extensión no puede instalarlo y `go get` falla). `go.lintTool` es `golangci-lint`: con `golangci-lint-v2` busca un binario con ese nombre. El panel no trae «Run with Coverage»: `go.testFlags: ["-cover"]` da el porcentaje en *Test Results*. |
| Node | ESLint, Prettier, Jest | Prettier formatea los `.js` al guardar. |
| Python | Python, Ruff | `python.testing.pytestEnabled`; Ruff del entorno (`fromEnvironment`, la versión del CI), también como formateador al guardar. |
| C# | C#, C# Dev Kit | Dev Kit no encuentra los tests sin el enlace `/usr/lib/libhostfxr.so` de la etapa `dev` (en Alpine, musl no localiza la librería por nombre). El `WHITESPACE` intencionado **no sale en *Problems***: su regla en el editor (`IDE0055`) viene oculta y no se fuerza; el linter se comprueba con la etapa `lint`. El formato al guardar quita ese hallazgo si se guarda `CartService.cs`. |
| Java | Red Hat Java, Gradle, Test Runner, Checkstyle | `java.checkstyle.version` igual que en `build.gradle`. **Sin formato al guardar:** ninguna extensión oficial usa google-java-format y el formateador de Eclipse da otro estilo (desactivado con `java.format.enabled: false`); se formatea con la etapa `format`. |

**Cobertura igual en el editor y en el CI** (la regla 5 del código generado, en cada stack): Go la da por paquete y `genproto/` es otro paquete; Node, `collectCoverageFrom` en `package.json`; Python, `.coveragerc`, que también lee la etapa `coverage`; C#, `tests/coverage.runsettings`, con un bloque para Coverlet (CI) y otro para Microsoft Code Coverage (Dev Kit, vía `dotnet.unitTests.runSettingsPath`), que difieren en décimas; Java, `java.test.config.coverage.excludes` con rutas glob (`**/build/generated/**`), que repite la exclusión de `build.gradle`. El porcentaje del panel *Test Coverage* combina líneas, ramas y funciones: para comparar con el umbral, la tabla de la herramienta.

Gotchas:
- Construir un devcontainer exige `BUILDX_BAKE_ENTITLEMENTS_FS=0` en el host.
- Tras cambiar `package.json`: `docker compose down -v <servicio>` y luego `up --build`.
- `adservice`: parar su contenedor de desarrollo antes de lanzar las etapas de Gradle (comparten el bloqueo de `.gradle/`).
- En Windows, el repo se clona dentro de WSL2.

---

## Tarea 4 — Kubernetes en `kind` ✅

Aquí se hace el grueso del aprendizaje de Kubernetes (semanas 1-6), con YAML a mano antes de Kustomize.

- Clúster `kind` **multinodo** (1 control plane + 3 workers) con **Cilium** como CNI, el mismo dataplane que AKS (Tarea 7), para que las NetworkPolicies y sus métricas se comporten igual en local y en la nube. Comprobar que la máquina aguanta 4 nodos más Prometheus. **Hecho en `kind/`** (`up.sh`). **Versiones de AKS, no las últimas** (ADR 0001): Kubernetes 1.36 (GA en AKS hasta junio de 2027) y Cilium 1.19, el que AKS usa en 1.36. Sin kube-proxy, enrutado nativo, Hubble y L7 desactivados (en AKS vienen con ACNS) y los ajustes que pide Istio ya puestos.
- **Imágenes propias:** `kind/load-images.sh` construye las 10 de producción y las carga en los nodos con `kind load docker-image` (`boutique/<servicio>:local`). Las usan `kubernetes-manifests/` y `kustomize/base`, que fija su etiqueta en un solo bloque `images` (Tarea 8).
- Cada bloque de temas termina con su nota en `docs/notas/` y su fallo provocado en `docs/fault-catalog.md`: workloads y ciclo de vida (hecho); recursos y QoS (hecho); scheduling (hecho); red (hecho); resiliencia sin mesh (hecho); seguridad sin mesh: RBAC, PSA y Kyverno (hecho); mesh sin seguridad (hecho); mesh con seguridad (hecho).
- **Validados los 4 overlays y las variantes A0 y C′ (hecho, segunda rama de la Tarea 8, nota `docs/notas/scenarios.md`):** todos los pods listos con su proxy (A0 sin él), el Job de `e2e/` en verde (78 comprobaciones) y la carga a 20 páginas/s en los 6. En B y D, el intruso no llega a `redis-cart`, con proxy (conexión cortada a 1 s) y sin él (sin respuesta); en A y C, sí; el impostor llega en los 4, como estaba documentado. En B y D, un contenedor de 2 CPU y un pod de 4 × 1 CPU, rechazados con 403 por el `LimitRange` y por la quota (`kind/lab/over-limits.yaml`). Un `pod-kill` del catálogo: con 1 réplica, 503 durante 3,7 s en A, 3,2 s en B y 2,3 s en A0; con 2, ninguno en C y C′ y una página de la carga en D. Con una réplica que descarta en silencio durante 30 s, 12 páginas fallidas en C y 146 en C′.
- **Istio, hecho sin el factor seguridad** (bloque del mesh, nota `docs/notas/mesh.md`): **Istio 1.32.0** por Helm (`base`, `cni`, `istiod`), igual que irá en AKS (no el add-on de AKS), con `kind/istiod-values.yaml`; soporta Kubernetes 1.33-1.37 hasta ~junio de 2027. Los charts están en `https://blob.istio.io/istio-release/charts` (el repo antiguo se queda en 1.30.8). **Modo sidecar** (decidido; ambient descartado, ver «Descartados»). Resuelto:
  - **`istio-cni` obligatorio (decidido):** sin él, el *init container* `istio-init` pide `NET_ADMIN` y `NET_RAW` y corre como root, y PSA `restricted` lo rechaza (comprobado con `--dry-run=server`; fallo 17). Con él, los contenedores del pod corren como el usuario 1337 sin capacidades. Su DaemonSet tolera por defecto cualquier taint `NoSchedule` y `NoExecute`, así que llega al pool `app`.
  - **Convivencia con Cilium, comprobada en `kind`:** con `socketLB.hostNamespaceOnly`, la app conecta con el ClusterIP del Service y su proxy con cada pod, y reparte 50/50 (fallo 14). Falta comprobar el Cilium gestionado de AKS en la sesión de Azure 1, que va detrás del piloto (riesgo aceptado, ver «Orden» en la sección 2); **si no se comporta igual, en AKS se usa el add-on de Istio de AKS**, que Microsoft soporta sobre su dataplane (también es sidecar; las mismas CRDs).
  - **Arranque y parada (decidido):** sidecars nativos, por defecto desde Istio 1.27 y fijados en los valores. El proxy arranca antes que la app (el pod nuevo, listo ~2 s más tarde que sin mesh, igual en los 4) y para 50 ms después de ella; cero errores en dos *rollouts* y en tres pod-kill con 2 réplicas (fallo 3). El Job de `e2e/` termina con su sidecar.
  - **El mesh actúa de verdad:** el circuit breaker expulsa la réplica del fallo gris, visible en los contadores del proxy del cliente (`failed_outlier_check`, `ejections_active`) mientras Kubernetes la da por lista (fallos 15 y 20). Istio no guarda esos contadores por defecto: `kind/istiod-values.yaml` los conserva.
  - **Recursos del proxy:** ~35 MiB cada uno, con o sin carga; CPU según el tráfico, a 20 páginas/s tanta como la propia app (el de `frontend`, 219m frente a 124m). Requests de 20m y 64Mi (decidido), iguales en los 4: los de por defecto (100m, 128Mi) reservarían 2,1 CPU para los 21 proxies de D. `istiod`, ~60-80 MiB; `istio-cni`, ~20 MiB por nodo.
  - **Límites e imagen del proxy (decidido, bloque del mesh con seguridad):** 1 CPU y 256 MiB, iguales en los 4, dentro del máximo del `LimitRange` de B y D (los del chart, 2 CPU y 1 GiB, lo rompían, fallo 21). A 20 páginas/s, el límite frenó al proxy de `frontend` en 0 de 647 periodos con 1 CPU, 2 de 657 con 500m y 172 de 530 con 250m (páginas más lentas de ~37 a ~75 ms): 1 CPU deja margen para la tasa de la campaña. El límite de CPU fija también los hilos de trabajo de Envoy (1 con este límite). Imagen por digest (el índice multiarquitectura de `1.32.0`), para el proxy y su contenedor de inicio. En los valores de `istiod`, como texto: un número lo rechaza solo en su log y sigue inyectando lo anterior.
- **El mesh con el factor seguridad, hecho** (bloque del mesh con seguridad, nota `docs/notas/mesh-security.md`, fallos 21-24; `kustomize/components/security/mtls-strict.yaml`, `authz-shop.yaml`, los intrusos e `impostor.yaml`; cómo se monta y se prueba, en `kind/README.md`). El proxy pasa la admisión de B y D con imagen por digest y límites dentro del `LimitRange` (fallo 21; el `Deployment` se acepta porque su plantilla no lleva proxy, y sus pods no: el usuario no lo nota hasta que hay que sustituir un pod). Con `automountServiceAccountToken: false` el proxy obtiene su certificado con su propio token, que solo ve su contenedor y que el API server no acepta (401; fallo 16). Las NetworkPolicy de la tienda dejan salir a `istiod` (fallo 22: sin ello, un pod nuevo no arranca y los demás proxies siguen mandando a pods que ya no existen). Con `STRICT`, la carga, el vigilante y el Job de `e2e/` llegan a `frontend` por mTLS, las probes siguen pasando y el circuit breaker sigue expulsando la réplica mala. Queda: la regla de entrada de Prometheus a los proxies (15090, Tarea 14) y que el Gateway llegue a `frontend` con `STRICT` (Tarea 10). Los reintentos de Istio ya están a 0 (fallo 19).
- **Límite de streams gRPC: no se toca (decidido, bloque de la base de Kustomize, fallo 5).** Con Redis congelado 60 s a 50 páginas/s, sin mesh `cartservice` rechazó 100 llamadas con `ENHANCE_YOUR_CALM` (429 para el usuario, «demasiadas peticiones», algo que no hizo) y luego cortó la conexión de `frontend` (100 páginas más con 503): Kestrel admite 100 llamadas abiertas por conexión, y el cliente de `frontend` abre otra en cuanto cancela una al vencer su plazo, mientras `cartservice` sigue esperando a Redis por la cancelada. Con el mesh, ni un 429 ni un corte: `frontend` habla con su propio proxy, que no pone un límite bajo, y el proxy de `cartservice` abrió dos conexiones más (de 1 a 3) en vez de llenar una. El resto del fallo, igual con y sin mesh: 504 los primeros ~22 s, 503 al instante después y 200 en el mismo segundo en que Redis vuelve. El mesh está en los 4 escenarios; A0, sin él, solo va en E1, sin fallos. Con el mesh, una página que agota su plazo puede llegar como 503 en vez de 504 (48 de ~670: el proxy de `frontend` corta al mismo plazo y lo cuenta como servicio no disponible): en el análisis, 503 y 504 cuentan juntos como fallos. La memoria de la JVM de `adservice` ya está medida (bloque de recursos).
- **Hallazgos del despliegue a mano**, ya medidos en el bloque de workloads (`docs/notas/workloads.md`). Lo que queda pendiente:
  - **Espera de reconexión de gRPC** (fallo 4): tras quedarse un `Service` sin pods, el usuario sigue viendo 503 entre 19 s y 2 min después de que el pod nuevo esté `Ready` (el cliente gRPC espera cada vez más entre intentos, hasta 120 s). Separa los dos MTTR. **Con el mesh desaparece** (bloque del mesh): la app conecta con su proxy, que siempre acepta, y el usuario vuelve a ser atendido en el mismo segundo en que el pod está listo, tras 30 s o 2 min de caída. Con 1 réplica, el pod-kill de E2 cuesta ahora 2,8-3,5 s de 503 (2,3-2,8 s sin mesh): sin la espera de reconexión, pero con el arranque del proxy.
  - **Nodo colgado** (fallo 11): Kubernetes sustituye sus pods a los ~6 min (54 s hasta dar el nodo por perdido y la toleration de 300 s que todos los pods traen por defecto), y la conexión gRPC de `frontend` al pod congelado sigue abierta hasta que el nodo vuelve: 7 min 39 s de 504 con una réplica. No entra en la campaña (E2 mata un pod), y no se provocó con el mesh (cada worker con una réplica del catálogo tenía también `frontend`, el vigilante o `istiod`). Con 2 réplicas y sin mesh sigue colgado (fallo 15): un solo pod congelado, el que usaba `frontend`, salió del Service a los 20-30 s, pero Cilium mantiene las conexiones abiertas a un backend que no está listo (`maintenance`), y `frontend` siguió en él hasta que la liveness lo reinició: 60 s, 30 de comprobaciones y 30 de gracia, porque un proceso parado no atiende SIGTERM (112 s sin liveness, hasta descongelarlo). Con el mesh, ~30 s: el proxy de `frontend` deja de mandar peticiones al pod en cuanto no está listo, también por las conexiones abiertas.
  - **Fallo gris a mano** (fallos 13 y 15): una NetworkPolicy que cierra una réplica a sus llamantes no frena las probes del kubelet, que llegan desde el nodo: la réplica sigue `Ready` y en el Service (`kind/lab/netpol-gray.yaml`). Sin mesh, con 2 réplicas y cerrada la que usaba `frontend`, 119 s de errores sin carga y 15,6 min con ella, hasta que la conexión se cortó. Rechazar en vez de descartar (un `REJECT` con reset en el pod que deja pasar lo que viene de su nodo, `kind/README.md`) costó 1 s: para E2b, que el fallo rechace o descarte cambia más que el número de réplicas. Solo vale donde no hay otras políticas (A y C): las políticas solo suman permisos, y en B y D las reglas de seguridad ya dejan pasar a esa réplica; allí hace falta un deny de Cilium (`kind/lab/cnp-gray.yaml`). Tras etiquetar el pod, Cilium tarda ~30 s en aplicarle la política. Con el sidecar, el fallo gris se hace con iptables en el pod (rechazo o descarte de lo que llega de fuera a su puerto; las probes van al agente del proxy, en otro puerto), `kind/README.md`; lo que cuesta con y sin circuit breaker, en los fallos 15 y 20.
  - **Pools en `kind`** (decidido en el bloque de scheduling; revisado con la memoria en la segunda rama de la Tarea 8): no se llevan de forma permanente mientras se trabaja a mano (con 3 workers en 1-1-1 la tienda tendría un solo nodo, y cada manifiesto a mano necesitaría tolerations). **Se recrea el clúster con 4 workers (1 `sistema`, 1 `carga` y 2 `app`, con las mismas etiquetas y taints que Terraform, Tarea 7) en el bloque de Prometheus y Grafana, no con los overlays:** los pools sirven para apartar de la tienda las herramientas de medida, que aún no están en `kind`; la tienda a mano, el estado en reposo del clúster, no tolera un pool con taint; y un cuarto worker cuesta ~0,5 GiB. Con dos escenarios y la tienda a mano, cada worker ocupó 1,6-2,3 GiB y quedaron 3,6-3,8 GiB libres de 13,6: los cuatro a la vez no caben; de dos en dos, o escalando a 0 los que no se miden. La toleration y la afinidad al pool `app` irán entonces en un sitio común a los 6 overlays. Hasta entonces, los pools se simulan a mano sobre los 3 workers (`kind/README.md`).
- **Kill y servicio de E2: decididos, `pod-kill` sobre `productcatalogservice`** (bloque de resiliencia, fallo 3 de `docs/fault-catalog.md`). `pod-kill` con `gracePeriod: 0` borra el pod de la API al momento, pero el kubelet aún manda SIGTERM y da ~2 s antes del SIGKILL: en A y B las apps se apagan en orden, igual que con un `delete` normal, y en C y D corta la pausa `preStop` a ~1 s. Un crash de verdad (SIGKILL sin aviso) es `container-kill`, que reinicia el contenedor en el mismo pod, sin pod nuevo ni IP nueva. **`pod-kill`** porque solo un pod nuevo pasa por la admisión (PSA, Kyverno, `verifyImages`), que es el efecto de la seguridad sobre el MTTR (H4b), y porque `container-kill` depende de la historia del contenedor: muerto otra vez en menos de 10 min, espera 10 s y luego 20 s antes de arrancar. Con 2 réplicas, el `pod-kill` costó al usuario como mucho una petición y el `container-kill` hasta 2,9 s (el pod muerto sigue listo en el Service un momento). **`productcatalogservice`** porque su pod nuevo está listo en ~1 s con las probes de los manifiestos, así que el MTTR mide Kubernetes y la admisión; con 1 réplica, 503 durante 2,3-2,8 s. El de `currencyservice` tarda ~11 s porque Node.js escucha a los ~2 s, su primera readiness falla y la siguiente llega 10 s después: con la `startupProbe` de C y D baja a ~3 s, y el factor mezclaría la probe con las réplicas; su caída, además, varió más (14,8-18,2 s).
- **Seguridad sin mesh: decidida** (bloque de seguridad, nota `docs/notas/security.md`, fallos 16-18). PSA `restricted` con versión `v1.36` (la de `kind` y AKS; `latest` podría cambiar las reglas entre las dos sesiones de campaña) en `enforce`, `warn` y `audit`; PSA no echa a los pods que ya corren, y un Deployment que la incumple se acepta con un aviso: sus pods los rechaza al crearlos su ReplicaSet, y el servicio cae en el siguiente reemplazo (fallo 17), así que cada overlay se comprueba antes con `--dry-run=server`. **Kyverno 1.20.0** (chart 3.10.0), la que su documentación da como probada con Kubernetes 1.36 (de 1.34 a 1.37); desde la 1.20 no aplica las `ClusterPolicy`, así que las políticas son `ValidatingPolicy` en CEL, que también revisan la plantilla de Deployments y Jobs (rechazo en el `kubectl apply`). Solo los controladores de admisión e informes (~130 MiB). **`failurePolicy: Fail`**: con `Ignore`, un Kyverno caído deja B y D abiertos y lo que entra se queda (el PolicyReport lo marca ~50 s después); con `Fail`, un pod-kill espera a Kyverno (27,2 s de 503 en vez de 2,2 s con su único pod reiniciándose), de ahí las 3 réplicas en AKS. Escalarlo a 0 borra sus webhooks y desactiva todo: nunca durante la campaña. RBAC no entra en el factor (ningún servicio tiene Role ni usa la API); lo que entra es quitar el token, porque un Role puesto «por si acaso» lo convierte en llave de los Secrets y de un `exec` en `redis-cart` que no pasa por la red de los pods (fallo 16). **H4b sin `verifyImages`:** ~10-15 ms más al crear el pod (quota 8-30 ms, Kyverno 3-12 ms, PSA y `LimitRange` 0,1 ms), invisibles en lo que vio el usuario.
- Argo CD en el mismo `kind` para validar el `ApplicationSet` (semana 7).

## Tarea 5 — Validación local de Terraform ⏳

`terraform fmt -check`, `validate` y `plan`. **Bootstrap:** un script con `az` crea la cuenta de almacenamiento del estado (con bloqueo) y la identidad OIDC de GitHub Actions: sin lo primero `plan` no funciona con backend remoto, y sin lo segundo el CI no puede ejecutarlo. Es lo único que se crea en Azure antes del primer `apply` (céntimos al mes). Solo con las Tareas 3, 4 y 5 en verde se ejecuta el primer `apply`.

---

## Tarea 6 — Pipeline de CI ⏳

Se dispara en cada PR, con dos tracks en paralelo. **Todo se ejecuta en Docker, con las etapas de `Dockerfile.dev`**: cada etapa genera el formato que espera la action de informe, y esa action anota la PR. Las actions se fijan por SHA (Renovate las actualiza). Va creciendo de alcance con cada fase.

### A) Matriz por microservicio

1. **Tests + cobertura** en una sola ejecución. Informe con `dorny/test-reporter`: `golang-json`, `java-junit` (sirve también para pytest y `jest-junit`) y `dotnet-trx`.
2. **Gate de cobertura, bloqueante**, con los umbrales de la tabla: Go → `gwatts/go-coverage-action`; Java → `madrapps/jacoco-report`; Node → `ArtiomTr/jest-coverage-report-action`; Python y .NET → Cobertura XML con `irongut/CodeCoverageSummary`. Gradle + JaCoCo es lo más frágil: si falla, se documenta como limitación.
3. **Linter, informativo**, con anotaciones: `golangci-lint-action`, `reviewdog/action-eslint`, `astral-sh/ruff-action`; reviewdog con `-f=dotnet` y `-f=checkstyle`, quitando antes el prefijo `/app/` de las rutas (`sed 's|/app/||g'`).
4. **Formato, informativo — decisión del usuario, no reconsiderar.** Usa `format-check`; el CI nunca formatea.
5. **`go test -race`** en los 4 Go, en un paso propio (necesita CGO y `gcc`): la carrera de datos corregida en `productcatalogservice` solo se detecta así.
6. **Caché de BuildKit** persistida entre ejecuciones (p. ej. `buildkit-cache-dance` con `actions/cache`); GitHub Actions no la conserva sola.

### B) Infraestructura, imágenes y manifiestos

- `docker build` de las 10 imágenes de producción + Trivy (informativo; el bloqueo está en el CD) + `govulncheck`.
- **Tests de punta a punta (`e2e/run.sh`, sección 3), job bloqueante.**
- `terraform fmt`/`validate`/`plan` comentado en la PR + tflint, checkov y `trivy config` (tfsec está archivado y fusionado en Trivy).
- `kustomize build` de los overlays + `kube-linter`, que además da un dato comparativo entre escenarios. **Comprobar el render, no solo que compila (hecho: `kustomize/tests/check_render.py`, en `kustomize-build-ci`):** Kustomize no avisa de un cambio que llega a menos objetos o a más de los previstos (fallos 25-30), así que el CI comprueba en cada overlay que cada componente llega a todos sus objetos y a ninguno más (p. ej., los 11 Deployments con `seccompProfile` en B y D, los 10 con 2 réplicas en C y D y `redis-cart` con 1), que cada imagen es la esperada (en `kind`, `boutique/<servicio>:local`; en AKS, de ACR y por digest, Tarea 10), que ninguna regla de Istio nombra un namespace por dentro y que cada factor añade lo mismo en los dos pares de escenarios que difieren en él. Falta `kube-linter`. Kubevious solo valida la base (construye la carpeta con `kustomization.yaml` e ignora el resto): decidir aquí si debe ver también los overlays y sus objetos de Istio.
- `actionlint` sobre los workflows. Se sustituye el heredado `ci-pr.yaml`; `helm-chart-ci` se borra con `helm-chart/`; los de validación por ruta (`kustomize-build-ci`, `terraform-validate-ci`, `kubevious-manifests-ci`) se mantienen o se absorben.

---

## Tarea 7 — Infraestructura Azure (Terraform) ⏳

- VNet propia con una subred para los nodos (Azure CNI Powered by Cilium en modo *overlay*). En Azure no hay subredes «públicas» como en AWS: lo público es la IP del balanceador por el que entra el tráfico.
- **Un único clúster AKS para los 4 escenarios**, separados por namespace (NetworkPolicy, ResourceQuota y LimitRange son recursos de namespace). Dataplane **Azure CNI Powered by Cilium**. **Kubernetes 1.36**, la misma versión que `kind` (Tarea 4; ADR 0001), con el parche fijado y sin actualizaciones automáticas, para que las dos sesiones de campaña usen la misma versión. API server **público** con Entra ID/RBAC (los runners de GitHub deben poder llegar; no clúster privado).
- **3 node pools** `sistema`, `carga` y `app`, en VMs **de la serie D, no B** (los créditos de CPU de las burstable distorsionan los benchmarks). Cluster Autoscaler configurable por variable: activo en desarrollo, apagado en la campaña.
- **Etiquetas y taints de los pools** (decidido en el bloque de scheduling de la Tarea 4): etiqueta `pool=<nombre>` en los 3 y taint `pool=<nombre>:NoSchedule` solo en `carga` y `app`. Así lo que no lleva tolerations (Argo CD, Prometheus, Kyverno, istiod, cert-manager…) cae en `sistema` sin tocar sus charts, y solo la app (overlays) y k6 llevan toleration y `nodeAffinity` al pool: hacen falta las dos (la toleration solo deja entrar). Los DaemonSets que deben correr en `app` necesitan tolerar su taint: Cilium e `istio-cni` lo toleran todo (este, comprobado en su chart en el bloque del mesh); comprobar el daemon de Chaos Mesh, el DaemonSet de pre-pull y el node exporter.
- ACR, con autenticación desde GitHub Actions por OIDC, sin credenciales estáticas.
- Estado de Terraform en Azure Blob Storage con bloqueo (bootstrap en la Tarea 5).
- **Argo CD instalado por Terraform** (`helm_release`); su *app-of-apps* instala desde git todo lo demás: kube-prometheus-stack (Prometheus, Grafana y kube-state-metrics), Kyverno (1.20.0, chart 3.10.0, con los valores de `kind/kyverno-values.yaml` y 3 réplicas del *admission controller*: con `failurePolicy: Fail`, perder su único pod deja B y D sin pods nuevos, fallo 18), Istio (1.32.0, charts de `https://blob.istio.io/istio-release/charts`, con los valores de `kind/istiod-values.yaml`), Chaos Mesh, cert-manager, el Gateway y los 4 escenarios, así el entorno reaparece solo tras cada `destroy`.
- Alertas de presupuesto (50 % y 80 %).
- **Variables:** versionar `terraform.tfvars` con los valores no secretos y quitar la regla `*.tfvars` del `.gitignore`; lo sensible, por `TF_VAR_*` u OIDC. El `terraform.tfvars` actual es el de ejemplo de GCP.
- **Entre sesiones: `terraform destroy`** (ver presupuesto).
- **Primera sesión de Azure:** comprobar que las métricas del agente de Cilium (`cilium_drop_count_total`, etc.) se pueden scrapear en el Cilium gestionado, y que el circuit breaker de Istio actúa sobre él (si no, add-on de Istio de AKS, ver Tarea 4). No se usa Hubble L7 ni ACNS (de pago). Comprobar también el DNS (fallo 12): en qué nodos quedan las 2 réplicas de CoreDNS (`kubectl get pods -n kube-system -l k8s-app=kube-dns -o wide`) y cuántos nodos tiene `sistema` (con uno, las comparten, y si ese nodo cae ningún pod nuevo encuentra nada; no entra en la campaña, pero va a limitaciones); que los pods tienen como `nameserver` el ClusterIP de `kube-dns` y que sus pods llevan `k8s-app: kube-dns`, que es lo que deja pasar la regla de DNS de las NetworkPolicy; y que una NetworkPolicy deja pasar las probes del kubelet, como en `kind`. Para H4b: que Prometheus puede leer las métricas del API server gestionado (`apiserver_request_duration_seconds` de los `POST` a `pods` y `apiserver_admission_webhook_admission_duration_seconds`); si no, las de Kyverno.

## Tarea 8 — Escenarios de despliegue (Kustomize) 🔄

Componentes `mesh`, `security` y `resilience` y un overlay por escenario (ver sección 1), cada uno en el namespace que crea (`boutique-a` a `boutique-d`, `boutique-a0` y `boutique-c-prime`). La configuración común del mesh se reparte en dos sitios: lo que vale para todo el mesh (reintentos a 0, 1 s para abrir una conexión, imagen del proxy por digest, sus recursos y los contadores que conserva) va en los valores de `istiod` (`kind/istiod-values.yaml`), no en los overlays; la inyección del sidecar en el namespace y el plazo de 1 s por llamada al servicio objetivo (`kustomize/components/mesh/timeout-catalog.yaml`), en el componente `mesh`, que incluyen los 4. Ningún `VirtualService` lleva `retries` (las devolvería a sus rutas) ni ninguna `DestinationRule` `tls` (fallo 23). El circuit breaker (`kustomize/components/resilience/circuit-breaker.yaml`), en `resilience`; mTLS `STRICT` (`kustomize/components/security/mtls-strict.yaml`) y las `AuthorizationPolicy` (`kustomize/components/security/authz-shop.yaml`, sin namespace escrito: kustomize no tiene que reescribir identidades), en `security`. Las NetworkPolicy de `security` permiten el tráfico del mesh: `allow-istiod`, en `netpol-shop.yaml` (fallo 22). Parten de `kustomize/components/security/netpol-deny-all.yaml` y `netpol-shop.yaml` (DNS para todos y quién llama a quién, probadas en `kind` con el Job de `e2e/` en verde y el intruso fuera de Redis), con los puertos de los pods, no los de los Services (`frontend` 8082, no 80; `emailservice` 8080): con el del Service la regla bloquea sin dar error (fallo 13). El deny-all y sus reglas se aplican a la vez: corta al momento también las conexiones abiertas.

**Primera rama: la base común (hecha; nota `docs/notas/kustomize.md`, fallos 25-27).** `kustomize/base` genera, objeto a objeto, lo mismo que `kubernetes-manifests/` (ahora sin requests ni limits, que pasaron al componente de seguridad en la segunda rama: el `kubectl diff -k` contra la tienda a mano sigue vacío, pero por el fallo 31): fuera el `loadgenerator`, las variables sin uso (`DISABLE_PROFILER`, `ENABLE_PROFILER`, `SHOPPING_ASSISTANT_SERVICE_ADDR`) y los 5 s de gracia de 7 servicios; el `Service` de `emailservice` en 8080; `timeoutSeconds: 3` en las probes de `cartservice` y `adservice`; `redis-cart` por digest, sin instantáneas y con `--maxmemory 200mb` y `volatile-lru` (fallo 5); y `REQUEST_TIMEOUT=5s` escrito en `frontend`, igual que su valor por defecto, para que no cambie sin un cambio en git (estos dos últimos, también en `kubernetes-manifests/`). Desplegada aparte en `kind`, junto a la tienda a mano: los 11 pods listos, el Job de `e2e/` en verde y la carga a 20 páginas/s. Decidido en ella:
- **Imágenes, en un solo sitio por entorno.** Los manifiestos de la base solo nombran cada imagen (`boutique/<servicio>`); el bloque `images` de `kustomize/base/kustomization.yaml` fija la de los 10 servicios para los 4 escenarios, que así no pueden llevar versiones distintas: en `kind`, la etiqueta `local`, sin descargarla nunca (`imagePullPolicy: Never`). En AKS (Tarea 10), un componente de imágenes (las 11, `redis` incluida, de ACR por digest, y la descarga permitida) que el despliegue de AKS añade encima de cada escenario; el CD solo actualiza ese componente, y los overlays nunca fijan imágenes. Cómo lo añade Argo CD (una capa fina por escenario o los componentes de la `Application`), en la Tarea 13; `verifyImages` en `kind` con el registro local usa el mismo mecanismo. En AKS, la política de Kyverno de imágenes por digest va sin la excepción `boutique/*` de `kind`: en B y D rechaza además una imagen que el componente no haya cambiado (fallo 25). `redis-cart` sigue fijada por digest en su YAML, como en `compose.yaml` y `kubernetes-manifests/`, para que Renovate (que ya no ignora `kustomize/base/**`) la actualice en los tres a la vez; las `boutique/*` las tiene desactivadas.
- **De lo heredado de Google, solo `components/non-public-frontend`**, con una prueba en `kustomize/tests/` que lo compone con la base: si la base perdiera `frontend-external`, el render falla. Fuera los componentes de Google Cloud, sus NetworkPolicies y su Istio (los sustituyen los factores, desde `kind/lab/`), los de imágenes con marcadores, marca, sesión compartida, URL base y sin `loadgenerator`, sus pruebas, y la parte de Memorystore del Terraform de GCP, que editaba uno. `kustomize/kustomization.yaml` queda como la base sola, para el CI: `kustomize-build-ci` la compila, y Kubevious construye la carpeta que tiene un `kustomization.yaml` e ignora sus ficheros.
- **Lo que Kustomize hace sin avisar** (fallos 25-27): una entrada de `images` o un `target` de parche que no casan con nada no cambian nada, sin un error ni en Kustomize ni en el API server (la única señal es un `kubectl diff -k` vacío donde se esperaba un cambio); un contenedor mal escrito en un parche añade otro contenedor sin imagen, que el API server rechaza ya en `kubectl diff`; y una etiqueta añadida también a los selectores hace que el API server rechace cada Deployment y acepte cada Service, cuyo selector nuevo ya no casa con ningún pod: la tienda cae hasta que se vuelve a aplicar lo anterior, y `frontend` tarda 7-18 s más en volver a conectar. **Reglas para los overlays (decidido):** ninguna etiqueta en los selectores (el namespace ya separa los escenarios); los parches nombran su objeto dentro del parche, que falla si no existe, y los que van a todos los Deployments usan un `target` solo por tipo (revisado en la segunda rama: solo si los necesitan todos; ver abajo); antes de aplicar, `kubectl diff -k` y `kubectl apply --dry-run=server -k`; y el CI comprueba en el render que cada componente llega a todos sus objetos y que las imágenes son las esperadas (Tarea 6).
- **Memoria de la JVM de `adservice`: no se toca** (decidido en el bloque de recursos de la Tarea 4). Medido a 50 páginas/s con su límite de 300Mi (bloque de recursos): la JVM elige Serial GC y un heap máximo de 126 MiB (su valor por defecto, porque el 25 % del límite quedaría por debajo), del que usa 6-8 MiB, con una pausa de GC de menos de 3 ms cada ~7 s; el proceso ocupa ~91 MiB, casi todo fuera del heap. `-XX:MaxRAMPercentage=75` no hace falta; si con la carga de la campaña hiciera falta, vía `JAVA_OPTS` (no `JAVA_TOOL_OPTIONS`: escribe una línea que no es JSON).

**Segunda rama: los escenarios (hecha; nota `docs/notas/scenarios.md`, fallos 28-31).** Componentes `mesh` (la inyección del proxy en el namespace y el plazo del catálogo), `security` (las etiquetas de PSA y Kyverno en el namespace, requests y limits por servicio, seccomp y sin token en los 11, NetworkPolicies, `LimitRange` y quota, `STRICT` y `AuthorizationPolicy`) y `resilience` (2 réplicas con reparto y pausa en los 10 sin estado, `startupProbe` en los 10, PDB y circuit breaker); overlays A-D, A0 y C′; `kustomize/tests/check_render.py` en el CI. Validados en `kind` (Tarea 4). Decidido en ella:
- **Los ficheros de `kind/lab/` que eran objetos completos de un factor están en su componente, su única copia** (a mano, los mismos con `-n boutique`); los parches a mano siguen en `kind/lab/`, porque `kubectl patch` y Kustomize los piden con forma distinta.
- **Cada overlay crea su namespace**, con las etiquetas que le dan sus componentes. `kubectl delete -k` borra el namespace y todo lo que hay dentro, también los pods de prueba aplicados aparte (15,8 s), que es lo que pide la campaña entre ejecuciones (Redis vacío); reaplicar mientras se borra se rechaza, hay que esperar. Un dry run de un escenario nuevo falla en todos sus objetos (namespace inexistente: un dry run no guarda nada) y sin las etiquetas dejaría fuera a Kyverno: primero el namespace solo (`kubectl apply -k <overlay> -l kubernetes.io/metadata.name`, la única etiqueta que solo lleva él), luego los dry run y el apply.
- **A0 y C′ son overlays ya**, para el piloto: A0 es la base sola, sin la etiqueta de inyección; C′ es base + `mesh` + `resilience` con el circuit breaker borrado por nombre (si cambia, falla el render). El CI comprueba que A0 → A añade solo el mesh y C′ → C solo el circuit breaker.
- **El orden de las piezas:** primero `resources`, luego cada componente en el orden de la lista sobre lo acumulado hasta él, y al final los campos del overlay (sus parches y el namespace). Seguridad y resiliencia tocan campos distintos: D sale igual en cualquier orden, y cada factor añade lo mismo en los dos pares de escenarios que difieren en él.
- **Ningún nombre de namespace dentro de un objeto:** el namespace del overlay no llega dentro de los campos (fallo 28). Nombres cortos en las reglas de Istio, y el CI lo comprueba.
- **`startupProbe` en los 10 servicios**, no solo en los 4 con fichero de laboratorio: tres de los otros seis tardaron 11 s en estar listos tras reiniciar el clúster por la misma primera comprobación fallida.
- **La regla de los `target`, revisada** (fallo 30): solo por tipo lo que necesitan todos los Deployments (la parte de pod de la seguridad); lo que va a todos menos uno nombra la excepción en el `target` (`labelSelector: app!=redis-cart`), y el CI comprueba los dos lados.
- **Solo `kubectl apply -k` escribe un escenario** (fallo 31): `kubectl apply` solo quita los campos que puso él; un campo escrito con `replace`, `edit` o `set` se queda aunque salga de git, sin que `kubectl diff` lo muestre. Para devolver un escenario a git, `delete -k` y aplicar de nuevo.
- **Pools en `kind`, con Prometheus** (ver Tarea 4).

Pendiente:
- **Requests y limits de la campaña:** hoy, los de `kubernetes-manifests/`. **No valen para la campaña:** a 50 páginas/s en `kind`, `frontend` ya usa ~250m y su límite de 200m lo frena en el 92 % de los periodos (p95 del usuario de 12 a ~80 ms; bloque de recursos de la Tarea 4). Se dimensionan con el consumo medido a la tasa de la campaña (calibrada en AKS) y con margen: si no, H1 mediría un límite mal puesto, no el coste de la seguridad. La quota (`kustomize/components/security/quota-shop.yaml`: 2 réplicas, un pod de más por Deployment y un proxy en cada pod) se recalcula con ellos.
- **`frontend-external` (LoadBalancer)** expone `frontend` por HTTP por fuera del Gateway: activar `components/non-public-frontend` en los 4 cuando exista el Gateway (Tarea 10).

## Tarea 9 — Probes y autoescalado ⏳

Revisar las probes (van en el componente de resiliencia: hecho en la Tarea 8, `startupProbe` cada segundo en los 10 servicios, `kustomize/components/resilience/startup.yaml`; el pod nuevo del catálogo, listo a los 3-4 s con el mesh, igual que sin ella). Medido en el bloque de workloads (fallos 2 y 4 de `docs/fault-catalog.md`):

- **Las readiness tardan más que la app:** `cartservice` escucha a los ~4 s y está `Ready` a los 21-31 s, `adservice` a los 7 s y 25-31 s, `frontend` a los 12 s, `currencyservice` a los ~2 s y 11 s (su primera readiness falla y la siguiente llega 10 s después). Con 1 réplica, ese retraso se suma entero a la caída (E2). **Medido en el bloque de resiliencia** (fallo 2, con carga): una `startupProbe` cada segundo en lugar de `initialDelaySeconds` (`kind/lab/startup-<servicio>.yaml`) deja `cartservice` listo a los 6 s en vez de 31 (usuario sin carrito 9 s en vez de 43), `adservice` a los 9 s en vez de 31, `frontend` a los 1,5 s en vez de 11 y `currencyservice` a los 3 s en vez de 11. La readiness pasa justo después de la de arranque. Va en el componente de resiliencia.
- **Decidido: el margen de las probes de `cartservice` y `adservice`, en la base** (en `kubernetes-manifests/` y `kustomize/base`). Su primera comprobación tras arrancar falla en 6 de 6 arranques con el límite de 300m (0 de 3 con 1 CPU): .NET en frío con *throttling*. No reinicia (hacen falta 3 fallos seguidos), pero va con un fallo de margen, y con carga también falla su primera readiness, que cuesta 10 s. Solo B y D llevan límites, así que si el arreglo va en el componente de resiliencia, B se queda con una probe que roza el reinicio en cada arranque y su MTTR pagaría la probe, no la seguridad (H4b). En la base va `timeoutSeconds: 3` en sus dos probes (medido: la primera comprobación tarda ~1,5-2 s; sin fallos en 2 de 2 arranques, listo a los 22 s en vez de 31), que arregla el margen sin cambiar la recuperación; la `startupProbe`, que también lo arregla y además acorta la recuperación, va en resiliencia. `adservice` fallaba igual su primera liveness con carga (4 de 4; tardó algo más de 1 s, con la JVM frenada por su límite): con `timeoutSeconds: 3` en sus dos probes, sin fallos en 3 de 3 y listo a los mismos 31 s.

El HPA de `frontend` es una **demo aparte**, fuera del factorial (necesita requests y variaría la medida), con el Cluster Autoscaler activo. Si el `ResourceQuota` impide al HPA crear réplicas, es consecuencia de cómo se dimensionó: se dimensiona a propósito y se documenta, no se presenta como hallazgo.

## Tarea 10 — Pipeline de CD ⏳

El clúster está destruido casi siempre, así que el CD se parte en dos:

**Siempre (al fusionar en `main`):**
1. Build y push de las 10 imágenes a ACR con tag = SHA del commit (artefacto inmutable).
2. Trivy sobre ellas. **Un único gate por SHA, igual para los 4 escenarios** (`--scanners vuln,secret --severity CRITICAL --exit-code 1`): el mismo SHA se promociona a todos.
3. Firma con `cosign` keyless (OIDC de GitHub) y SBOM.

**Solo si el clúster existe** (comprobado con `az aks show`) o por `workflow_dispatch`:
4. **Namespace de staging efímero** en el mismo clúster, con el overlay D (el más restrictivo, para ver antes lo que bloquean las políticas): despliegue, `e2e/smoke.js` y borrado del namespace, pase o no. No se usa un clúster efímero: tardaría 15-20 min por merge.
5. **Gate manual** (GitHub Environment con *required reviewer*; gratis porque el repo es público).
6. Commit que actualiza el componente de imágenes de AKS, el único sitio donde se fijan (Tarea 8; los overlays no las fijan). Durante el experimento, los 4 apuntan al mismo SHA congelado (`git tag`).
7. Argo CD sincroniza.

**Rollback:** `git revert` del commit del tag.

**Además:**
- **Kyverno `verifyImages`** (`ImageValidatingPolicy` desde la 1.20) exige la firma de `cosign`, solo en los namespaces con seguridad ON y con `failurePolicy: Fail`, como las otras tres políticas. Comprobar que también ve la imagen del sidecar que inyecta Istio (depende del orden de los webhooks de mutación; las validaciones ya lo ven, porque van después de todas las mutaciones) y medir su tiempo en la admisión como en el bloque de seguridad. Se prueba antes en `kind` con un registro local y una clave de prueba (la firma *keyless* solo existe dentro de GitHub Actions).
- **Imágenes de terceros** (`redis`, k6, `stress-ng`, el cliente de Redis de E3 y los proxies de Istio que corren en los namespaces de la app): se copian a ACR por digest y se firman igual, para que `verifyImages` y el registro de confianza cubran todo lo que corre en B y D. La del proxy se cambia en `global.proxy.image` y `global.proxy_init.image` de los valores de `istiod` (ya por digest, de Docker Hub, en `kind`).
- **Gateway API + `cert-manager`** para TLS (sesión de Azure 2), con un controlador como Envoy Gateway (ingress-nginx está retirado desde marzo de 2026), el nombre gratuito `<etiqueta>.<región>.cloudapp.azure.com` y Let's Encrypt por HTTP-01; después, `Secure` en las cookies de `frontend` y HSTS.

## Tarea 11 — Pipeline de Infra ⏳

El `plan` y los escáneres (tflint, checkov, `trivy config`) corren en cada PR, dentro del CI (Tarea 6), y bloquean igual para todo: hay un único clúster. Este pipeline se lanza a mano (`workflow_dispatch`) con dos acciones: **levantar** el entorno (`apply`) y **cerrarlo** (exportar los resultados, Tarea 14, y `destroy`). Nunca aplica solo al fusionar: crearía el clúster fuera de una sesión y gastaría presupuesto.

## Tarea 12 — Pipeline de Experimento (`workflow_dispatch`) ⏳

k6 (carga + usuario testigo, partiendo de `e2e/lib/shop.js`), Chaos Mesh (E2 y E2b) y `stress-ng` para inyectar fallos y contención de recursos, y los 4 escenarios (protocolo y variables fijadas en la sección 1). Desacoplado del CD, para repetir mediciones sin pasar por él. Cada ejecución es un job aparte (GitHub Actions corta los jobs a las 6 h).

**Los escenarios nunca corren en paralelo**, las métricas se filtran siempre por namespace y, con Argo CD, se evita el `selfHeal` sobre `replicas` durante la campaña (ver Tarea 13).

**Catálogo de fallos** (`docs/fault-catalog.md`; se construye entre las semanas 2 y 6; diez fallos como mínimo, diagnosticados y documentados): `OOMKilled`, `CrashLoopBackOff`, `Pending` por quota o recursos, throttling de CPU, vecino ruidoso, espera de reconexión de gRPC, probe mal configurada, fallo de DNS, `drain` de nodo con y sin PDB, regla de colocación imposible, nodo colgado, NetworkPolicy que bloquea sin querer (incluido el tráfico del mesh), kill forzado de un pod, réplica desequilibrada con gRPC sin mesh, fallo gris (réplica `Ready` que da errores), Role demasiado amplio, PSA que rechaza los pods de un Deployment y Kyverno caído. Solo 2-3 entran en la campaña cuantitativa; el resto es análisis cualitativo (causa, señales, tiempo de recuperación). Ni `redis-cart` ni `shippingservice` son objetivo de E2, y la memoria explica por qué: matar el primero da 503 inmediatos por `FailFast` (más errores, menos latencia), y matar el segundo deja pedidos cobrados que el usuario ve fallar (ver limitaciones).

## Tarea 13 — GitOps con Argo CD ⏳

**Argo CD, no Flux** (por su interfaz web para la defensa y `ApplicationSet` para la misma app con varios overlays), instalado dentro del mismo clúster, en el pool `sistema`. Un `ApplicationSet` con generador de lista despliega los 4 overlays. Terraform sigue siendo push. Es **parte del núcleo**: el CD y el experimento dependen de él.

Comprobar si Argo CD ve un campo añadido a mano que no está en git (p. ej. `kubectl set env ... LOG_LEVEL=debug`): `kubectl diff` no lo ve (bloque de workloads), ni un campo que salió de git si lo escribió `kubectl replace` (fallo 31) y el diff por defecto de Argo CD es el mismo de 3 vías; si tampoco lo ve, decidir si se usa `Replace=true` en los overlays.

Durante la campaña, `ignoreDifferences` sobre `replicas` (o sincronización manual) para que el `selfHeal` no deshaga el escalado a 0 de los namespaces que no se miden. Los charts de Helm sí se usan (Argo CD, con `helm_release` desde Terraform; el resto, desde el *app-of-apps*); la carpeta `helm-chart/` no.

## Tarea 14 — Observabilidad (Prometheus + Grafana) ⏳

**Sin instrumentar el código** (ningún servicio expone `/metrics`): las métricas son idénticas en los 4 escenarios y no se añade carga a lo medido. Se pierde el detalle interno de cada servicio. Fuentes:
- **CPU, memoria y *throttling* de CPU por pod/namespace:** cAdvisor.
- **Estado, reinicios y vuelta a `Ready` (MTTR):** kube-state-metrics.
- **Paquetes bloqueados:** métricas del agente de Cilium (`cilium_drop_count_total`; sin etiqueta de namespace, así que la evidencia de H2 es el resultado binario de la prueba, no esta métrica). Sin Hubble L7: añadiría latencia solo por observar.
- **Tráfico entre servicios y circuit breaker:** telemetría de Istio (latencia y errores por servicio, expulsiones de réplicas). Recupera el detalle por servicio sin instrumentar el código, es igual en los 4 escenarios y es candidata para las métricas personalizadas. Los contadores de Envoy por servicio (reintentos, plazos agotados, conexiones fallidas, expulsiones) no se guardan por defecto: `kind/istiod-values.yaml` los conserva, y Prometheus los lee de cada proxy (15090) como `envoy_cluster_*`; `envoy_cluster_outlier_detection_ejections_enforced_total` es la candidata natural para H4c (bloque del mesh).
- **Identidad y cifrado (bloque del mesh con seguridad):** cada proxy cuenta lo que sus `AuthorizationPolicy` admiten y rechazan (`rbac.allowed`/`rbac.denied`, que Istio conserva por defecto), e `istio_requests_total` e `istio_tcp_connections_opened_total` dicen de cada llamada recibida quién la hizo (`source_principal`) y si llegó con mTLS (`connection_security_policy`): candidatas para H2. En B y D, las NetworkPolicy necesitan una regla de entrada de Prometheus al 15090 de cada proxy.
- **Latencia y errores vistos por el usuario:** k6 (`experimental-prometheus-rw`).

**Persistencia:** dashboards como código (provisioning por ConfigMap); **antes de cada `destroy` se exportan los resultados** (k6 JSON y consultas a la API de Prometheus a CSV) y se versionan o se suben como artefacto. El análisis en Python lee esos ficheros, no Grafana.

Dashboards: MTTR y **usuario testigo** (una compra pausada y constante mientras el resto de usuarios virtuales cargan el sistema, que mide los segundos que un cliente ve la tienda caída o lenta).

**Métricas personalizadas (petición del tutor):** añadir 2-3 métricas que no vengan por defecto en kube-state-metrics, muy bien pensadas: cada una ligada a una hipótesis y obtenida sin instrumentar el código (*recording rules*, exporters o telemetría del mesh). Se deciden en esta fase, cada una con su ADR y el motivo, **como tarde en el piloto de la semana 7**: el pipeline de Experimento tiene que exportarlas desde la primera sesión de campaña.

Stretch: Loki + Alloy para recoger los logs JSON.

---

## Limitaciones a mencionar en la memoria

- **Cobro sin compensación:** `PlaceOrder` cobra y después envía. Si el envío falla, el cobro no se deshace (haría falta una *saga*; `paymentservice` no tiene reembolsos). Es el diseño original.
- **Latencia del mesh:** los proxies añaden latencia en los 4 escenarios por igual. No sesga las comparaciones, pero los valores absolutos la incluyen. En `kind`, a 20 páginas/s, la mediana de una página pasó de 11 a ~30 ms y la CPU de la tienda subió ~70 % (bloque del mesh); en AKS, con la variante A0 de E1.
- **Circuit breaker solo en llamadas síncronas:** con colas de mensajes la resiliencia sería otra (broker, reintentos del consumidor); queda como trabajo futuro, igual que la versión HTTP de la tienda.
- **Sin gestión de secretos:** la app no tiene secretos.
- **Redis es un SPOF** en los 4 escenarios (1 réplica, sin replicación).
- **Aislamiento blando:** namespaces con NetworkPolicy son multi-tenancy blanda, no aislamiento fuerte (nodos compartidos).
- **La identidad la da quien crea el pod:** un pod con la etiqueta y la cuenta de servicio de `cartservice` pasa la NetworkPolicy, `STRICT` y la `AuthorizationPolicy` y lee los carritos. Lo impiden RBAC (ningún servicio tiene token ni permiso para crear pods) y la confianza en quien despliega: el administrador, Argo CD e `istiod`, que puede crear Deployments en cualquier namespace para desplegar Gateways y firma los certificados.
- **Sin OpenTelemetry ni trazas:** decisión de alcance para no alterar lo medido.
- **Un único clúster y un único proveedor:** los resultados dependen del hardware y del Cilium gestionado de AKS.

## Stretch y opcionales

- **SLOs y alertas** (el primero si sobra tiempo; 2-3 días): 1-2 SLOs (p. ej. compras completadas por el usuario testigo y p95), reglas de Alertmanager por *burn rate* y un runbook corto por alerta. E2 y E2b deberían dispararlas.
- Gestión de secretos con External Secrets Operator y Azure Key Vault (la app no tiene secretos: con uno de demostración).
- Operación del día a día: actualización de versión de AKS sin cortar el servicio y copia y restauración con Velero.
- Argo Rollouts (despliegue canary con análisis de métricas), mejor después del TFM.
- Loki + Alloy; Tetragon.
- Mini-operador con Kubebuilder (un CRD que declare un escenario del experimento): el mejor ejercicio para entender controllers.
- Preparar CKA/CKAD/CKS (el temario encaja; el examen cuesta ~400 $, aparte del presupuesto de Azure).
- Postgres gestionado para `productcatalogservice` (solo demostrativo).

## Descartado (no reconsiderar sin motivo nuevo)

- Entornos efímeros por PR (el staging de la Tarea 10 cubre lo mismo) y clúster efímero por merge.
- Releases formales: basta con `git tag` al congelar el SHA de la campaña.
- Flux, o Flux además de Argo CD.
- Copiar `src/` a un repo nuevo.
- Guardar el carrito en una base de datos: no hay cuentas de usuario, así que Redis con caducidad es el diseño correcto.
- Testcontainers para `cartservice` (lo cubren `cart-concurrent.js` y `redis-down.js`).
- Hubble L7, ACNS y OpenTelemetry. (El mesh también añade latencia, pero es objeto de estudio y está igual en los 4 escenarios; Hubble L7 solo observaría.)
- Mesh como tercer factor (2×2×2) o solo en C y D (ver sección 1). Linkerd (versiones estables de pago), el mesh de Cilium (en AKS gestionado no se configuran circuit breakers) y el add-on de Istio de AKS como primera opción (`kind` y AKS deben ser idénticos; queda de reserva, Tarea 4). Istio ambient: el add-on de AKS no lo soporta y sobre el Cilium gestionado exige ajustes que quizá no se puedan tocar.
- Tres proyectos (gRPC, HTTP y colas): se hace solo Online Boutique en gRPC. Si el tutor lo sigue pidiendo, se migra a HTTP después de la campaña y se repite (el pipeline de Experimento lo hace barato), lo que da una comparación de protocolos con la misma lógica de negocio.
- k6 Operator (basta un Job) y `vm.overcommit_memory` (sin `fork` no hace falta).
- ingress-nginx: retirado desde marzo de 2026; se usa Gateway API.
- Kyverno con `failurePolicy: Ignore` (un Kyverno caído abriría B y D sin que nadie lo vea) y sus `ClusterPolicy` (desde la 1.20 no se aplican; se usan `ValidatingPolicy`).

## Verificación continua

- Tras cada fase, `e2e/run.sh` en verde y el overlay correspondiente desplegando los 10 servicios.
- Ningún workflow ni documento debe referenciar ficheros borrados.
