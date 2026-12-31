# El factor de seguridad

*[English](README.md)*

Todo lo que distingue a B de A, y a D de C. Pone a prueba **H1** (no hace la tienda más lenta ni más cara), **H2** (frena al intruso), **H3** (protege del vecino ruidoso) y **H4b** (cuánto alarga la recuperación).

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Junta los demás, y etiqueta el namespace para Pod Security y Kyverno |
| [`pod-security.yaml`](pod-security.yaml) | El pod sin token del API server, y con menos llamadas al sistema (seccomp) |
| [`resources.yaml`](resources.yaml) | Cuánta CPU y memoria reserva y puede usar cada servicio |
| [`quota-shop.yaml`](quota-shop.yaml) | Lo que recibe un contenedor que no lo dice, y lo máximo que puede pedir todo el namespace |
| [`netpol-deny-all.yaml`](netpol-deny-all.yaml) | Cierra la red: nadie habla con nadie |
| [`netpol-shop.yaml`](netpol-shop.yaml) | Abre quién puede llamar a quién, y a qué puerto |
| [`mtls-strict.yaml`](mtls-strict.yaml) | Rechaza cualquier llamada sin un certificado del mesh |
| [`authz-shop.yaml`](authz-shop.yaml) | Quién puede llamar a cada servicio, por la identidad de su certificado y no por su IP |

Las políticas de Kyverno son para todo el clúster, y están aparte: [`policies/`](../../policies/README.es.md).

Las órdenes de abajo son para el escenario D (`python3 argocd/scenario.py up boutique-d`); en B son las mismas. Las que llevan `--dry-run=server` solo preguntan al API server, y no crean nada.

## Los recursos

- **Request (reserva):** lo que pide el contenedor. Lo usan el **scheduler**, para buscar hueco en un nodo (no mira el uso real), y el **kernel**, para repartir la CPU cuando falta: quien reserva el doble recibe el doble.
- **Limit (techo):**
  - **De CPU:** una cuota de tiempo en cada periodo de 100 ms (500m son 50 ms). Quien la agota se queda parado hasta el siguiente: es el **throttling**. No da errores ni logs, solo páginas más lentas.
  - **De memoria:** si se supera, el kernel mata el proceso (`OOMKilled`).
- **Medidos en AKS** a una vez y media la tasa de la campaña ([ADR 0043](../../../docs/adr/0043-the-rate-and-the-limits-of-the-campaign.md)): cada servicio reserva lo que usa, y el límite deja sitio para los picos. **Un límite demasiado bajo parecería el coste de la seguridad** (fallo 58). Con estos, ningún contenedor está parado más del 1 % del tiempo.
- **LimitRange:** rellena lo que un contenedor no dice (reserva 100m y 64 MiB; límite 200m y 128 MiB) y rechaza al que pide más del máximo (1 CPU y 1 GiB). Es lo que le pone límite al vecino ruidoso.
- **ResourceQuota:** el techo de todo el namespace. Deja sitio para un pod más por Deployment y para los proxies de Istio. Con la quota justa, un pod nuevo esperaría a que el viejo terminara, y la recuperación mediría eso (fallo 6). Es la misma en B y D.
- **Clase QoS:** la pone Kubernetes según los requests y limits, y dice a quién se echa antes si un nodo se queda sin memoria: primero `BestEffort` (sin nada), luego `Burstable`, y al final `Guaranteed` (request igual a limit en todo). Aquí todos los pods son `Burstable`, también en A y C, porque el proxy sí declara los suyos. Solo A0 queda en `BestEffort`.

```sh
kubectl describe quota shop -n boutique-d          # lo usado y el máximo
kubectl describe limitrange shop -n boutique-d
kubectl get pods -n boutique-d -o custom-columns=POD:.metadata.name,QOS:.status.qosClass
```

