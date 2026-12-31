# Las políticas de Kyverno

*[English](README.md)*

[Kyverno](https://kyverno.io) es un programa al que el API server consulta antes de aceptar un pod (un **webhook**). Comprueba lo que Pod Security no cubre. Las políticas se instalan una sola vez para todo el clúster, y solo actúan en los namespaces con la etiqueta `security=on`: B, D, producción y el staging. Por A y C ni se le pregunta.

| Archivo | Qué es |
|---|---|
| [`kyverno-policies.yaml`](kyverno-policies.yaml) | Las tres primeras de abajo |
| [`verify-images.yaml`](verify-images.yaml) | La de la firma |
| [`kustomization.yaml`](kustomization.yaml) | Junta los dos. Lo aplica Argo CD |

| Política | Qué pide a cada pod | Por qué |
|---|---|---|
| `require-requests-limits` | Cada contenedor dice cuánta CPU y memoria reserva y puede usar | Sin eso, un vecino ruidoso no tiene freno |
| `require-image-digest` | Cada imagen va por **digest**, la huella de su contenido (`@sha256:…`) | Una etiqueta como `v1` se puede mover a otra imagen; un digest, no |
| `disallow-token-automount` | El pod no lleva el token de su ServiceAccount | En un pod comprometido, sería una llave del API server |
| `require-signature` | Cada imagen tiene la firma del CD de `main` ([qué dice esa firma](../../ci/README.es.md#la-firma)) | Solo corre lo que el proyecto construyó, probó y analizó |

## Decisiones

- **`validationActions: [Deny]`:** rechaza, en vez de solo avisar.
- **`failurePolicy: Fail`:** si Kyverno no contesta, el pod no entra. Con `Ignore` entraría sin revisar, y se quedaría corriendo. El precio es que, con Kyverno caído, no se recupera ningún pod de B ni de D (fallo 18). Por eso en AKS tiene tres copias.
- **La firma se pide a toda imagen de todo contenedor,** también a los de arranque. Con los ejemplos de la documentación, el proxy de Istio, que va entre ellos, entraba sin firma (fallo 61).
- **30 s de plazo para la firma.** La primera vez que ve una imagen, Kyverno tarda 4-6 s, y después ~2 ms. Con los 10 s de las otras políticas, un pod con dos imágenes nuevas se rechazaba (fallo 62).
- **Es lo que mide H4b:** cuánto retrasa la seguridad a un pod nuevo. 0 en A y C, milisegundos en kind, y 4-6 s en AKS si le toca una copia que no ha visto la imagen. Se mide tal cual, porque es lo que paga un clúster real con firma.
- **También mira la plantilla de cada Deployment,** así que uno mal hecho se rechaza al aplicarlo, y no cuando intenta crear los pods.
- **Nunca se escala Kyverno a 0:** borraría sus webhooks y todo entraría sin revisar.

## Mirarlo

```sh
kubectl get validatingpolicies,imagevalidatingpolicies       # las cuatro, READY true
kubectl get pods -n kyverno
kubectl get policyreports -n boutique-d                      # quién cumple en un escenario: PASS y FAIL
```

**Ver un rechazo.** No crea nada, solo pregunta:

```sh
kubectl create deployment prueba --image=nginx -n boutique-d --dry-run=server
```

`denied the request: Policy require-signature failed: image nginx does not have a digest`. La misma orden en `boutique-a` la acepta.

**Sin clúster,** el CI comprueba que las políticas dejan entrar a los pods de B y D, y que rechazan uno malo ([`ci/refused-pod.yaml`](../../ci/refused-pod.yaml)).
