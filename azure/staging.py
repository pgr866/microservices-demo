#!/usr/bin/env python3
"""The staging of the pull request of the digests: scenario B with the images that it proposes, in a namespace of its own, with
the tests of the shop, and then nothing (ADR 0030).

    gh workflow run staging.yaml --ref main -f pull=63     # in GitHub; the author approves it in the page of the run
    python3 azure/staging.py 63                            # here, on the cluster of kubectl
    python3 azure/staging.py --revision main               # here, without a pull request

Five steps, and it stops at the first that says no:

    pull     the pull request is the one that the CD opens, with all of main and its CI green
    door     the way into the cluster: in GitHub, with a pass of Azure; here, that of kubectl
    room     no run is going on, and nothing is up but a production that leaves room, A or C
    deploy   Argo CD deploys boutique-staging at that commit, and runs the tests of the shop
    down     it is deleted, however it went

In the cluster it writes only what WRITES says. Exit code: 0 if the shop passed its tests and nothing is left; 1 if not.
"""
import argparse
import atexit
import json
import os
import re
import signal
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import infra
from infra import No, NotLooked
from public import public

REPO = infra.REPO
BRANCH, BASE = "cd/images", "main"      # those of ci/propose.py
COMPONENT = "kustomize/components/images-ghcr/kustomization.yaml"
NAMESPACE = "boutique-staging"
ARGOCD = "/apis/argoproj.io/v1alpha1/namespaces/argocd/applications"
APP = f"{ARGOCD}/{NAMESPACE}"
# All that it may write in the cluster, the same as in ci/jobs.toml.
WRITES = {("PATCH", APP), ("DELETE", APP)}
# The productions that leave room for it (ci/checks.py, capacity).
NEIGHBORS = {"boutique-a", "boutique-c"}
DEPLOY_TIMEOUT = 900    # s for B to be up and its test to end: ~2 min in kind; in AKS each machine downloads the images
DOWN_TIMEOUT = 300      # s for the namespace to go: 15 to 30 in kind
REFUSED = re.compile(r"denied|forbidden|violates PodSecurity|exceeded quota", re.IGNORECASE)


def message(answer):
    return (answer.get("message") if isinstance(answer, dict) else str(answer))[:300] or "no reason"


class Cluster:
    """The API server, by HTTP: what it says, and the writes of WRITES."""

    def __init__(self, url, context=None, token=None):
        self.url, self.context, self.headers = url.rstrip("/"), context, {"Authorization": token} if token else {}

    def call(self, method, path, body=None):
        if method != "GET" and (method, path.split("?")[0]) not in WRITES:
            raise SystemExit(f"{method} {path} isn't among what this script may write")
        data = None if body is None else json.dumps(body).encode()
        headers = self.headers | ({"Content-Type": "application/merge-patch+json"} if data else {})
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        for wait in (2, 5, 0):
            try:
                with urllib.request.urlopen(request, timeout=30, context=self.context) as answer:
                    text = answer.read().decode()
                    return answer.status, json.loads(text) if text.startswith(("{", "[")) else text
            except urllib.error.HTTPError as error:
                text = error.read().decode(errors="replace")
                if wait and error.code >= 500:
                    time.sleep(wait)
                    continue
                return error.code, json.loads(text) if text.startswith("{") else text
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                if not wait:
                    raise NotLooked(f"the cluster doesn't answer: {getattr(error, 'reason', error)}") from None
                time.sleep(wait)

    def get(self, path):
        """An object, a list or a text; None if it isn't there."""
        status, answer = self.call("GET", path)
        if status == 404:
            return None
        if status != 200:
            raise No(f"the cluster says {status} to {path}: {message(answer)}", "if it is 401 or 403, the pass doesn't let it in: its permission over the "
                     "cluster, terraform/bootstrap.sh")
        return answer


# The steps

