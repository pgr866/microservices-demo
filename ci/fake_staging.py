"""A GitHub, an Azure and a cluster of AKS that aren't there, for azure/staging.py: what the job of staging.yaml would be told.

checks.py gives it to the staging as it has to be, and then with one thing different each time: the step that it is for has to
say no, and whatever went up has to be taken down. It writes down what it is asked, and refuses what it doesn't know. What it
proves is that the script sees the difference, and writes nothing but what it says; not that Argo CD answers so, which kind
says, nor AKS, which only the second session will.
"""
import copy

import fake_infra

SHA = "0123456789abcdef0123456789abcdef01234567"
APPS = "/apis/argoproj.io/v1alpha1/namespaces/argocd/applications"
STAGING = f"{APPS}/boutique-staging"


class World(fake_infra.World):
    """What GitHub says of the pull request, besides the rest of fake_infra."""

    def __init__(self, *args):
        super().__init__(*args)
        self.env["GITHUB_TOKEN"] = "x"
        self.pull = {"state": "open", "merged_at": None, "mergeable_state": "clean", "head": {"ref": "cd/images", "sha": SHA,
                     "repo": {"full_name": "owner/repository"}}, "base": {"ref": "main"}}
        self.files, self.behind = ["kustomize/components/images-ghcr/kustomization.yaml"], 0

    def github(self, path):
        if path == "pulls/63":
            return self.pull
        if path == "pulls/63/files":
            return [{"filename": f} for f in self.files]
        if path == f"compare/main...{SHA}":
            return {"behind_by": self.behind}
        return super().github(path)


def app(name, automated=False, uid="1", health="Missing", **status):
    return {"metadata": {"name": name, "uid": uid}, "spec": {"syncPolicy": {"automated": {}} if automated else {}},
            "status": {"sync": {"status": "Synced" if health != "Missing" else "OutOfSync"}, "health": {"status": health}, **status}}


class Cluster:
    """The API server of a cluster with the tools ready and C as production: what each request is told, and the writes."""

    def __init__(self):
        self.apps = {"tools": app("tools", health="Healthy"), "scenarios": app("scenarios", health="Healthy"), "boutique-staging": app("boutique-staging"),
                     "boutique-c": app("boutique-c", automated=True, health="Healthy")}
        self.namespaces = {"boutique-c", "k6"}
        self.runs, self.events, self.writes = [], [], []
        # How the sync ends: Succeeded, Failed (the test), or refused (a pod that the admission doesn't let in, for ever).
        self.ends, self.log = "Succeeded", "     checks_succeeded...: 100.00% 30 out of 30\n"
        self.cut_at, self.asked = None, 0

    def produce(self, name):
        """Another scenario plays production: it follows git, and is up."""
        self.apps[name] = app(name, automated=True, health="Healthy")
        self.namespaces.add(name)

    def call(self, method, path, body=None):
        self.asked += 1
        if self.cut_at and self.asked >= self.cut_at and method == "GET" and path == STAGING:
            self.cut_at = None
            raise KeyboardInterrupt
        if method != "GET":
            self.writes.append((method, path))
        if path == APPS:
            return 200, {"items": [copy.deepcopy(a) for a in self.apps.values()]}
        if path == STAGING:
            return self.staging(method, body)
        if path == "/api/v1/namespaces":
            return 200, {"items": [{"metadata": {"name": n}} for n in sorted(self.namespaces)]}
        if path == "/api/v1/namespaces/boutique-staging":
            return (200, {}) if "boutique-staging" in self.namespaces else (404, {"message": "not found"})
        if path == "/apis/batch/v1/namespaces/k6/jobs":
            return 200, {"items": [{"metadata": {"name": r}} for r in self.runs]}
        if path == "/api/v1/namespaces/boutique-staging/events":
            return 200, {"items": self.events}
        if path.startswith("/api/v1/namespaces/boutique-staging/pods?labelSelector="):
            return 200, {"items": [{"metadata": {"name": "e2e-x"}}] if "boutique-staging" in self.namespaces and self.ends != "refused" else []}
        if path == "/api/v1/namespaces/boutique-staging/pods/e2e-x/log?container=k6":
            return 200, self.log
        raise AssertionError(f"{method} {path}: the script asks for what it shouldn't need")

    def staging(self, method, body):
        staging = self.apps.get("boutique-staging")
        if method == "PATCH":
            assert set(body) == {"operation"} and body["operation"]["sync"]["prune"], body
            staging["operation"] = body["operation"]
            self.namespaces.add("boutique-staging")
            return 200, staging
        if method == "DELETE":
            if staging is None:
                return 404, {"message": "not found"}
            # Argo CD takes down what it deployed, the namespace with it, and the ApplicationSet writes the application again.
            self.namespaces.discard("boutique-staging")
            self.apps["boutique-staging"] = app("boutique-staging", uid=str(int(staging["metadata"]["uid"]) + 1))
            return 200, staging
        if staging and "operation" in staging:
            if self.ends == "refused":
                self.events = [{"reason": "FailedCreate", "message": 'Error creating: admission webhook "ivpol.validate.kyverno.svc-fail-finegrained-'
                                "require-signature\" denied the request: no signature for ghcr.io/x/frontend"}]
                return 200, staging
            revision = staging.pop("operation")["sync"]["revision"]
            staging["status"]["operationState"] = {"startedAt": "now", "phase": self.ends, "syncResult": {"revision": revision},
                                                   "message": "successfully synced" if self.ends == "Succeeded" else "Job has reached the specified backoff limit"}
        return (200, copy.deepcopy(staging)) if staging else (404, {"message": "not found"})
