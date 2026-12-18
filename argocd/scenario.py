#!/usr/bin/env python3
"""Deploy a scenario with Argo CD for a run, take it down, and say whether it is what git says.

The ApplicationSet (scenarios/templates/scenarios.yaml) writes one application per scenario that deploys
nothing by itself: this script asks for it, with kubectl alone, and waits (README.md, ADR 0008).

up      the scenario from scratch, at the commit its branch or tag has now: first what it needs (Istio,
        Kyverno and its policies, and the other tools), synced and healthy; then, if it was already there,
        down, so that it starts with an empty Redis; then the sync, and the wait until it is healthy.
down    deletes its application, which deletes the shop with its namespace, and waits until everything is
        gone and the application is written again, empty.
check   whether the scenario is what git says, and nothing has touched it since it was deployed. Synced and
        Healthy aren't enough: Argo CD only compares the fields that git has, and calls healthy a shop
        with no replicas or without the mesh (faults 43 and 48 of docs/fault-catalog.md). So also: no
        Deployment changed since it was created, every replica available, the proxy in every pod of a
        namespace of the mesh, no pod running that isn't of the shop, and, with --since, no sync of anything
        since then.

    python3 argocd/scenario.py up boutique-a
    python3 argocd/scenario.py check boutique-a [--since 2026-12-02T10:00:00Z] [--out results/a-1/scenario.json]
    python3 argocd/scenario.py down boutique-a

k6/run.sh calls check before and after each run. Exit code 1, and NOT VALID with the reason, if something is
wrong. Only the standard library of Python, and kubectl on the cluster.
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys
import time

ARGOCD = "argocd"
# What the scenarios need: the applications that must be there, synced and healthy, before one goes up. The
# same for every scenario, also for those that don't use it all, as they are all measured in one cluster.
NEEDED = {"istio-base", "istio-cni", "istiod", "kyverno", "kyverno-policies",
          "kube-prometheus-stack", "observability", "chaos-mesh", "k6"}
TOOLS_TIMEOUT = 300     # s for what it needs, if the session has just started
REFRESH_TIMEOUT = 90    # s for Argo CD to ask git
SYNC_TIMEOUT = 120      # s to apply the objects: it takes 1 or 2
READY_TIMEOUT = 300     # s until every pod is ready: 20 to 45 in kind with the images there
DOWN_TIMEOUT = 240      # s to delete the namespace: 14 to 32 in kind


class Problem(Exception):
    pass


def kubectl(*args, check=True):
    done = subprocess.run(["kubectl", *args], capture_output=True, text=True)
    if check and done.returncode:
        raise Problem(f"kubectl {' '.join(args[:4])}: {done.stderr.strip()}")
    return done.stdout


def get(*args):
    """An object, or a list of them; None if it isn't there."""
    out = kubectl("get", *args, "--ignore-not-found", "-o", "json")
    return json.loads(out) if out.strip() else None


def every(*args):
    """A list of objects, empty if there are none: with --ignore-not-found kubectl prints nothing for an empty list, and get
    would take it for a list that isn't there (fault 68)."""
    return json.loads(kubectl("get", *args, "-o", "json"))["items"]


def application(name):
    app = get("application.argoproj.io", name, "-n", ARGOCD)
    if app is None:
        raise Problem(f"no application {name} in {ARGOCD}: is argocd/scenarios.yaml applied? (argocd/README.md)")
    return app


def patch(name, value):
    kubectl("patch", "application.argoproj.io", name, "-n", ARGOCD, "--type", "merge", "-p", json.dumps(value))


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def state(app):
    """Its sync, its health and the commit it was last compared with."""
    status = app.get("status", {})
    return (status.get("sync", {}).get("status", "Unknown"), status.get("health", {}).get("status", "Unknown"),
            status.get("sync", {}).get("revision", ""))


def last_sync(app):
    """When its last sync started, which tells one from the next."""
    return app.get("status", {}).get("operationState", {}).get("startedAt")


def why(app):
    """What Argo CD says is wrong, if it says anything."""
    status = app.get("status", {})
    said = [c["message"] for c in status.get("conditions", [])]
    said.append(status.get("health", {}).get("message", ""))
    if status.get("operationState", {}).get("phase") in ("Failed", "Error"):
        said.append(status["operationState"].get("message", ""))
    return "; ".join(m for m in said if m)[:400] or "Argo CD gives no reason"


