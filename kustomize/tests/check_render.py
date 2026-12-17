#!/usr/bin/env python3
"""Check what each overlay of kustomize/overlays renders, not only that it builds.

Kustomize says nothing about a change that reaches fewer objects than meant, or more (faults 25 to
30 of docs/fault-catalog.md), so for each scenario this checks that each component reached every
object it should and no other, that every image is the expected one, and that no name inside an
object points at another namespace, that every port is one where somebody listens, and that every
pod of the shop goes to the app pool. Then it
compares the scenarios two by two: each factor must add exactly the same in both pairs that differ
by it (A to B as C to D, A to C as B to D), A0 must be A without the mesh, C' must be C without
the circuit breaker, and the staging of the CD must be B in another namespace, without Chaos Mesh nor the public
entrance, and with the test of the shop. It prints what each factor adds. Last, the base must render the shop by hand
of kubernetes-manifests/ without its requests and limits.

Run from the root of the repo: python3 kustomize/tests/check_render.py
It needs kubectl, and no cluster: kubectl kustomize renders each overlay, and kubectl label
--local turns its YAML into JSON (removing a label that isn't there, which changes nothing).
"""
import json
import os
import pathlib
import subprocess
import sys

KUSTOMIZE = pathlib.Path(__file__).resolve().parent.parent
OVERLAYS = KUSTOMIZE / "overlays"
MANIFESTS = KUSTOMIZE.parent / "kubernetes-manifests"

# The factors of each overlay. A new overlay must be added here, or the check fails.
SCENARIOS = {
    "a": {"mesh", "chaos"},
    "b": {"mesh", "chaos", "security"},
    "c": {"mesh", "chaos", "resilience", "circuit-breaker"},
    "d": {"mesh", "chaos", "security", "resilience", "circuit-breaker"},
    "a0": set(),
    "c-prime": {"mesh", "chaos", "resilience"},
    # The staging of the CD (ADR 0030): B, with the test of the shop as a hook of Argo CD, and nothing to break it.
    "staging": {"mesh", "security", "e2e"},
}

SERVICES = [
    "adservice", "cartservice", "checkoutservice", "currencyservice", "emailservice", "frontend",
    "paymentservice", "productcatalogservice", "recommendationservice", "shippingservice",
]
DEPLOYMENTS = SERVICES + ["redis-cart"]
REDIS_IMAGE = "redis:8.10.2-alpine@sha256:"
# The app pool of kind/cluster.yaml (Task 7 in AKS): the taint keeps off every pod that doesn't
# tolerate it, and the label is where the nodeSelector sends the shop. A toleration with "Exists"
# would let the shop onto the carga pool too.
APP_POOL = {
    "nodeSelector": {"pool": "app"},
    "tolerations": [{"key": "pool", "operator": "Equal", "value": "app", "effect": "NoSchedule"}],
}
PSA = {
    f"pod-security.kubernetes.io/{mode}{suffix}": value
    for mode in ("enforce", "warn", "audit")
    for suffix, value in (("", "restricted"), ("-version", "v1.36"))
}

errors = []


def check(ok, scenario, message):
    if not ok:
        errors.append(f"{scenario}: {message}")


def render(path):
    """The objects a kustomization renders, as dicts, keyed by kind and name."""
    built = subprocess.run(["kubectl", "kustomize", str(path)], capture_output=True, text=True)
    if built.returncode:
        sys.exit(f"{path}: kubectl kustomize failed\n{built.stderr}")
    return to_objects(built.stdout)


def to_objects(yaml):
    """YAML objects as dicts, keyed by kind and name."""
    env = dict(os.environ, KUBECONFIG=os.devnull)
    out = subprocess.run(["kubectl", "label", "--local", "-f", "-", "render-check-", "-o", "json"],
                         input=yaml, check=True, capture_output=True, text=True, env=env).stdout
    objects, decoder, i = {}, json.JSONDecoder(), 0
    while True:
        while i < len(out) and out[i].isspace():
            i += 1
        if i == len(out):
            return objects
        obj, i = decoder.raw_decode(out, i)
        objects[f"{obj['kind']}/{obj['metadata']['name']}"] = obj


def of_kind(objects, kind):
    return {key.split("/", 1)[1]: obj for key, obj in objects.items() if obj["kind"] == kind}


def pod(deployment):
    return deployment["spec"]["template"]["spec"]


def containers(deployment):
    return pod(deployment)["containers"]


