# Notas

*[English](README.md)*

Una nota corta por cada bloque de las Tareas 4 a 14: qué es el tema, cómo falla y cómo se mide. Los fallos que se provocaron en cada bloque están en el [catálogo de fallos](../fault-catalog.md).

| Nota | Bloque |
|---|---|
| [workloads.md](workloads.md) | Deployments, ReplicaSets, despliegues, probes y cómo se para un pod |
| [resources.md](resources.md) | Requests y limits, clases de QoS, freno de la CPU, `OOMKilled`, quotas y vecinos ruidosos |
| [scheduling.md](scheduling.md) | Cómo coloca los pods el planificador, afinidad de nodo, taints y tolerations, el reparto de las réplicas, los PDB y los vaciados de nodos |
| [network.md](network.md) | Los Services y cómo los resuelve Cilium sin kube-proxy, el DNS con CoreDNS, y las NetworkPolicies |
| [resilience.md](resilience.md) | Las réplicas sin el mesh, los fallos grises, el factor de resiliencia a mano, el pod-kill de E2 y las probes en un reinicio |
| [security.md](security.md) | RBAC y el token de un pod, Pod Security Admission, Kyverno, el factor de seguridad a mano y lo que añade a la recuperación |
| [mesh.md](mesh.md) | Istio en modo sidecar sobre Cilium, los reintentos, el circuit breaker contra un fallo gris, los fallos anteriores con el sidecar, y lo que cuesta el mesh |
| [mesh-security.md](mesh-security.md) | El mesh con el factor de seguridad: el proxy ante la admisión, las NetworkPolicies del mesh, mTLS `STRICT`, `AuthorizationPolicy`, el movimiento lateral capa a capa, y lo que cuesta |
| [kustomize.md](kustomize.md) | Kustomize: la base de los cuatro escenarios, ver lo que genera antes de aplicarlo, lo que hace mal sin avisar, y el límite de llamadas gRPC con el mesh |
| [scenarios.md](scenarios.md) | Los cuatro escenarios con Kustomize: componentes y overlays, qué cambia el namespace, qué añade cada factor, dónde falla sin avisar, y la validación en kind |
| [observability.md](observability.md) | Los pools de nodos, Prometheus y Grafana: series, lecturas y tasas, de dónde sale cada métrica sin instrumentar el código, las consultas de cada hipótesis, las métricas propias, los paneles como código y la exportación, y dónde miente una consulta sin dar un error |
| [load.md](load.md) | La carga del experimento con k6: modelos abierto y cerrado, la omisión coordinada, el usuario que vigila, k6 dentro del clúster y como cuello de botella, sus métricas en Prometheus, los dos tiempos de recuperación, la saturación y la calibración de la tasa |
| [chaos.md](chaos.md) | Los fallos del experimento con Chaos Mesh: un experimento como objeto, su controlador y su agente, hasta dónde llega, el pod-kill (E2) y el fallo gris (E2b), una ejecución con su fallo, qué cuenta como recuperación cuando no se sustituye ningún pod, y dónde no hace nada sin avisar |
| [argocd.md](argocd.md) | GitOps con Argo CD: qué son una aplicación, una app-of-apps y un ApplicationSet, qué dicen Synced y Healthy y qué no, qué deshace, qué borra y qué se le escapa, hasta dónde llega, por qué las herramientas siguen a git solas y los escenarios no, un Prometheus con solo lo que se lee, y lo que cuesta |
| [isolation.md](isolation.md) | El aislamiento del experimento (E3): el movimiento lateral y cómo se comprueba un «no», cómo reparte el kernel la CPU de un nodo, qué hacen los requests, los limits, un `LimitRange` y una quota con un vecino ruidoso, el vecino diseñado midiendo, el número que dice lo que costó, y dónde falla sin avisar |
| [pilot.md](pilot.md) | El piloto: la campaña entera en pequeño, por qué se repite una ejecución y en qué orden, cuándo una no vale, E1 y el precio de cada cosa, cuánto varía un número y cuántas rondas pide eso, qué hacen las horas, y los fallos del método que encontró |
| [analysis.md](analysis.md) | El análisis de la campaña: qué es un valor p, Mann-Whitney, TOST y Holm con un ejemplo pequeño, si los dos factores se mezclan, infinito para un número peor que cualquiera, qué dice el piloto de cada hipótesis, y qué pueden decir cinco rondas y dos no |
| [experiment.md](experiment.md) | El pipeline del experimento: una sesión de la campaña desde GitHub, una ronda en cada job, cómo entra cada uno en el clúster y dónde se guarda lo que midió, y cómo se prueba un workflow antes de que esté en `main` |
| [autoscaling.md](autoscaling.md) | El autoescalador de un Deployment, como demo fuera del experimento: qué lee y de dónde, una parte de lo que se reserva y el proxy en ella, lo tarde que llega, qué da cuando el freno está en otro sitio, y Argo CD peleándose con él |
| [ci.md](ci.md) | El CI de los diez servicios: una sola forma para cinco lenguajes, qué bloquea una pull request y qué informa, por qué no se guarda nada de lo que se compila, el último check, y dónde un CI está en verde sin haber comprobado nada |
| [ci-platform.md](ci-platform.md) | El CI de todo lo demás: las diez imágenes construidas una vez, probadas y analizadas, qué hace un CI con las vulnerabilidades, qué se puede saber de Kubernetes sin un clúster y qué no, y dónde está en verde cada herramienta sin haber mirado |
| [terraform.md](terraform.md) | La infraestructura en Azure, sin crearla: cómo piensa Terraform y qué es su estado, qué hay dentro de un clúster de AKS y por qué se paga, cómo entra GitHub sin contraseña, cómo se prueba una identidad y qué se escapa en un log público, qué se puede saber antes de que exista nada y qué no, qué no notó nadie cuando estaba roto, y dónde falla sin avisar |
| [azure-session.md](azure-session.md) | Una sesión en Azure, preparada en kind: qué puede ser distinto en un Kubernetes que lleva Microsoft, cómo saber que una red, un mesh y unas métricas funcionan y no solo están instalados, qué puede ensayar kind y qué no, cómo se prepara una sesión que cuesta dinero, qué se rompió y quién lo notó, y dónde un «sí» no ha mirado nada; y las dos sesiones, tal como fueron: qué contestó AKS, qué pone Microsoft en las máquinas, en qué se equivocaron los ensayos, y qué se arregló antes de la campaña |
| [cd.md](cd.md) | El CD: qué sale y cuándo, qué dice una firma y qué no, firmar sin clave, quién puede escribir y firmar, las imágenes de terceros, un registro público, y lo que le cuesta a un pod nuevo que se pida una firma |
