# El factor de seguridad

*[English](README.md)*

Todo lo que distingue a B de A, y a D de C.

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