def check_scenario(name, objects, factors):
    ns = f"boutique-{name}"
    namespaces = of_kind(objects, "Namespace")
    check(list(namespaces) == [ns], name, f"one Namespace, {ns}, not {list(namespaces)}")
    labels = namespaces.get(ns, {}).get("metadata", {}).get("labels", {})
    for key, obj in objects.items():
        if obj["kind"] != "Namespace":
            check(obj["metadata"].get("namespace") == ns, name, f"{key} not in {ns}")

    # Chaos Mesh only breaks the pods of a namespace with this annotation: the four scenarios and C',
    # never A0. Without it, an experiment does nothing (fault 39).
    inject = namespaces.get(ns, {}).get("metadata", {}).get("annotations", {})
    check((inject.get("chaos-mesh.org/inject") == "enabled") == ("chaos" in factors), name,
          f"namespace {'closed to' if 'chaos' in factors else 'open to'} Chaos Mesh")

    # The base: eleven Deployments, each with the image of its service. In kind, the images
    # loaded into the nodes; in AKS (Task 10), the component of ACR changes what is expected here.
    deployments = of_kind(objects, "Deployment")
    check(sorted(deployments) == sorted(DEPLOYMENTS), name, f"Deployments {sorted(deployments)}")
    for dep_name, dep in deployments.items():
        # A patch with a container misspelled adds a container (fault 26).
        names = [c["name"] for c in containers(dep) + pod(dep).get("initContainers", [])]
        check(names == (["redis"] if dep_name == "redis-cart" else ["server"]), name,
              f"{dep_name}: containers {names} (fault 26)")
        for field, value in APP_POOL.items():
            check(pod(dep).get(field) == value, name,
                  f"{dep_name}: {field} {pod(dep).get(field)}, not the app pool (fault 32)")
        for c in containers(dep) + pod(dep).get("initContainers", []):
            image = c.get("image", "<none>")
            if dep_name == "redis-cart":
                check(image.startswith(REDIS_IMAGE), name, f"{dep_name}/{c['name']}: image {image}")
            else:
                check(image == f"boutique/{dep_name}:local", name,
                      f"{dep_name}/{c['name']}: image {image} (fault 25)")
                check(c.get("imagePullPolicy") == "Never", name, f"{dep_name}: pulls its image")

    # No label in a selector: that of a Deployment can't change once it exists, and that of a Service
    # can, so a new label leaves the Services without pods (faults 27 and 44).
    for dep_name, dep in deployments.items():
        check(dep["spec"]["selector"] == {"matchLabels": {"app": dep_name}}, name,
              f"{dep_name}: selector {dep['spec']['selector']} (fault 27)")
    for svc_name, svc in of_kind(objects, "Service").items():
        check(svc["spec"].get("selector") == {"app": svc_name}, name,
              f"Service {svc_name}: selector {svc['spec'].get('selector')} (fault 27)")

    # Each port is one where the pod listens: that of a Service, those of a NetworkPolicy, which are the ports of
    # the pods and not of the Services (fault 13), and those of the addresses that the services are given. A wrong
    # one is a valid number, and only whoever calls notices.
    ports = {d: {p["containerPort"] for c in containers(dep) for p in c.get("ports", [])}
             for d, dep in deployments.items()}
    services = of_kind(objects, "Service")
    for svc_name, svc in services.items():
        for port in svc["spec"]["ports"]:
            target = port.get("targetPort", port["port"])
            check(target in ports.get(svc_name, ()), name,
                  f"Service {svc_name}: nothing listens on {target} in its pods")
    for dep_name, dep in deployments.items():
        for env in (e for c in containers(dep) for e in c.get("env", [])):
            host, _, port = env.get("value", "").partition(":")
            if host in DEPLOYMENTS or env["name"].endswith("_ADDR"):
                there = services.get(host, {"spec": {"ports": []}})["spec"]["ports"]
                check(port in [str(p["port"]) for p in there], name,
                      f"{dep_name}: {env['name']} is {env.get('value')}, and no Service is there")
    for pol_name, policy in of_kind(objects, "NetworkPolicy").items():
        spec = policy["spec"]
        mine = spec["podSelector"].get("matchLabels", {}).get("app")
        rules = [(mine, r) for r in spec.get("ingress", [])]
        rules += [(to.get("podSelector", {}).get("matchLabels", {}).get("app"), r)
                  for r in spec.get("egress", []) for to in r.get("to", []) if "namespaceSelector" not in to]
        for app, rule in rules:
            for port in rule.get("ports", []) if app else []:
                # 15090 is where the proxy of the mesh gives its metrics, in any pod that has one: the Job of the test too.
                proxy = {15090} if "mesh" in factors else set()
                check(port["port"] in ports.get(app, set()) | proxy, name,
                      f"NetworkPolicy {pol_name}: {app} doesn't listen on {port['port']} (fault 13)")

    # The only way in from outside the cluster is the public entrance (Task 10), and k6 goes to the
    # ClusterIP of frontend. In kind, a Service that asks for a load balancer never gets one, and
    # Argo CD never gives the scenario as healthy (fault 43).
    public = [s for s, obj in of_kind(objects, "Service").items()
              if obj["spec"].get("type", "ClusterIP") != "ClusterIP"]
    check(not public, name, f"Services open to the outside: {public}")

    # The mesh: the proxy in every pod of the namespace, and 1 s per call to the catalog.
    istio = [key for key, obj in objects.items() if ".istio.io/" in obj["apiVersion"]]
    if "mesh" in factors:
        check(labels.get("istio-injection") == "enabled", name, "namespace without injection")
        vs = of_kind(objects, "VirtualService").get("productcatalogservice", {}).get("spec", {})
        check(vs.get("hosts") == ["productcatalogservice"], name, "deadline of the catalog: hosts")
        check(vs.get("http", [{}])[0].get("timeout") == "1s", name, "deadline of the catalog: 1s")
    else:
        check("istio-injection" not in labels, name, "namespace labeled for Istio")
        check(not istio, name, f"Istio objects without the mesh: {istio}")
    for vs_name, vs in of_kind(objects, "VirtualService").items():
        check(all("retries" not in route for route in vs["spec"].get("http", [])), name,
              f"VirtualService {vs_name} brings retries back (fault 19)")
    for dr_name, dr in of_kind(objects, "DestinationRule").items():
        check("tls" not in json.dumps(dr["spec"]), name,
              f"DestinationRule {dr_name} sets tls (fault 23)")
    # Kustomize sets the namespace of each object, never a name inside it (fault 28).
    for key in istio:
        spec = json.dumps(objects[key]["spec"])
        check("boutique" not in spec and "/ns/" not in spec and ".svc" not in spec, name,
              f"{key} names a namespace inside it (faults 24 and 28)")

    # Security: the labels of the namespace, the pod side and requests and limits in every
    # Deployment, the NetworkPolicies, LimitRange and quota, STRICT and who may call whom.
    policies = {kind: of_kind(objects, kind) for kind in (
        "NetworkPolicy", "LimitRange", "ResourceQuota", "PeerAuthentication",
        "AuthorizationPolicy")}
    if "security" in factors:
        check(labels.get("security") == "on" and all(labels.get(k) == v for k, v in PSA.items()),
              name, "namespace without the labels of Pod Security and Kyverno")
        for dep_name, dep in deployments.items():
            check(pod(dep).get("automountServiceAccountToken") is False, name,
                  f"{dep_name} mounts its token")
            check(pod(dep).get("securityContext", {}).get("seccompProfile", {}).get("type")
                  == "RuntimeDefault", name, f"{dep_name} without seccomp")
            for c in containers(dep):
                res = c.get("resources", {})
                check(all(r in res.get(t, {}) for t in ("requests", "limits")
                          for r in ("cpu", "memory")), name,
                      f"{dep_name}/{c['name']} without requests and limits (fault 29)")
        netpols = policies["NetworkPolicy"]
        # The Job of the test of the shop brings its own, to get to frontend through the deny-all.
        check({"deny-all", "allow-dns", "allow-istiod", "allow-prometheus"} | set(DEPLOYMENTS)
              | ({"e2e"} if "e2e" in factors else set()) == set(netpols), name,
              f"NetworkPolicies {sorted(netpols)}")
        check(list(policies["LimitRange"]) == ["shop"], name, "LimitRange")
        check(list(policies["ResourceQuota"]) == ["shop"], name, "ResourceQuota")
        peer = policies["PeerAuthentication"].get("default", {}).get("spec", {})
        check(peer.get("mtls", {}).get("mode") == "STRICT", name, "mTLS STRICT")
        check({"allow-nothing"} | set(DEPLOYMENTS) == set(policies["AuthorizationPolicy"]), name,
              f"AuthorizationPolicies {sorted(policies['AuthorizationPolicy'])}")
    else:
        check(not any(k == "security" or k.startswith("pod-security") for k in labels), name,
              "namespace with the labels of the security factor")
        for dep_name, dep in deployments.items():
            for c in containers(dep):
                check("resources" not in c, name,
                      f"{dep_name}/{c['name']} has requests or limits without the security factor")
        for kind, objs in policies.items():
            check(not objs, name, f"{kind} without the security factor: {sorted(objs)}")

    # The test of the shop, only in the staging: a hook that Argo CD runs once the rest is synced and healthy, and
    # whose failure is that of the sync. Without the annotation it would be one more object, run at once, against a
    # shop that isn't up yet; and nothing would wait for it.
    jobs = of_kind(objects, "Job")
    check(sorted(jobs) == (["e2e"] if "e2e" in factors else []), name, f"Jobs {sorted(jobs)}")
    for job in jobs.values():
        hook = job["metadata"].get("annotations", {})
        check(hook.get("argocd.argoproj.io/hook") == "PostSync", name, "the test of the shop isn't a hook PostSync")
        check(hook.get("argocd.argoproj.io/hook-delete-policy") == "BeforeHookCreation", name,
              "the Job of the test of the shop doesn't stay until the next sync, to read its log")

    # Resilience: two replicas, the spread, the pause and the startup probe for the ten services
    # that keep no state, never for redis-cart; a PDB for each of the ten.
    pdbs = of_kind(objects, "PodDisruptionBudget")
    redis = deployments.get("redis-cart", {"spec": {"template": {"spec": {"containers": []}}}})
    check(redis["spec"].get("replicas", 1) == 1, name, "redis-cart with more than one replica "
          "(fault 30)")
    check(all("lifecycle" not in c for c in containers(redis)), name, "redis-cart with a pause")
    for svc in SERVICES:
        dep = deployments.get(svc)
        if dep is None:
            continue
        server = containers(dep)[0]
        has = {
            "two replicas": dep["spec"].get("replicas") == 2,
            "spread": bool(pod(dep).get("topologySpreadConstraints")),
            "pause": server.get("lifecycle", {}).get("preStop", {}).get("sleep", {})
            .get("seconds") == 5,
            "startup probe": server.get("startupProbe", {}).get("periodSeconds") == 1,
        }
        for what, ok in has.items():
            check(ok == ("resilience" in factors), name,
                  f"{svc}: {what} {'missing' if 'resilience' in factors else 'without resilience'}")
        if "resilience" in factors:
            check(all("initialDelaySeconds" not in server.get(p, {})
                      for p in ("readinessProbe", "livenessProbe")), name,
                  f"{svc}: initial delay left with the startup probe")
    check(sorted(pdbs) == (sorted(SERVICES) if "resilience" in factors else []), name,
          f"PodDisruptionBudgets {sorted(pdbs)}")
    breaker = of_kind(objects, "DestinationRule").get("productcatalogservice")
    check((breaker is not None) == ("circuit-breaker" in factors), name,
          f"circuit breaker {'missing' if 'circuit-breaker' in factors else 'present'}")
    if breaker:
        check(breaker["spec"].get("host") == "productcatalogservice"
              and "outlierDetection" in breaker["spec"].get("trafficPolicy", {}), name,
              "circuit breaker of the catalog")


