# The pieces of the entrance

*[Español](README.es.md)*

The objects of the public entrance. How a request goes through them: [`entrance/`](../README.md#how-a-request-gets-to-the-shop).

| File | What it is |
|---|---|
| [`gateway.yaml`](gateway.yaml) | The door: a proxy of Istio that listens by HTTP and by HTTPS |
| [`routes.yaml`](routes.yaml) | What comes by HTTPS goes to the `frontend` of production; what comes by HTTP is sent to HTTPS |
| [`certificates.yaml`](certificates.yaml) | Who signs the certificate: Let's Encrypt in AKS, and a test authority in kind |
