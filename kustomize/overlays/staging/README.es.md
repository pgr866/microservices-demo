# El staging

*[English](README.md)*

Donde el CD prueba sus imágenes nuevas antes que producción: el escenario B sin Chaos Mesh, en el namespace `boutique-staging`. Su job lo despliega, mira sus pruebas y lo borra ([`ci/`](../../../ci/README.es.md#el-staging)).

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | La base, los componentes `mesh` y `security`, las pruebas de la tienda ([`e2e/`](../../../e2e/README.es.md)), y menos CPU, para caber al lado de producción |
| [`namespace.yaml`](namespace.yaml) | Su namespace. Al borrarlo se borra todo lo que tiene dentro |