def leaves(value, path=""):
    """Every leaf of a JSON value, by path; list items with a name are keyed by it."""
    if isinstance(value, dict):
        if not value:
            yield path, {}
        for k, v in value.items():
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        if not value:
            yield path, []
        for i, v in enumerate(value):
            key = v["name"] if isinstance(v, dict) and "name" in v else i
            yield from leaves(v, f"{path}[{key}]")
    else:
        yield path, value


def normalize(objects, name):
    """The objects with the namespace of the scenario replaced, to compare two scenarios."""
    text = json.dumps(objects).replace(f'"boutique-{name}"', '"<ns>"')
    return {key.replace(f"/boutique-{name}", "/<ns>"): obj for key, obj in json.loads(text).items()}


def difference(old, new):
    """What new adds to old: objects added and removed, and the leaves that changed in each."""
    changed = {}
    for key in old.keys() & new.keys():
        a, b = dict(leaves(old[key])), dict(leaves(new[key]))
        diff = {p: (a.get(p), b.get(p)) for p in a.keys() | b.keys() if a.get(p) != b.get(p)}
        if diff:
            changed[key] = diff
    return {
        "added": {key: new[key] for key in new.keys() - old.keys()},
        "removed": sorted(old.keys() - new.keys()),
        "changed": changed,
    }