def pull(number, token):
    """The last commit of the pull request, if it is the one that the CD opens, and ready to merge."""
    def ask(path):
        status, _, text = infra.http("GET", f"https://api.github.com/repos/{REPO}/{path}", {"Authorization": f"Bearer {token}"} if token else {})
        if status != 200:
            raise NotLooked(f"GitHub doesn't say ({status}): {path}")
        return json.loads(text)

    pr = ask(f"pulls/{number}")
    if pr["state"] != "open":
        raise No(f"#{number} is {pr.get('merged_at') and 'merged' or pr['state']}", "only a pull request that is open is staged")
    head, base = pr["head"], pr["base"]
    if (head.get("repo") or {}).get("full_name") != REPO or head["ref"] != BRANCH or base["ref"] != BASE:
        raise No(f"#{number} goes from {(head.get('repo') or {}).get('full_name')}:{head['ref']} into {base['ref']}",
                 f"only the pull request of the digests is staged: the one that the CD opens, from {BRANCH} into {BASE}")
    files = sorted(f["filename"] for f in ask(f"pulls/{number}/files"))
    if files != [COMPONENT]:
        raise No(f"it changes {', '.join(files)}, and the pull request of the digests changes {COMPONENT} and nothing else",
                 "what else it changes would be deployed too: it isn't the CD's")
    if behind := ask(f"compare/{BASE}...{head['sha']}")["behind_by"]:
        raise No(f"it doesn't have the last {behind} commits of {BASE}: what would be deployed isn't what merging it gives",
                 "«Update branch», in the pull request, and its CI again")
    # GitHub works out whether it can be merged once it is asked: «unknown», at first.
    for _ in range(6):
        if (state := pr.get("mergeable_state")) != "unknown":
            break
        time.sleep(5)
        pr = ask(f"pulls/{number}")
    if state != "clean":
        raise No(f"GitHub says that it can't be merged as it is ({state})", "its CI has to be green: «Approve workflows to run», in the pull request, "
                 "if it is waiting for that")
    return head["sha"], f"#{number}, of {BRANCH}, only the component, with all of {BASE} and its CI green: {head['sha'][:12]}"


def door_github():
    """The cluster of AKS, from a job of GitHub (azure/infra.py)."""
    job = infra.Job()
    infra.paper(job)
    infra.enter(job, infra.AZURE, infra.AKS)
    server, authority, token = job.cluster()
    return Cluster(server, ssl.create_default_context(cadata=authority), token), "the paper of GitHub for a pass of Azure, and Azure says where the cluster is"


