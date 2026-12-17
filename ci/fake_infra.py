"""A GitHub and an Azure that aren't there, for azure/infra.py: what the job of infra.yaml would be told by them.

checks.py gives it to the questions as it has to be, and then with one thing different each time: the question that it is for has
to say no. It writes down whatever it is asked for, and refuses what it doesn't know. What it proves is that the questions see
the difference, and that nothing but reading is asked for. Not that Azure answers so: it is written from its documentation,
and put right with what the real ones answered.

To create and destroy (checks.py, pipeline), it is told the file of the Terraform that isn't there (fake_terraform.py): the
cluster is there when its state has it, and with it what Azure counts and the cluster itself, whose API server answers what
azure/infra.py asks it. What who tries it can change there: "refuses" (how many times the cluster refuses the pass before it
takes it), "apps" (the applications of Argo CD that are still there, as {name: finalizer}) and "left" (what it sees once destroyed).
"""
import base64
import json
import time
import urllib.parse

NOBODY = "00000000-0000-0000-0000-00000000000"
CLIENT, TENANT, SUBSCRIPTION, ME = (NOBODY + n for n in "5214")
ACCOUNT = "boutiquestate0a1b2c3d"
OWNER = "someone@example.org"
SECRET = (CLIENT, TENANT, SUBSCRIPTION, ME, ACCOUNT, OWNER)       # none of these may be in what it prints
GITHUB = "https://pipelines.example.org/token?version=1"
SUBJECT = "repo:owner@1/repository@2:environment:azure"
ONLY = ("((!(ActionMatches{{'x/write'}})) OR (@Request[x:RoleDefinitionId] GuidEquals {{{0}}} AND @Request[x:PrincipalType] y {{'ServicePrincipal'}})) AND "
        "((!(ActionMatches{{'x/delete'}})) OR (@Resource[x:RoleDefinitionId] GuidEquals {{{0}}} AND @Resource[x:PrincipalType] y {{'ServicePrincipal'}}))")
# What each role lets do, as far as it is asked.
LETS = {"Owner": {"actions": ["*"]},
        "Contributor": {"actions": ["*"], "notActions": ["Microsoft.Authorization/*/Delete", "Microsoft.Authorization/*/Write"]},
        "Role Based Access Control Administrator": {"actions": ["Microsoft.Authorization/roleAssignments/write", "Microsoft.Authorization/roleAssignments/delete", "*/read"]}}


def token(**says):
    return f"x.{base64.urlsafe_b64encode(json.dumps(says).encode()).decode().rstrip('=')}.y"