SUBTREES = ("resources", "startupProbe", "topologySpreadConstraints", "lifecycle",
            "seccompProfile", "initialDelaySeconds")


def summary(diff):
    """A few lines that say what a difference adds, by kind of object and field."""
    lines = []
    added = {}
    for key in diff["added"]:
        added.setdefault(key.split("/")[0], []).append(key.split("/", 1)[1])
    if added:
        kinds = [f"{kind} x{len(names)}" if len(names) > 1 else f"{kind} {names[0]}"
                 for kind, names in sorted(added.items())]
        lines.append("  + " + ", ".join(kinds))
    if diff["removed"]:
        lines.append("  - " + ", ".join(diff["removed"]))
    fields = {}
    for key, paths in diff["changed"].items():
        kind = key.split("/")[0]
        for path in paths:
            for sub in SUBTREES:
                if f".{sub}" in path:
                    path = path[:path.index(f".{sub}") + len(sub) + 1]
                    break
            if ".labels." in path:
                path = path[:path.index(".labels.") + len(".labels")]
            path = path.replace("spec.template.spec.", "pod.")
            for c in ("server", "redis"):
                path = path.replace(f"containers[{c}]", "containers[*]")
            fields.setdefault((kind, path), set()).add(key)
    for (kind, path), keys in sorted(fields.items()):
        lines.append(f"  ~ {kind} x{len(keys)}: {path}")
    return "\n".join(lines) or "  (nothing)"


