# The scenarios and production

*[Español](README.es.md)*

Which shops there may be. What each one is made of is in [`kustomize/overlays/`](../../../kustomize/overlays/README.md).

| File | What it is |
|---|---|
| [`scenarios.yaml`](scenarios.yaml) | One application for each scenario, and one for the staging. They don't follow git by themselves: [`scenario.py`](../../scenario.py) deploys one when a run asks for it |
| [`production.yaml`](production.yaml) | Production and its public entrance, only while `production` is `true`. These two do follow git |