def poll(timeout, what, every=1):
    """Calls what() until it gives something true or the time is up; the last answer."""
    deadline = time.time() + timeout
    while not (answer := what()) and time.time() < deadline:
        time.sleep(every)
    return answer


def missing_tools():
    """What the scenarios need and isn't there, synced and healthy."""
    apps = {a["metadata"]["name"]: a for a in every("applications.argoproj.io", "-n", ARGOCD)}
    problems = [f"{name}, which the scenarios need, isn't there" for name in sorted(NEEDED - apps.keys())]
    for name in sorted(NEEDED & apps.keys()):
        sync, health, _ = state(apps[name])
        if (sync, health) != ("Synced", "Healthy"):
            problems.append(f"{name}, which the scenarios need, is {sync} and {health}: {why(apps[name])}")
    return problems


def production():
    """The scenario that plays production in the session that is open: it follows git by itself (ADR 0029). Nothing, if
    there is none or no session."""
    app = get("application.argoproj.io", "scenarios", "-n", ARGOCD) or {}
    parameters = app.get("spec", {}).get("source", {}).get("helm", {}).get("parameters", [])
    named = next((p.get("value", "") for p in parameters if p["name"] == "production"), "")
    # And any scenario that Argo CD would sync by itself, whatever the parameter says: it would be the same.
    following = sorted(a["metadata"]["name"] for a in every("applications.argoproj.io", "-n", ARGOCD)
                       if a["metadata"]["name"].startswith("boutique-") and "automated" in (a["spec"].get("syncPolicy") or {}))
    return ", ".join(dict.fromkeys([named] * bool(named) + following))


def not_production(namespace):
    if namespace in production().split(", "):
        raise Problem(f"{namespace} plays production: Argo CD keeps it as git says by itself, and would deploy it again "
                      "whatever this did (argocd/session.sh production none)")


def proxies(pod):
    spec = pod["spec"]
    return [c["name"] for c in spec.get("initContainers", []) + spec["containers"] if c["name"] == "istio-proxy"]


def untouched(namespace):
    """What Argo CD doesn't see: what was changed by hand where git says nothing, and pods without the mesh."""
    problems = []
    ns = get("namespace", namespace)
    if ns is None:
        return [f"{namespace} isn't deployed"]
    deployments = every("deployments", "-n", namespace)
    if not deployments:
        return [f"{namespace} has no Deployment"]
    for d in deployments:
        name, status = d["metadata"]["name"], d.get("status", {})
        # The API server adds 1 to the generation with each change of the spec, whoever makes it and
        # whatever the field: one that was created and never changed is at 1.
        if d["metadata"]["generation"] != 1:
            problems.append(f"{name} was changed {d['metadata']['generation'] - 1} times since it was created")
        wanted = d["spec"].get("replicas", 1)
        if not wanted or status.get("availableReplicas", 0) != wanted or status.get("replicas", 0) != wanted:
            problems.append(f"{name} has {status.get('availableReplicas', 0)} replicas available of {wanted}")
    # Those of the shop belong each to a ReplicaSet. Any other is a test: if it is still running, a load or the
    # noisy neighbor of E3, it is measured with the shop.
    pods = every("pods", "-n", namespace)
    shop = [p for p in pods if any(o["kind"] == "ReplicaSet" for o in p["metadata"].get("ownerReferences", []))]
    others = [p["metadata"]["name"] for p in pods if p not in shop and p["status"].get("phase") not in ("Succeeded", "Failed")]
    if others:
        problems.append(f"it has pods that aren't of the shop: {', '.join(others)}")
    if ns["metadata"].get("labels", {}).get("istio-injection") == "enabled":
        bare = [p["metadata"]["name"] for p in shop if "deletionTimestamp" not in p["metadata"] and not proxies(p)]
        if bare:
            problems.append(f"{len(bare)} pods without the proxy of the mesh, in a namespace that asks for it "
                            f"({', '.join(bare[:3])}...): they were created without istiod (fault 48)")
    return problems


def synced_since(since):
    """The applications that Argo CD synced since a moment: nothing may change during a run."""
    late = []
    for app in every("applications.argoproj.io", "-n", ARGOCD):
        op = app.get("status", {}).get("operationState", {})
        if "operation" in app or (op and when(op.get("finishedAt") or op["startedAt"]) >= when(since)):
            late.append(app["metadata"]["name"])
    return late


