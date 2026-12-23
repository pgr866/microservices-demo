#!/usr/bin/env python3
"""Deploys a scenario with Argo CD, takes it down, and says whether it is what git says.

    python3 argocd/scenario.py up boutique-a       # from scratch, with the newest commit
    python3 argocd/scenario.py down boutique-a     # deletes it, with its namespace
    python3 argocd/scenario.py check boutique-a [--since 2026-12-02T10:00:00Z] [--out scenario.json]
    python3 argocd/scenario.py production boutique-c     # it follows git by itself, and the public entrance goes to it;
                                                         # with none, nobody does

check doesn't trust the Synced and Healthy of Argo CD, which says so of a shop without replicas or without the mesh
(faults 43 and 48). k6/run.sh calls it before and after each run. Exit code 1, with the reason, if something is wrong.

With CONTEXT=boutique-aks, in that cluster and not in the one of kubectl.
"""
import argparse
import datetime
import json
import os
import pathlib
import subprocess
import sys
import time

ARGOCD = "argocd"
CONTEXT = ["--context", os.environ["CONTEXT"]] if os.environ.get("CONTEXT") else []
# What has to be ready before a scenario goes up, the same for all of them.
NEEDED = {"istio-base", "istio-cni", "istiod", "kyverno", "kyverno-policies",
          "kube-prometheus-stack", "observability", "chaos-mesh", "k6"}
# In seconds.
TOOLS_TIMEOUT = 600     # for what has to be ready
REFRESH_TIMEOUT = 90    # for Argo CD to ask git
SYNC_TIMEOUT = 120      # to apply the objects
READY_TIMEOUT = 300     # until every pod is ready
DOWN_TIMEOUT = 240      # to delete the namespace
PRODUCTION_TIMEOUT = 900


class Problem(Exception):
    pass


def kubectl(*args):
    done = subprocess.run(["kubectl", *CONTEXT, *args], capture_output=True, text=True)
    if done.returncode:
        raise Problem(f"kubectl {' '.join(args[:4])}: {done.stderr.strip()}")
    return done.stdout


def get(*args):
    """An object, or a list of them; None if it isn't there."""
    out = kubectl("get", *args, "--ignore-not-found", "-o", "json")
    return json.loads(out) if out.strip() else None


def every(*args):
    """A list of objects, which may be empty (fault 68)."""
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


def wait_for_tools():
    poll(TOOLS_TIMEOUT, lambda: not missing_tools(), every=5)
    if problems := missing_tools():
        raise Problem("; ".join(problems))


def follows_git(app):
    return "automated" in (app["spec"].get("syncPolicy") or {})


def production():
    """The scenario that plays production, if any (ADR 0029)."""
    app = get("application.argoproj.io", "scenarios", "-n", ARGOCD) or {}
    parameters = app.get("spec", {}).get("source", {}).get("helm", {}).get("parameters", [])
    named = next((p.get("value", "") for p in parameters if p["name"] == "production"), "")
    # And any other that follows git by itself.
    following = sorted(a["metadata"]["name"] for a in every("applications.argoproj.io", "-n", ARGOCD)
                       if a["metadata"]["name"].startswith("boutique-") and follows_git(a))
    return ", ".join(dict.fromkeys([named] * bool(named) + following))


def not_production(namespace):
    if namespace in production().split(", "):
        raise Problem(f"{namespace} plays production, and Argo CD would deploy it again (argocd/scenario.py production none)")