def main():
    names = sorted(p.name for p in OVERLAYS.iterdir() if (p / "kustomization.yaml").exists())
    unknown = set(names) ^ set(SCENARIOS)
    if unknown:
        sys.exit(f"overlays and SCENARIOS of {__file__} differ: {sorted(unknown)}")
    rendered = {}
    for name in names:
        rendered[name] = render(OVERLAYS / name)
        check_scenario(name, rendered[name], SCENARIOS[name])
        print(f"{name}: {len(rendered[name])} objects")
    norm = {name: normalize(objs, name) for name, objs in rendered.items()}

    pairs = {
        "security": [("a", "b"), ("c", "d")],
        "resilience": [("a", "c"), ("b", "d")],
        "mesh and chaos": [("a0", "a")],
        "circuit breaker": [("c-prime", "c")],
    }
    # The staging is B in its own namespace: without the annotation of Chaos Mesh nor the ReferenceGrant of the public
    # entrance, and with the test of the shop. Anything else would be trying something that isn't B.
    diff = difference(norm["b"], norm["staging"])
    added = sorted(k.split("/")[0] for k in diff["added"])
    check(added == ["ConfigMap", "Job", "NetworkPolicy"], "staging", f"B to the staging adds {added}")
    check(diff["removed"] == ["ReferenceGrant/entrance"], "staging", f"B to the staging takes away {diff['removed']}")
    check(list(diff["changed"]) == ["Namespace/<ns>"] and list(diff["changed"]["Namespace/<ns>"])
          == ["metadata.annotations.chaos-mesh.org/inject"], "staging", f"B to the staging changes {diff['changed']}")
    print(f"\nstaging (B to the staging):\n{summary(diff)}")
    for factor, pair_list in pairs.items():
        diffs = [difference(norm[x], norm[y]) for x, y in pair_list]
        label = " and ".join(f"{x.upper()} to {y.upper()}" for x, y in pair_list)
        print(f"\n{factor} ({label}):\n{summary(diffs[0])}")
        for (x, y), diff in zip(pair_list[1:], diffs[1:]):
            check(diff == diffs[0], factor,
                  f"{x.upper()} to {y.upper()} adds something else than "
                  f"{pair_list[0][0].upper()} to {pair_list[0][1].upper()}:\n{summary(diff)}")
    # The base is the shop by hand without the requests and limits of its containers: a change in
    # one of them goes to the other too.
    base = render(KUSTOMIZE / "base")
    manifests = to_objects("".join(f"---\n{f.read_text()}" for f in sorted(MANIFESTS.glob("*.yaml"))))
    for dep in of_kind(manifests, "Deployment").values():
        for c in containers(dep):
            c.pop("resources", None)
    for key in sorted(base.keys() | manifests.keys()):
        check(base.get(key) == manifests.get(key), "base",
              f"{key} differs from kubernetes-manifests/ beyond its requests and limits")
    print(f"\nbase: {len(base)} objects, the same as kubernetes-manifests/ without requests and "
          "limits")

    if errors:
        print("\nFAILED:\n" + "\n".join(errors))
        sys.exit(1)
    print("\nEvery overlay renders what its factors say.")


if __name__ == "__main__":
    main()