def check(namespace, since=None):
    app = application(namespace)
    sync, health, revision = state(app)
    problems = []
    if (sync, health) != ("Synced", "Healthy"):
        problems.append(f"the application {namespace} is {sync} and {health}: {why(app)}")
    problems += untouched(namespace)
    if since:
        problems += [f"Argo CD synced {name} during the run" for name in synced_since(since)]
    deployed = app.get("status", {}).get("operationState", {})
    return {"namespace": namespace, "commit": revision, "branch_or_tag": app["spec"]["source"]["targetRevision"],
            "sync": sync, "health": health, "deployed": deployed.get("finishedAt"), "problems": problems}


def down(namespace):
    """Delete the application, and with it the shop; the new, empty application."""
    not_production(namespace)
    uid = application(namespace)["metadata"]["uid"]
    started = time.time()
    kubectl("delete", "application.argoproj.io", namespace, "-n", ARGOCD, f"--timeout={DOWN_TIMEOUT}s")

    def empty():
        app = get("application.argoproj.io", namespace, "-n", ARGOCD)
        return app if app and app["metadata"]["uid"] != uid and state(app)[1] == "Missing" else None

    if not poll(60, lambda: get("namespace", namespace) is None):
        raise Problem(f"{namespace} is still there after deleting its application: what was there hadn't been "
                      f"deployed by Argo CD (kubectl delete namespace {namespace})")
    app = poll(60, empty)
    if not app:
        raise Problem(f"the ApplicationSet hasn't written {namespace} again")
    print(f"{namespace}: down in {time.time() - started:.0f} s", flush=True)
    return app


def up(namespace):
    """Deploy the scenario from nothing, at the commit its branch or tag has now."""
    not_production(namespace)
    app = application(namespace)
    poll(TOOLS_TIMEOUT, lambda: not missing_tools(), every=5)
    if problems := missing_tools():
        raise Problem("; ".join(problems))
    if get("namespace", namespace):
        app = down(namespace)

    # Ask git now: what Argo CD knows can be 3 min old. It takes the annotation off once it has compared.
    patch(namespace, {"metadata": {"annotations": {"argocd.argoproj.io/refresh": "normal"}}})
    if not poll(REFRESH_TIMEOUT, lambda: "argocd.argoproj.io/refresh"
                not in application(namespace)["metadata"].get("annotations", {})):
        raise Problem(f"Argo CD didn't compare {namespace} with git in {REFRESH_TIMEOUT} s: {why(application(namespace))}")
    app = application(namespace)
    sync, _, revision = state(app)
    if sync == "Unknown" or not revision:
        raise Problem(f"Argo CD can't read {namespace} from git: {why(app)}")

    started = time.time()
    before = last_sync(app)
    patch(namespace, {"operation": {"initiatedBy": {"username": "scenario.py"},
                                    "sync": {"revision": revision, "prune": True}}})

    def finished():
        app = application(namespace)
        op = app.get("status", {}).get("operationState", {})
        done = "operation" not in app and op.get("phase") in ("Succeeded", "Failed", "Error")
        return op if done and last_sync(app) != before else None

    op = poll(SYNC_TIMEOUT, finished)
    if not op or op["phase"] != "Succeeded":
        raise Problem(f"{namespace} wasn't deployed: {op['message'] if op else 'the sync is still running'}")
    result = {"problems": ["not checked"]}

    def ready():
        result.update(check(namespace))
        return not result["problems"]

    if not poll(READY_TIMEOUT, ready, every=2):
        raise Problem("; ".join(result["problems"]))
    print(f"{namespace}: up in {time.time() - started:.0f} s, at {revision[:8]} "
          f"({app['spec']['source']['targetRevision']})", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["up", "down", "check"])
    parser.add_argument("namespace", help="the namespace of the scenario, which is also the name of its application")
    parser.add_argument("--since", help="check: when the run started (UTC); nothing may have been synced since")
    parser.add_argument("--out", help="check: write the result there, with the commit that was measured")
    args = parser.parse_args()
    try:
        if args.command == "up":
            up(args.namespace)
        elif args.command == "down":
            down(args.namespace)
        else:
            result = check(args.namespace, args.since)
            if args.out:
                pathlib.Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
            if result["problems"]:
                raise Problem("\n".join(result["problems"]))
            print(f"{args.namespace}: what git says at {result['commit'][:8]} ({result['branch_or_tag']}), "
                  f"untouched since {result['deployed']}", flush=True)
    except Problem as problem:
        for line in str(problem).splitlines():
            print(f"scenario: NOT VALID: {line}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