El throttling se ve en Grafana, en el panel *Periods throttled by the CPU limit* de [Scenario](../../../observability/README.es.md#grafana).

## Lo que pasa un pod para entrar

Toda petición al API server pasa por tres fases:

1. **Autenticación,** quién eres: un certificado o Entra ID para las personas, y la **ServiceAccount** para los pods.
2. **Autorización (RBAC),** qué puedes hacer. **Deniega todo por defecto.** Un Role da permisos y un RoleBinding los asigna. Los servicios de la tienda no tienen ninguno, y en B y D el pod ni siquiera lleva su token (`automountServiceAccountToken: false`): en un pod comprometido, daría lo que permitiera su RBAC.
3. **Admisión,** si el objeto se acepta. Con un pod, en este orden:
   1. el **LimitRange** le pone los valores por defecto;
   2. **Istio** le añade el proxy, que desde aquí se revisa como un contenedor más;
   3. **Pod Security** comprueba que cumple el nivel `restricted`;
   4. **Kyverno** comprueba [sus políticas](../../policies/README.es.md);
   5. la **ResourceQuota** lo descuenta del cupo.

**Pod Security Admission (PSA)** es el control nativo de Kubernetes. Se activa con etiquetas en el namespace y tiene tres niveles: `privileged`, `baseline` y `restricted`, el más duro. Aquí se usa `restricted`, fijado a la versión `v1.36` para que las reglas no cambien solas. La base ya cumple casi todo; solo falta **seccomp** (`RuntimeDefault`), que filtra las llamadas al sistema.

```sh
kubectl run prueba --image=nginx -n boutique-d --dry-run=server                  # PSA lo rechaza, y dice los cuatro motivos
kubectl create deployment prueba --image=nginx -n boutique-d --dry-run=server    # PSA solo avisa; quien rechaza es Kyverno
kubectl auth can-i create pods -n boutique-d --as=system:serviceaccount:boutique-d:frontend      # no
```

La segunda enseña un detalle que engaña: **PSA solo rechaza pods.** Un Deployment que incumple se crea con un aviso, y es su ReplicaSet el que después no consigue crear los pods.

## Las tres capas de la red

Tres filtros seguidos entre pods que ya están dentro. En A y C no hay ninguno: cualquier pod lee los carritos de Redis, que no tiene contraseña.

| | NetworkPolicy | mTLS `STRICT` | AuthorizationPolicy |
|---|---|---|---|
| **Qué comprueba** | Las etiquetas del pod y el puerto del contenedor | Que quien llama tenga un certificado del mesh | Qué identidad lleva ese certificado |
| **Quién lo aplica** | Cilium, en el nodo | El proxy del destino | El proxy del destino |
| **Qué ve el que no pasa** | Silencio: los paquetes se tiran, y acaba el plazo | La conexión se corta al instante | Un 403, o la conexión cerrada |

- **NetworkPolicy.** Sin ninguna, un pod acepta todo. Aquí se parte de **bloqueo total** y se abre cada llamada **por los dos lados**, la salida de quien llama y la entrada de quien contesta: las reglas solo suman permisos. Tres detalles que fallan en silencio:
  - el puerto es el del contenedor, no el del Service (fallo 13);
  - hay que abrir también el DNS, istiod y Prometheus, o el pod no arranca o las consultas salen vacías (fallos 22 y 33);
  - `namespaceSelector` y `podSelector` bajo el mismo guion significan «y»; en guiones separados, «o».
- **mTLS `STRICT`.** Entre dos proxies el tráfico ya va cifrado en los 4 escenarios. `STRICT` añade **rechazar** a quien habla sin cifrar. El certificado lo firma istiod y lleva la identidad del pod (`spiffe://cluster.local/ns/<namespace>/sa/<nombre>`).
- **AuthorizationPolicy.** Parte de denegar todo y abre cada servicio solo a quien lo llama, por el nombre corto de su ServiceAccount, para que el mismo fichero valga en B y en D.

**Comprobarlo:** el servicio de correo no tiene por qué hablar con Redis. En D la NetworkPolicy tira sus paquetes, su proxy se cansa de esperar al segundo y corta la conexión (`Connection reset by peer`). La misma orden en `boutique-a` contesta `+PONG`:

```sh
kubectl exec -n boutique-d deploy/emailservice -c server -- python3 -c 'import socket; s=socket.create_connection(("redis-cart",6379),5); s.sendall(b"PING\r\n"); print(s.recv(20))'
kubectl get networkpolicy,peerauthentication,authorizationpolicy -n boutique-d
```

El experimento lo mide con un intruso ([`isolation/`](../../../isolation/README.es.md)).

### Hasta dónde llega

- **Un intruso sin proxy** lo frenan las tres capas, cada una por su cuenta.
- **Un intruso con proxy** (con la ServiceAccount `default`) pasa `STRICT`, porque tiene un certificado válido, pero lo paran las otras dos.
- **El límite real, el impostor:** un pod creado con la etiqueta y la ServiceAccount de `cartservice` pasa las tres y lee Redis. **La frontera de verdad es RBAC:** quién puede crear pods en el namespace.

Cómo se probó cada cosa, en las notas de [los recursos](../../../docs/notes/resources.md), [la red](../../../docs/notes/network.md), [la seguridad](../../../docs/notes/security.md) y [el mesh con ella](../../../docs/notes/mesh-security.md).