class World:
    """What there is, to be changed by who tries it."""

    def __init__(self, creates, permissions, roles):
        self.env = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "owner/repository", "ACTIONS_ID_TOKEN_REQUEST_URL": GITHUB,
                    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "x", "ARM_CLIENT_ID": CLIENT, "ARM_TENANT_ID": TENANT, "ARM_SUBSCRIPTION_ID": SUBSCRIPTION,
                    "STATE_ACCOUNT": ACCOUNT}
        self.subject, self.ref, self.event, self.believed = SUBJECT, "refs/heads/main", "workflow_dispatch", SUBJECT
        self.reviewers, self.branches, self.checks = ["owner"], ["main"], ["ci"]
        self.budget, self.reads, self.lease, self.version, self.locks = ["data.azurerm_subscription.this", "azurerm_consumption_budget_subscription.credit"], True, "available", 1, True
        self.leaves, self.error = "available", None
        self.changes = {address: ["create"] for address in creates}
        self.roles = dict(roles)                # the number of each role, and its name
        self.given = []                         # role, scope, condition
        for p in permissions:
            if p["who"] == "github" and p["where"] != "tfstate":
                self.give(p["role"], f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{p['where']}", ONLY.format(self.number(p["may_give"])) if "may_give" in p else None)
        self.groups, self.things, self.told, self.rates = ["boutique-cluster"], [], [], True
        self.cluster = True                     # whether there is a cluster of AKS, and Azure gives its credentials
        self.asked, self.ran = set(), []
        self.lets = dict(LETS)                  # what each role lets do
        self.revisions = {"main": "a" * 40}     # the branches and tags that GitHub has
        # To create and destroy: the file of fake_terraform.py, whose state says whether there is a cluster; how many times its API
        # server refuses the pass; the applications that hold Argo CD; and what is left that the identity sees.
        self.terraform_file, self.refuses, self.apps, self.left = None, 0, {}, []
        self.kube = []                          # what the API server of the cluster was asked

    def there(self):
        """Whether there is a cluster: from the Terraform that isn't there, if it is told; if not, what self.cluster says."""
        if not self.terraform_file:
            return self.cluster
        return "azurerm_kubernetes_cluster.this" in json.loads(self.terraform_file.read_text()).get("state", {}).get("cluster", [])

    def number(self, role):
        for number, name in self.roles.items():
            if name == role:
                return number
        number = f"{NOBODY[:-2]}{len(self.roles) + 10:02}"
        self.roles[number] = role
        return number

    def give(self, role, scope, condition=None):
        self.given.append((role, scope, condition))

    def http(self, method, url, headers=None, form=None, context=None):
        at = urllib.parse.urlsplit(url)
        self.asked.add((method, at.hostname))
        status, answer, extra = self.answer(method, at, headers or {}, form)
        return status, {k.lower(): v for k, v in extra.items()}, "" if answer is None else json.dumps(answer)

    def answer(self, method, at, headers, form):
        if url_of(at) == GITHUB.split("?")[0]:
            assert urllib.parse.parse_qs(at.query)["audience"] == ["api://AzureADTokenExchange"], "the paper isn't asked for Azure"
            return 200, {"value": token(sub=self.subject, iss="https://token.actions.githubusercontent.com", aud="api://AzureADTokenExchange", ref=self.ref,
                                        event_name=self.event, iat=0, exp=300)}, {}
        if at.hostname == "login.microsoftonline.com":
            assert at.path.split("/")[1] == TENANT and form["client_id"] == CLIENT
            says = json.loads(base64.urlsafe_b64decode(form["client_assertion"].split(".")[1] + "=="))
            if says["sub"] != self.believed:
                return 401, {"error_description": f"AADSTS700213: No matching federated identity record found for presented assertion subject '{says['sub']}'. "
                                                  f"Trace ID: {ME} Correlation ID: {ME}"}, {}
            return 200, {"access_token": token(oid=ME, exp=time.time() + 86400)}, {}
        if at.hostname == "api.github.com":
            if not self.rates:
                return 403, {}, {}
            path = at.path.removeprefix("/repos/owner/repository/")
            if path.startswith("commits/"):
                sha = self.revisions.get(urllib.parse.unquote(path.removeprefix("commits/")))
                return (200, {"sha": sha}, {}) if sha else (404, {"message": "No commit found"}, {})
            return 200, self.github(path), {}
        assert headers["Authorization"].startswith("Bearer x."), f"{at.hostname} is asked without a pass"
        if at.hostname.endswith(".azmk8s.io"):
            return self.inside(at) + ({},)
        if at.hostname == f"{ACCOUNT}.blob.core.windows.net":
            # With the Terraform that isn't there, its file has another version after each plan, which locks it and frees it.
            version = len(json.loads(self.terraform_file.read_text()).get("planned", [])) if self.terraform_file else self.version
            return (200, None, {"ETag": str(version), "x-ms-lease-state": self.lease}) if self.reads else (403, None, {"x-ms-error-code": "AuthorizationPermissionMismatch"})
        assert at.hostname == "management.azure.com", at.hostname
        if method == "POST":
            return self.credentials(at.path.removeprefix(f"/subscriptions/{SUBSCRIPTION}")) + ({},)
        return self.azure(at.path.removeprefix(f"/subscriptions/{SUBSCRIPTION}"), urllib.parse.parse_qs(at.query)) + ({},)

    def credentials(self, path):
        """What Azure gives to whoever may get into the cluster: a kubeconfig, with where it is and its certificate. 404 if there
        is none, as between sessions."""
        assert path == "/resourceGroups/boutique-cluster/providers/Microsoft.ContainerService/managedClusters/boutique/listClusterUserCredential", path
        if not self.there():
            return 404, {"error": {"code": "ResourceNotFound", "message": f"The Resource 'boutique' under group 'boutique-cluster' of {SUBSCRIPTION} was not found."}}
        config = (f"apiVersion: v1\nclusters:\n- cluster:\n    certificate-authority-data: {base64.b64encode(b'the authority').decode()}\n"
                  f"    server: https://boutique-{ME[-8:]}.hcp.spaincentral.azmk8s.io:443\n  name: boutique\nusers:\n- name: clusterUser\n  user:\n"
                  "    exec:\n      command: kubelogin\n")
        return 200, {"kubeconfigs": [{"name": "clusterUser", "value": base64.b64encode(config.encode()).decode()}]}

    def inside(self, at):
        """The API server of the cluster: whether it takes the pass, and what holds Argo CD."""
        self.kube.append(at.path)
        assert self.there(), "a cluster that isn't there is asked"
        if self.refuses:
            self.refuses -= 1
            return 403, {"kind": "Status", "message": f"User \"{ME}\" cannot get resource \"namespaces\""}
        if at.path == "/api/v1/namespaces/kube-system":
            return 200, {"metadata": {"name": "kube-system"}}
        if at.path == "/apis/argoproj.io/v1alpha1/namespaces/argocd/applications":
            return 200, {"items": [{"metadata": {"name": name, "deletionTimestamp": "2026-12-17T00:00:00Z", "finalizers": [held]}} for name, held in self.apps.items()]}
        if at.path == "/api/v1/namespaces/argocd/pods":
            return 200, {"items": [{"metadata": {"name": "nothing-left-x"}}] if self.apps else []}
        assert at.path == "/api/v1/namespaces/argocd/pods/nothing-left-x/log", at.path
        return 200, "".join(f"error: timed out waiting for the condition on applications/{name}\n" for name in self.apps)

    def github(self, path):
        if path == "environments/azure":
            reviewers = [{"type": "required_reviewers", "reviewers": [{"reviewer": {"login": r}} for r in self.reviewers]}] if self.reviewers else []
            return {"protection_rules": reviewers, "deployment_branch_policy": None if self.branches is None else {"custom_branch_policies": True}}
        if path == "environments/azure/deployment-branch-policies":
            return {"branch_policies": [{"name": b} for b in self.branches]}
        assert path == "rules/branches/main", path
        return [{"type": "deletion"}, {"type": "pull_request", "parameters": {}},
                {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": c} for c in self.checks]}}]

    def azure(self, path, query):
        if path == "/subscriptions":
            return 200, {"value": [{"subscriptionId": SUBSCRIPTION}]}
        if path == "/resourcegroups":
            return 200, {"value": [{"name": g} for g in self.groups]}
        if path == "/resources":
            return 200, {"value": [{"id": f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{g}/providers/{what}"} for g, what in self.things]}
        # What it sees once destroyed: the cluster, what is in its group, and what Azure counts as used in each region.
        if path == "/resourceGroups/boutique-cluster/providers/Microsoft.ContainerService/managedClusters/boutique":
            return (200, {"name": "boutique"}) if self.there() else (404, {"error": {"code": "ResourceNotFound"}})
        if path == "/resourceGroups/boutique-cluster/resources":
            state = json.loads(self.terraform_file.read_text()).get("state", {}).get("cluster", []) if self.terraform_file else []
            return 200, {"value": [{"type": a.split(".")[0], "name": a.split(".")[1]} for a in state if not a.startswith("data.")]
                         + [{"type": t, "name": n} for t, n in self.left if t != "cores"]}
        if path.startswith("/providers/Microsoft.Compute/locations/") and path.endswith("/usages"):
            used = (6 if self.there() and "spaincentral" in path else 0) + sum(int(n) for t, n in self.left if t == "cores")
            return 200, {"value": [{"name": {"value": "cores"}, "currentValue": used, "limit": 6}]}
        if path.startswith("/providers/Microsoft.Network/locations/") and path.endswith("/usages"):
            return 200, {"value": [{"name": {"value": "PublicIPAddresses"}, "currentValue": 1 if self.there() and "spaincentral" in path else 0, "limit": 3}]}
        # One thing of another group is refused. A list never is: it comes with what who asks may see, as the real one said.
        if path.startswith("/resourceGroups/boutique-state/"):
            return (200, {}) if any(word in path for word in self.told) else (403, {"error": {"code": "AuthorizationFailed"}})
        group, _, what = path.removeprefix("/resourceGroups/").partition("/providers/Microsoft.Authorization/")
        if path.startswith("/providers/Microsoft.Authorization/roleAssignments"):
            group, what = None, "roleAssignments"
        scope = f"/subscriptions/{SUBSCRIPTION}" + (f"/resourceGroups/{group}" if group else "")
        here = [(role, where, condition) for role, where, condition in self.given if scope.startswith(where) or where.startswith(scope)]
        if what == "roleAssignments":
            assert query["$filter"] == [f"principalId eq '{ME}'"]
            return 200, {"value": [{"id": f"{where}/{role}", "properties": {"scope": where, "condition": condition, "principalId": ME,
                                    "roleDefinitionId": f"/x/{self.number(role)}"}} for role, where, condition in here]}
        if what == "permissions":
            return 200, {"value": [self.lets.get(role, {"actions": []}) for role, _, _ in here]}
        kind, number = what.split("/")
        assert kind == "roleDefinitions", path
        return 200, {"properties": {"roleName": self.roles[number]}}

    def terraform(self, folder, *command, **_):
        self.ran.append(" ".join(command))
        if command[0] == "init":
            return (0, "", "") if self.reads else (1, "", f"│ Error: Failed to get existing workspaces: {ACCOUNT}: 403, for {OWNER}")
        if command[0] == "state":
            return 0, "\n".join(self.budget if folder == "budget" else [a for a, actions in self.changes.items() if actions == ["no-op"]]), ""
        if command[0] == "show":
            return 0, json.dumps({"resource_changes": [{"address": a, "mode": "managed", "change": {"actions": actions}} for a, actions in self.changes.items()]
                                  + [{"address": "data.azurerm_kubernetes_cluster.this", "mode": "data", "change": {"actions": ["read"]}}]}), ""
        assert command[0] == "plan" and folder == "cluster", command
        if self.lease != "available":
            return 1, "", f"│ Error: Error acquiring the state lock\n│ \n│ Lock Info:\n│   ID: {ME}\n│   Who:       me@computer\n"
        self.version, self.lease = self.version + self.locks, self.leaves
        return (1, "", f"│ Error: {self.error} with object id '{ME}' over scope '/subscriptions/{SUBSCRIPTION}'") if self.error else (0, f"# {SUBSCRIPTION}", "")


def url_of(at):
    return f"{at.scheme}://{at.netloc}{at.path}"
