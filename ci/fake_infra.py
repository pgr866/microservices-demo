"""A GitHub and an Azure that aren't there, for azure/infra.py: what the job of infra.yaml would be told by them.

checks.py gives it to the questions as it has to be, and then with one thing different each time: the question that it is for has
to say no. It writes down whatever it is asked for, and refuses what it doesn't know. What it proves is that the questions see
the difference, and that nothing but reading is asked for. Not that Azure answers so: it is written from its documentation,
and put right with what the real ones answered.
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

    def number(self, role):
        for number, name in self.roles.items():
            if name == role:
                return number
        number = f"{NOBODY[:-2]}{len(self.roles) + 10:02}"
        self.roles[number] = role
        return number

    def give(self, role, scope, condition=None):
        self.given.append((role, scope, condition))

    def http(self, method, url, headers=None, form=None):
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
            return 200, self.github(at.path.removeprefix("/repos/owner/repository/")), {}
        assert headers["Authorization"].startswith("Bearer x."), f"{at.hostname} is asked without a pass"
        if at.hostname == f"{ACCOUNT}.blob.core.windows.net":
            return (200, None, {"ETag": str(self.version), "x-ms-lease-state": self.lease}) if self.reads else (403, None, {"x-ms-error-code": "AuthorizationPermissionMismatch"})
        assert at.hostname == "management.azure.com", at.hostname
        if method == "POST":
            return self.credentials(at.path.removeprefix(f"/subscriptions/{SUBSCRIPTION}")) + ({},)
        return self.azure(at.path.removeprefix(f"/subscriptions/{SUBSCRIPTION}"), urllib.parse.parse_qs(at.query)) + ({},)

    def credentials(self, path):
        """What Azure gives to whoever may get into the cluster: a kubeconfig, with where it is and its certificate. 404 if there
        is none, as between sessions."""
        assert path == "/resourceGroups/boutique-cluster/providers/Microsoft.ContainerService/managedClusters/boutique/listClusterUserCredential", path
        if not self.cluster:
            return 404, {"error": {"code": "ResourceNotFound", "message": f"The Resource 'boutique' under group 'boutique-cluster' of {SUBSCRIPTION} was not found."}}
        config = (f"apiVersion: v1\nclusters:\n- cluster:\n    certificate-authority-data: {base64.b64encode(b'the authority').decode()}\n"
                  f"    server: https://boutique-{ME[-8:]}.hcp.spaincentral.azmk8s.io:443\n  name: boutique\nusers:\n- name: clusterUser\n  user:\n"
                  "    exec:\n      command: kubelogin\n")
        return 200, {"kubeconfigs": [{"name": "clusterUser", "value": base64.b64encode(config.encode()).decode()}]}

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
            return 200, {"value": [LETS.get(role, {"actions": []}) for role, _, _ in here]}
        kind, number = what.split("/")
        assert kind == "roleDefinitions", path
        return 200, {"properties": {"roleName": self.roles[number]}}

    def terraform(self, folder, *command):
        self.ran.append(" ".join(command))
        if command[0] == "init":
            return (0, "", "") if self.reads else (1, "", f"│ Error: Failed to get existing workspaces: {ACCOUNT}: 403, for {OWNER}")
        if command[0] == "state":
            return 0, "\n".join(self.budget), ""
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