def untouched(namespace):
    """What Argo CD doesn't see."""
    problems = []
    ns = get("namespace", namespace)
    if ns is None:
        return [f"{namespace} isn't deployed"]
    deployments = every("deployments", "-n", namespace)
    if not deployments:
        return [f"{namespace} has no Deployment"]
    for d in deployments:
        name, status = d["metadata"]["name"], d.get("status", {})
        # Kubernetes adds 1 with each change, whoever makes it.
        if d["metadata"]["generation"] != 1:
            problems.append(f"{name} was changed {d['metadata']['generation'] - 1} times since it was created")
        wanted = d["spec"].get("replicas", 1)
        if not wanted or status.get("availableReplicas", 0) != wanted or status.get("replicas", 0) != wanted:
            problems.append(f"{name} has {status.get('availableReplicas', 0)} replicas available of {wanted}")
    # The pods of the shop belong to a ReplicaSet. Any other is a test that was left there.
    pods = every("pods", "-n", namespace)
    shop = [p for p in pods if any(o["kind"] == "ReplicaSet" for o in p["metadata"].get("ownerReferences", []))]
    others = [p["metadata"]["name"] for p in pods if p not in shop and p["status"].get("phase") not in ("Succeeded", "Failed")]
    if others:
        problems.append(f"it has pods that aren't of the shop: {', '.join(others)}")
    if ns["metadata"].get("labels", {}).get("istio-injection") == "enabled":
        bare = [p["metadata"]["name"] for p in shop if "deletionTimestamp" not in p["metadata"]
                and "istio-proxy" not in [c["name"] for c in p["spec"].get("initContainers", []) + p["spec"]["containers"]]]
        if bare:
            problems.append(f"{len(bare)} pods without the proxy of the mesh ({', '.join(bare[:3])}...): "
                            "they were created without istiod (fault 48)")
    return problems


def synced_since(since):
    """The applications that Argo CD synced since a moment."""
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
    """Deletes the application, and with it the shop. The ApplicationSet writes it again, empty."""
    not_production(namespace)
    uid = application(namespace)["metadata"]["uid"]
    started = time.time()
    kubectl("delete", "application.argoproj.io", namespace, "-n", ARGOCD, f"--timeout={DOWN_TIMEOUT}s")

    def empty():
        app = get("application.argoproj.io", namespace, "-n", ARGOCD)
        return app if app and app["metadata"]["uid"] != uid and state(app)[1] == "Missing" else None

    if not poll(60, lambda: get("namespace", namespace) is None):
        raise Problem(f"{namespace} is still there: Argo CD hadn't deployed it (kubectl delete namespace {namespace})")
    app = poll(60, empty)
    if not app:
        raise Problem(f"the ApplicationSet hasn't written {namespace} again")
    print(f"{namespace}: down in {time.time() - started:.0f} s", flush=True)
    return app


def up(namespace):
    """Deploys the scenario from scratch, with the newest commit of its branch or tag."""
    not_production(namespace)
    app = application(namespace)
    wait_for_tools()
    if get("namespace", namespace):
        app = down(namespace)

    # Argo CD asks git now, and then takes the annotation off. By itself it would take up to 3 min.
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


def produce(namespace):
    """Gives the production to a scenario, or to none. The one that had it is taken down."""
    new = "" if namespace == "none" else namespace
    parameters = application("scenarios")["spec"]["source"]["helm"]["parameters"]
    old = next(p.get("value", "") for p in parameters if p["name"] == "production")
    if new == old:
        print(f"production is already {namespace}", flush=True)
        return
    if new:
        application(new)
        wait_for_tools()
    patch("scenarios", {"spec": {"source": {"helm": {"parameters": [
        {**p, "value": new} if p["name"] == "production" else p for p in parameters]}}}})
    if old:
        if not poll(PRODUCTION_TIMEOUT, lambda: not follows_git(application(old)), every=5):
            raise Problem(f"{old} still follows git by itself: {why(application('scenarios'))}")
        down(old)

    def up_by_itself():
        app = application(new)
        return follows_git(app) and state(app)[:2] == ("Synced", "Healthy")

    if new and not poll(PRODUCTION_TIMEOUT, up_by_itself, every=5):
        raise Problem(f"{new} isn't up: {why(application(new))}")
    print(f"production: {namespace}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["up", "down", "check", "production"])
    parser.add_argument("namespace", help="the scenario, as boutique-a; for production, also none")
    parser.add_argument("--since", help="check: when the run started (UTC); nothing may have been synced since")
    parser.add_argument("--out", help="check: write the result there, with the commit that was measured")
    args = parser.parse_args()
    try:
        if args.command == "up":
            up(args.namespace)
        elif args.command == "down":
            down(args.namespace)
        elif args.command == "production":
            produce(args.namespace)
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