def door_here():
    """The cluster of kubectl, through kubectl proxy."""
    child = subprocess.Popen(["kubectl", "proxy", "--port=0"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    atexit.register(child.terminate)
    line = child.stdout.readline()
    if not (port := re.search(r"127\.0\.0\.1:(\d+)", line)):
        raise NotLooked(f"kubectl proxy didn't start: {line.strip() or 'it said nothing'}")
    context = subprocess.run(["kubectl", "config", "current-context"], capture_output=True, text=True).stdout.strip()
    return Cluster(f"http://127.0.0.1:{port[1]}"), f"kubectl proxy, to {context or 'the cluster of kubectl'}"


def apps(cluster):
    return {a["metadata"]["name"]: a for a in cluster.get(ARGOCD)["items"]}


def room(cluster):
    """Whether the staging may go up; and whether one is left from before, to take it down first."""
    every = apps(cluster)
    for name in ("tools", "scenarios"):
        if name not in every:
            raise No(f"Argo CD has no application {name}", "in AKS, terraform/argocd (terraform/README.md); in kind, kind/up.sh")
        status = every[name].get("status", {})
        if (status.get("sync", {}).get("status"), status.get("health", {}).get("status")) != ("Synced", "Healthy"):
            raise No(f"the application {name} isn't ready yet: it isn't synced and healthy", "wait for it, and ask again")
    if NAMESPACE not in every:
        raise No("the list of scenarios has no staging: what Argo CD reads is from before it", "Argo CD at main")
    if runs := [j["metadata"]["name"] for j in cluster.get("/apis/batch/v1/namespaces/k6/jobs")["items"]]:
        raise No(f"a run of the experiment is going on ({', '.join(runs)}): the staging would be measured with it", "after it, and never in the campaign")
    production = {name for name, a in every.items() if name.startswith("boutique-") and "automated" in (a["spec"].get("syncPolicy") or {})}
    up = sorted(n["metadata"]["name"] for n in cluster.get("/api/v1/namespaces")["items"] if n["metadata"]["name"].startswith("boutique-"))
    if others := [n for n in up if n not in production and n != NAMESPACE]:
        raise No(f"{', '.join(others)} is up: only the production may be, and B doesn't fit next to D in the two machines of the shop",
                 f"python3 argocd/scenario.py down {others[0]}")
    if crowded := sorted(production - NEIGHBORS):
        raise No(f"{', '.join(crowded)} plays production: only A or C leave room for the staging", "argocd/scenario.py production boutique-c")
    left = NAMESPACE in up
    return left, (f"next to {', '.join(sorted(production))}, which plays production" if production else "alone") + (
        "; a staging left from before, taken down first" if left else "")


def deploy(cluster, revision):
    """Argo CD syncs the staging at that revision, and runs the tests once it is healthy."""
    before = (cluster.get(APP).get("status", {}).get("operationState") or {}).get("startedAt")
    status, answer = cluster.call("PATCH", APP, {"operation": {"initiatedBy": {"username": "azure/staging.py"},
                                                               "sync": {"revision": revision, "prune": True}}})
    if status != 200:
        raise No(f"Argo CD isn't asked: {status}, {message(answer)}", "its permission over the applications of Argo CD")
    began, refused = time.time(), None
    while True:
        app = cluster.get(APP)
        op = app.get("status", {}).get("operationState") or {}
        if "operation" not in app and op.get("startedAt") != before and op.get("phase") in ("Succeeded", "Failed", "Error"):
            break
        # A pod that the admission refuses never comes, and only the events say so.
        events = (cluster.get(f"/api/v1/namespaces/{NAMESPACE}/events") or {"items": []})["items"]
        if refused := next((e["message"] for e in events if e.get("reason") == "FailedCreate" and REFUSED.search(e.get("message", ""))), None):
            break
        if time.time() - began > DEPLOY_TIMEOUT:
            raise No(f"not up after {DEPLOY_TIMEOUT // 60} min: {op.get('message') or (app.get('status', {}).get('health') or {}).get('message') or 'Argo CD says nothing'}",
                     "what isn't ready, with kubectl get pods,events -n boutique-staging, while it lasts")
        time.sleep(5)
    if refused:
        raise No(f"the cluster refuses its pods: {refused}", "if it is the signature, the image isn't one that the CD of main signed; otherwise, what the policies of B say")
    deployed = (op.get("syncResult") or {}).get("revision", "")
    if re.fullmatch(r"[0-9a-f]{40}", revision) and deployed != revision:
        raise No(f"Argo CD deployed {deployed[:12]}, and not {revision[:12]}", "the pull request has moved: ask again")
    test = tested(cluster)
    if op["phase"] != "Succeeded":
        said = op.get("message", "Argo CD says nothing")
        raise No(f"{said[:300]}. {test}", "the image isn't one that the CD of main signed: the pull request names what nobody may run in B" if "signed" in said
                 else "what the admission says, above" if REFUSED.search(said) else "the log of the test, above; and what Argo CD says, in the application "
                 "boutique-staging, while it lasts")
    return f"{deployed[:12]} up, and {test}"


def tested(cluster):
    """What the tests of the shop said."""
    pods = cluster.get(f"/api/v1/namespaces/{NAMESPACE}/pods?labelSelector={urllib.parse.quote('job-name=e2e')}") or {"items": []}
    if not pods["items"]:
        return "the test of the shop didn't run"
    log = cluster.get(f"/api/v1/namespaces/{NAMESPACE}/pods/{pods['items'][0]['metadata']['name']}/log?container=k6") or ""
    print(public(log), flush=True)
    passed = sum(int(n) for n in re.findall(r"checks_succeeded\D*[\d.]+% +(\d+) out of", log))
    failed = [line.strip() for line in log.splitlines() if "✗" in line]
    return f"the test of the shop: {passed} things right" + (f", and wrong: {'; '.join(failed[:5])}" if failed else "")


def down(cluster, wait=True):
    """The application deleted, and with it the namespace. The ApplicationSet writes it again, without deploying it."""
    uid = (cluster.get(APP) or {}).get("metadata", {}).get("uid")
    status, answer = cluster.call("DELETE", APP)
    if status not in (200, 202, 404):
        raise No(f"it isn't deleted: {status}, {message(answer)}", "kubectl delete application boutique-staging -n argocd, by hand")
    if not wait:
        return "asked to delete, without waiting for it"
    began = time.time()
    while cluster.get(f"/api/v1/namespaces/{NAMESPACE}") is not None or (cluster.get(APP) or {}).get("metadata", {}).get("uid") in (uid, None):
        if time.time() - began > DOWN_TIMEOUT:
            raise No(f"{NAMESPACE} is still there after {DOWN_TIMEOUT // 60} min", "kubectl get all -n boutique-staging says what holds it")
        time.sleep(3)
    return f"gone in {time.time() - began:.0f} s, and nothing of it is left"


# Running it

def say(step, answer, text, do=""):
    print(f"\n{answer if answer == 'yes' else answer.upper()}, {step}: {public(text)}" + (f"\n    What to do: {public(do)}" if do else ""), flush=True)
    if "GITHUB_ACTIONS" in os.environ and answer != "yes":
        print(f"::error title=staging: {step}::{public(text + (' What to do: ' + do if do else '')).replace(chr(10), '%0A')}", flush=True)


def stage(args, steps):
    """The steps, in order."""
    def step(name, do, *more):
        try:
            out = do(*more)
        except No as no:
            steps.append((name, "no", no.why, no.do))
            say(*steps[-1])
            raise
        except NotLooked as why:
            steps.append((name, "not looked at", str(why), ""))
            say(*steps[-1])
            raise
        said = out[-1] if isinstance(out, tuple) else out
        steps.append((name, "yes", said, ""))
        say(name, "yes", said)
        return out

    revision = args.revision
    if args.pull:
        revision, _ = step("pull", pull, args.pull, os.environ.get("GITHUB_TOKEN"))
    cluster, _ = step("door", door_github if "GITHUB_ACTIONS" in os.environ else door_here)
    left, _ = step("room", room, cluster)
    if left:
        down(cluster)
    try:
        step("deploy", deploy, cluster, revision)
    except KeyboardInterrupt:
        steps.append(("down", "cut", down(cluster, wait=False), ""))
        raise
    finally:
        if not steps or steps[-1][0] != "down":
            step("down", down, cluster)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("pull", nargs="?", type=int, help="the number of the pull request of the digests")
    which.add_argument("--revision", help="here, without a pull request: a branch, a tag or a commit of this repository")
    parser.add_argument("--summary", help="a file where the table of the steps is added")
    args = parser.parse_args()
    if args.revision and "GITHUB_ACTIONS" in os.environ:
        parser.error("in GitHub only a pull request is staged")

    def cut(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, cut)      # as Ctrl+C: the staging has to be taken down
    steps, code = [], 1
    try:
        stage(args, steps)
        code = 0
    except (No, NotLooked):
        pass        # each step has said why
    except KeyboardInterrupt:
        print("\nCut halfway: the staging was asked to be deleted.", file=sys.stderr)
        code = 130
    if args.summary:
        rows = (f"| {name} | {({'yes': '✅', 'no': '❌'}).get(answer, '❔ ' + answer + ':')} {public(text)}"
                f"{'<br>What to do: ' + public(do) if do else ''} |".replace("\n", " ") for name, answer, text, do in steps)
        with open(args.summary, "a") as file:
            file.write(f"## The staging of {('#' + str(args.pull)) if args.pull else args.revision}\n\n| Step | |\n|---|---|\n" + "\n".join(rows) + "\n")
    print(f"\nThe staging {'passed, and nothing is left' if code == 0 else 'did not pass'}.")
    return code


if __name__ == "__main__":
    sys.exit(main())
