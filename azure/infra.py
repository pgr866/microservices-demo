#!/usr/bin/env python3
"""What GitHub does in Azure. For now it gets in, without any password kept anywhere, says what it may do there and what it
may not, and plans the cluster for real. It creates nothing: creating and destroying come here later (Task 11).

.github/workflows/infra.yaml runs it, in a job that the author asks for and approves. How it gets in, and what each barrier is
for: docs/notas/terraform.md.

    python3 azure/infra.py                  # in that job
    python3 azure/infra.py                  # here, after az login: the same questions to the author, who may do far more, so that
                                            # «permissions» and «beyond» have to say no

Seven questions, and each answer is one of three, as in check.py: yes, no, or not looked at, which is never a yes. A «no»
only stops those that it leaves without sense, since each try has to be approved by somebody.

The log of the job is public. The plan, which has the numbers of the subscription, of the directory and of who asks for it,
stays in this machine and is lost with it: only the list of what it would do is shown. What the others say goes through
public.py. GitHub hides too the four values that it knows, but not the others: the number of the identity isn't one of them.

What it may do is read, in what Azure says of it, and never tried. Exit code: 0 if every answer is yes, 1 if one isn't. Only
the standard library of Python, and Terraform. The HTTP is by hand so that it can be seen: to change one pass for another is
a single request, and what would do it for us would be code of others in the only job that has the pass.
"""
import argparse
import base64
import collections
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request

from public import public

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = os.environ.get("GITHUB_REPOSITORY", "pgr866/microservices-demo")
ENVIRONMENT, BRANCH = "azure", "main"
GROUPS = {"boutique-cluster"}                           # where it has something to do
STATE = "boutique-state"                                # and where the state is, of which it only has the files

# Who GitHub has to sign for. With another one, Azure refuses the paper: it isn't for it.
AUDIENCE = "api://AzureADTokenExchange"
# The three doors of Azure that it gets a pass for: what there is, what is inside of the storage, and the clusters of AKS. That
# of the clusters is an application of Microsoft that every AKS with Entra ID believes; the same number in every directory.
AZURE, STORAGE, AKS = "https://management.azure.com", "https://storage.azure.com", "6dae42f8-4368-4678-94ff-3960e28e3630"
# The cluster of terraform/cluster: its group and its name.
CLUSTER = ("boutique-cluster", "boutique")
# What the job is given, with the secret that each one is in (terraform/bootstrap.sh).
GIVEN = {"ARM_CLIENT_ID": "AZURE_CLIENT_ID", "ARM_TENANT_ID": "AZURE_TENANT_ID", "ARM_SUBSCRIPTION_ID": "AZURE_SUBSCRIPTION_ID",
         "STATE_ACCOUNT": "AZURE_STATE_ACCOUNT"}
# The only things that Terraform is told from here, the same as in ci/terraform.toml. None of them changes anything in Azure.
RUNS = ("init", "plan", "show", "state list")
# What it must not be able to do, with what would happen.
CANNOT = {
    "boutique-cluster": {
        "Microsoft.Authorization/locks/delete": "take away the locks",
        "Microsoft.Authorization/policyExemptions/write": "get out of the policies of the university"},
}

# What only who has something over it is told, one by one, all of it in the group of the state. Not a list, which Azure never
# refuses: it gives it with less in it. Nor what is of the whole subscription, as how many CPUs it uses: that it tells to
# whoever has anything in it.
REFUSED = {
    "the storage of the state, beyond its files": ("Microsoft.Storage/storageAccounts/{account}", "2023-05-01"),
    "whom Azure believes when it lets it in": ("Microsoft.ManagedIdentity/userAssignedIdentities/boutique-github/federatedIdentityCredentials/github", "2023-01-31"),
    "its own identity": ("Microsoft.ManagedIdentity/userAssignedIdentities/boutique-github", "2023-01-31"),
}


class No(Exception):
    """It was looked at, and it isn't so: what happens, what to do, and whether those that need it have lost their sense."""

    def __init__(self, why, do, stops=True):
        super().__init__(why)
        self.why, self.do, self.stops = why, do, stops


class NotLooked(Exception):
    """Nobody knows."""


Question = collections.namedtuple("Question", "name question needs ask")
QUESTIONS = {}


def asks(name, question, needs=()):
    def add(ask):
        QUESTIONS[name] = Question(name, question, needs, ask)
        return ask
    return add


# Who is asked

def http(method, url, headers=None, form=None):
    """What a server answers: the code, the headers and the text. A failure of the network is tried again: each run costs an
    approval."""
    request = urllib.request.Request(url, method=method, headers=headers or {}, data=urllib.parse.urlencode(form).encode() if form else None)
    for wait in (2, 10, 0):
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return answer.status, {k.lower(): v for k, v in answer.headers.items()}, answer.read().decode()
        except urllib.error.HTTPError as error:
            if wait and (error.code >= 500 or error.code == 429):
                time.sleep(wait)
                continue
            return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read().decode(errors="replace")
        except (urllib.error.URLError, TimeoutError) as error:
            if not wait:
                raise NotLooked(f"{urllib.parse.urlsplit(url).hostname} doesn't answer: {getattr(error, 'reason', error)}") from None
            time.sleep(wait)


def terraform(folder, *command):
    """Terraform in a folder of terraform/, without writing in it, and only what is in RUNS. Cut halfway, it is asked to end
    and waited for: killed, it would leave the state locked, and the next one would have to open it by hand."""
    if not any(" ".join(command).startswith(f"{run} ") or " ".join(command) == run for run in RUNS):
        raise SystemExit(f"terraform {command[0]} isn't among what this script may run: {', '.join(RUNS)}")
    data = pathlib.Path(tempfile.gettempdir()) / "terraform"
    (data / "plugins").mkdir(parents=True, exist_ok=True)
    env = os.environ | {"TF_DATA_DIR": str(data / folder), "TF_PLUGIN_CACHE_DIR": str(data / "plugins"), "TF_IN_AUTOMATION": "1",
                        "TF_INPUT": "0", "CHECKPOINT_DISABLE": "1"}
    if "ACTIONS_ID_TOKEN_REQUEST_URL" in os.environ:
        env["ARM_USE_OIDC"] = "true"        # it asks GitHub for its own paper, and changes it as we do below
    # In a group of its own: Ctrl+C would reach it twice, and the second time it doesn't wait.
    process = subprocess.Popen(["terraform", f"-chdir={ROOT / 'terraform' / folder}", *command], env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = process.communicate()
    except KeyboardInterrupt:
        process.send_signal(signal.SIGINT)
        process.communicate()
        raise
    return process.returncode, out, err


def reason(text):
    """Why Terraform stopped, in a line, without its frames."""
    text = " ".join(re.sub(r"[│╷╵]", " ", text).split())
    return text[text.find("Error: ") + 7 if "Error: " in text else 0:][:500]


def claims(token):
    """What a pass says of who carries it: its middle part, which anybody can read and nobody can change, since it is signed."""
    middle = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))


class Job:
    """What is known of who asks, and what it has been given so far."""

    def __init__(self):
        self.env, self.paper, self.passes, self.planned = os.environ, None, {}, None

    @property
    def github(self):
        return "GITHUB_ACTIONS" in self.env

    @property
    def subscription(self):
        return f"/subscriptions/{self.env['ARM_SUBSCRIPTION_ID']}"

    def bearer(self, of):
        """The pass of Azure for one of its three doors: what there is, what is inside of the storage, and the clusters."""
        if of not in self.passes:
            if self.github:
                raise NotLooked("Azure hasn't let it in")
            done = subprocess.run(["az", "account", "get-access-token", "--resource", of, "--query", "accessToken", "--output", "tsv"],
                                  capture_output=True, text=True)
            if done.returncode:
                raise NotLooked("nobody has entered Azure: az login")
            self.passes[of] = done.stdout.strip()
        return {"Authorization": f"Bearer {self.passes[of]}"}

    def ask(self, path, version="2022-04-01", **query):
        """A question to Azure about what there is. Only reading: there is no other method here."""
        url = f"{AZURE}{path}?{urllib.parse.urlencode({'api-version': version} | {'$' + k: v for k, v in query.items()})}"
        status, _, text = http("GET", url, self.bearer(AZURE))
        return status, json.loads(text) if text.startswith("{") else {}

    def cluster(self):
        """The way into the cluster of AKS, without kubelogin nor az, here and in GitHub: where it is, the certificate that
        its API server shows, which Azure gives to whoever may get in, and a pass of Entra ID for it. It is the only request
        to Azure that isn't a GET, and it changes nothing: Azure asks for a POST to give credentials. The pass is that of the
        identity, which the bootstrap lets into the cluster as an administrator: what limits who uses it is their code. The
        staging of the CD uses it (azure/staging.py), and so will the pipeline of the infrastructure, to install Argo CD."""
        group, name = CLUSTER
        url = (f"{AZURE}{self.subscription}/resourceGroups/{group}/providers/Microsoft.ContainerService/managedClusters/{name}"
               "/listClusterUserCredential?api-version=2024-09-01")
        status, _, text = http("POST", url, self.bearer(AZURE))
        if status == 404:
            raise No("there is no cluster", "the staging and everything that goes inside the cluster only during a session: terraform/README.md")
        if status != 200:
            answer = json.loads(text) if text.startswith("{") else {}
            raise No(f"Azure doesn't give its credentials ({status}, {answer.get('error', {}).get('code', 'no reason')})",
                     "its permission over the group of the cluster: terraform/bootstrap.sh")
        config = base64.b64decode(json.loads(text)["kubeconfigs"][0]["value"]).decode()
        server = re.search(r"^\s+server: (\S+)\s*$", config, re.MULTILINE)
        authority = re.search(r"^\s+certificate-authority-data: (\S+)\s*$", config, re.MULTILINE)
        if not server or not authority:
            raise No("what Azure gives isn't a kubeconfig with the address of the cluster and its certificate", "look at it from the computer of the author")
        return server[1], base64.b64decode(authority[1]).decode(), self.bearer(AKS)["Authorization"]

    def every(self, path, *args, **query):
        status, answer = self.ask(path, *args, **query)
        if status != 200:
            raise NotLooked(f"Azure doesn't say ({status}, {answer.get('error', {}).get('code', 'no reason')}): {path.removeprefix(self.subscription)}")
        if "nextLink" in answer:
            raise NotLooked(f"Azure gives only a part of {path.removeprefix(self.subscription)}, and the rest hasn't been asked for")
        return answer["value"]


# The questions

@asks("paper", "GitHub signs a paper for this job, and it says that it is of the environment, from main")
def paper(job):
    if not job.github:
        raise NotLooked("this isn't a job of GitHub, so nobody signs for it")
    if not job.env.get("ACTIONS_ID_TOKEN_REQUEST_URL"):
        raise No("GitHub gives none to this job", "it has to have permissions: id-token: write, in .github/workflows/infra.yaml")
    status, _, text = http("GET", f"{job.env['ACTIONS_ID_TOKEN_REQUEST_URL']}&audience={urllib.parse.quote(AUDIENCE, safe='')}",
                           {"Authorization": f"Bearer {job.env['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"})
    if status != 200:
        raise No(f"GitHub gives none ({status})", "run it again: it isn't of ours")
    job.paper = json.loads(text)["value"]
    says = claims(job.paper)
    # The same that Azure compares, letter by letter, with what terraform/bootstrap.sh told it to believe.
    if not says["sub"].endswith(f":environment:{ENVIRONMENT}"):
        raise No(f"it says «{says['sub']}», which isn't a job of the environment {ENVIRONMENT}", f"the job needs environment: {ENVIRONMENT}", stops=False)
    if says["ref"] != f"refs/heads/{BRANCH}" or says["event_name"] != "workflow_dispatch":
        raise No(f"it is of {says['ref']}, by {says['event_name']}, and the environment has let it in",
                 f"the environment has to admit only {BRANCH}: terraform/bootstrap.sh puts it back", stops=False)
    return f"«{says['sub']}», signed by {says['iss'].removeprefix('https://')}, for {says['aud']}, and worth {(says['exp'] - says['iat']) / 60:.0f} min"


def enter(job, *doors):
    """The paper of GitHub changed for a pass of Azure, for each of these doors: one request each."""
    for of in doors:
        status, _, text = http("POST", f"https://login.microsoftonline.com/{job.env['ARM_TENANT_ID']}/oauth2/v2.0/token", form={
            "grant_type": "client_credentials", "client_id": job.env["ARM_CLIENT_ID"], "scope": f"{of}/.default",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": job.paper})
        answer = json.loads(text) if text.startswith("{") else {}
        if status != 200:
            why = answer.get("error_description", "without a reason").split(" Trace ID:")[0].split("\r\n")[0]
            raise No(f"Azure refuses it ({status}): {why}", "what it believes is in the identity boutique-github, and terraform/bootstrap.sh writes it: "
                     "it has to be, letter by letter, what the paper says")
        job.passes[of] = answer["access_token"]


@asks("door", "Azure changes that paper for a pass of its own", ["paper"])
def door(job):
    if missing := [secret for name, secret in GIVEN.items() if not job.env.get(name)]:
        raise No(f"the job doesn't have {', '.join(missing)}",
                 f"they are secrets of the environment {ENVIRONMENT}, which only its jobs get, and terraform/bootstrap.sh writes them")
    if job.github:
        enter(job, AZURE, STORAGE, AKS)
    seen = job.every("/subscriptions", "2022-12-01")
    if [f"/subscriptions/{s['subscriptionId']}" for s in seen] != [job.subscription]:
        raise No(f"it sees {len(seen)} subscriptions, and it has to be only this one", "its permissions: terraform/bootstrap.sh")
    if not job.github:
        raise NotLooked("it was az who let us in, and not GitHub")
    says = claims(job.passes[AZURE])
    return (f"a pass for what there is, another one for the state and another for the clusters, each worth {(says['exp'] - time.time()) / 3600:.1f} h, "
            "in a single subscription")


@asks("environment", "Only a job of main that somebody has approved gets in, and main is protected")
def environment(job):
    def ask(path):
        token = {"Authorization": f"Bearer {job.env['GITHUB_TOKEN']}"} if job.env.get("GITHUB_TOKEN") else {}
        status, _, text = http("GET", f"https://api.github.com/repos/{REPO}/{path}", token)
        if status != 200:
            raise NotLooked(f"GitHub doesn't say ({status}): {path}")
        return json.loads(text)
    put_back = "terraform/bootstrap.sh puts it back"
    rules = ask(f"environments/{ENVIRONMENT}")
    reviewers = [r["reviewer"]["login"] for rule in rules["protection_rules"] if rule["type"] == "required_reviewers" for r in rule["reviewers"]]
    if not reviewers:
        raise No("nobody is asked: any job of the environment gets into Azure by itself", put_back)
    # None is any branch. Azure doesn't look at it: the paper that it believes doesn't have the branch in it.
    branches = [p["name"] for p in ask(f"environments/{ENVIRONMENT}/deployment-branch-policies")["branch_policies"]] if (
        rules["deployment_branch_policy"] or {}).get("custom_branch_policies") else ["any branch"]
    if branches != [BRANCH]:
        raise No(f"it admits {', '.join(branches) or 'nothing'}, and it has to be only {BRANCH}", put_back)
    protected = {r["type"]: r.get("parameters", {}) for r in ask(f"rules/branches/{BRANCH}")}
    checks = [c["context"] for c in protected.get("required_status_checks", {}).get("required_status_checks", [])]
    if "pull_request" not in protected or "ci" not in checks:
        raise No(f"{BRANCH} takes what hasn't passed the CI in a pull request", "the rules of main, in the settings of the repository (AGENTS.md, Task 13)")
    return f"it asks {', '.join(reviewers)}, admits only {BRANCH}, and {BRANCH} only takes pull requests with the check ci in green"


def lease(job):
    """The file of the state of the cluster, without its contents: its version, and whether somebody has it locked."""
    status, headers, _ = http("HEAD", f"https://{job.env['STATE_ACCOUNT']}.blob.core.windows.net/tfstate/cluster.tfstate",
                              job.bearer(STORAGE) | {"x-ms-version": "2023-11-03"})
    if status == 404:
        return None, "available"        # Terraform makes it, empty, to lock it
    if status != 200:
        raise No(f"Azure doesn't let it look at the state ({status}, {headers.get('x-ms-error-code', 'no reason')})",
                 "its permission over the state: terraform/bootstrap.sh. A new one takes up to 10 min to count")
    return headers["etag"], headers["x-ms-lease-state"]


def init(job, folder):
    for wait in (5, 20, 0):
        code, _, err = terraform(folder, "init", "-no-color", "-lockfile=readonly", f"-backend-config=storage_account_name={job.env['STATE_ACCOUNT']}")
        if not code:
            return
        time.sleep(wait)
    raise No(f"Terraform can't begin in terraform/{folder}: {reason(err)}", "its permission over the state, or the registry of Terraform doesn't answer")


def plan(job):
    """The plan of the cluster, once, with the file of the state before and after it. The plan is in a folder that goes when
    this ends, and nothing of it is written anywhere else."""
    if job.planned is None:
        job.planned = NotLooked("the plan didn't end")
        init(job, "cluster")
        before = lease(job)
        with tempfile.TemporaryDirectory() as folder:
            code, _, err = terraform("cluster", "plan", "-no-color", f"-out={folder}/plan")
            after = lease(job)
            job.planned = {"before": before, "after": after, "error": reason(err) if code else None}
            if not code:
                code, out, err = terraform("cluster", "show", "-json", f"{folder}/plan")
                job.planned |= {"plan": json.loads(out)} if not code else {"error": reason(err)}
    if isinstance(job.planned, NotLooked):
        raise job.planned
    return job.planned


@asks("state", "It reads the state of Terraform, locks it while it plans, and leaves it free", ["door"])
def state(job):
    # Of the only folder that has something created. An empty state and one that isn't where it is looked for are the same.
    init(job, "budget")
    code, out, err = terraform("budget", "state", "list")
    if code:
        raise No(f"it doesn't read it: {reason(err)}", "its permission over the state: terraform/bootstrap.sh")
    if "azurerm_consumption_budget_subscription.credit" not in out.split():
        raise No("it reads that of the budget, and the budget isn't in it", "it is another storage, or its state is lost: terraform/README.md")
    done = plan(job)
    if done["before"][1] != "available":
        raise No(f"somebody had it locked before ({done['before'][1]})", "a session that is open, or one that was cut: terraform force-unlock, terraform/README.md")
    if done["after"][1] != "available":
        raise No(f"it has left it locked ({done['after'][1]})", "terraform force-unlock, terraform/README.md")
    # To lock it and to free it, Terraform writes who has it next to the file, which has another version after each writing.
    if done["after"][0] == done["before"][0]:
        raise No("the plan didn't lock it: its file is the same one, untouched", "without a lock, two at once would each write half of what there is")
    return "that of the budget has what there is, and that of the cluster was locked by the plan and is free"


@asks("plan", "The real plan creates what ci/terraform.toml says, and touches nothing else", ["door"])
def what_it_plans(job):
    done = plan(job)
    if done["error"]:
        raise No(f"there is no plan: {done['error']}", "if it speaks of a permission, terraform/bootstrap.sh; if not, it is of what is written in terraform/cluster")
    changes = {r["address"]: r["change"]["actions"] for r in done["plan"]["resource_changes"] if r["mode"] == "managed"}
    expected = set(tomllib.loads((ROOT / "ci/terraform.toml").read_text())["cluster"]["creates"])
    created = {a for a, actions in changes.items() if actions == ["create"]}
    there = sorted(a for a, actions in changes.items() if actions == ["no-op"])
    touched = sorted(f"{a} ({' and '.join(actions)})" for a, actions in changes.items() if actions not in (["create"], ["no-op"]))
    if touched:
        raise No(f"it would change or delete what is there: {', '.join(touched)}", "look at it from the computer of the author, who can see the whole plan")
    if there:
        raise No(f"{len(there)} are already there, and cost: {', '.join(there)}", "a session that is open, or one that nobody has closed: terraform/README.md, step 7")
    if created != expected:
        raise No("; ".join(f"{what}: {', '.join(sorted(which))}" for what, which in (
            ("it would create as well", created - expected), ("it wouldn't create", expected - created)) if which), "ci/terraform.toml says what each folder creates, and the CI looks at it")
    return f"{len(created)} to create, 0 to change and 0 to delete: {', '.join(sorted(created))}"


def bounded(condition):
    """Whether who gives permissions can only give the roles that its condition names, and only to machines, both for what it
    gives and for what it takes away."""
    return condition.count("GuidEquals") == condition.count("{'ServicePrincipal'}") == 2 and "/write'" in condition and "/delete'" in condition


@asks("permissions", "It has the permissions of ci/terraform.toml, and no other that it can see", ["door"])
def permissions(job):
    me, given = claims(job.bearer(AZURE)["Authorization"])["oid"], {}
    roles = f"{job.subscription}/resourceGroups/boutique-cluster/providers/Microsoft.Authorization/roleDefinitions"
    name = lambda number: job.ask(f"{roles}/{number}")[1].get("properties", {}).get("roleName", "a role without a name")
    path, only = "providers/Microsoft.Authorization/roleAssignments", {"filter": f"principalId eq '{me}'"}
    # Those over each of its groups, over what is inside, and over what it is inside of. And, in the whole subscription, those that
    # it is told of: a list comes with what it may see, so that it adds to the others and takes the place of none.
    told = [a for group in sorted(GROUPS) for a in job.every(f"{job.subscription}/resourceGroups/{group}/{path}", **only)]
    for a in told + job.ask(f"{job.subscription}/{path}", **only)[1].get("value", []):
        p = a["properties"]
        where = "the whole subscription" if p["scope"].lower() == job.subscription.lower() else p["scope"].split("/")[-1] or "everything"
        condition = p.get("condition") or ""
        may_give = " or ".join(sorted(name(n) for n in set(re.findall(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", condition))))
        given[a["id"].lower()] = (name(p["roleDefinitionId"].split("/")[-1]), where, may_give, not condition or bounded(condition))
    expected = [p for p in tomllib.loads((ROOT / "ci/terraform.toml").read_text())["permission"] if p["who"] == "github"]
    anywhere = {(p["role"], p["where"], p.get("may_give", ""), True) for p in expected}
    here = {p for p in anywhere if p[1] in GROUPS}
    said = lambda p: f"{p[0]}, in {p[1]}" + (f", to give {p[2]}" if p[2] else "") + ("" if p[3] else ", with a condition that leaves something out")
    if extra := set(given.values()) - anywhere:
        raise No(f"one too many: {'; '.join(sorted(map(said, extra)))}", "nobody but terraform/bootstrap.sh should give it any: take it away, az role assignment delete", stops=False)
    if missing := here - set(given.values()):
        raise No(f"it doesn't have {'; '.join(sorted(map(said, missing)))}", "terraform/bootstrap.sh gives it")
    return f"{len(given)} of the {len(expected)}: {'; '.join(sorted(map(said, given.values())))}" + \
           ("" if len(given) == len(expected) else ". The other one, over the state, it isn't told of, and it is what «state» uses") + \
           ". Those that it might have where it can't look, only the owner sees: terraform/bootstrap.sh counts them"


def allowed(action, sets):
    """Whether any of these sets of permissions lets do this. A set lets do what is in its actions and not in its exceptions."""
    inside = lambda patterns: any(re.fullmatch(re.escape(p).replace(r"\*", ".*"), action, re.IGNORECASE) for p in patterns)
    return any(inside(s.get("actions", [])) and not inside(s.get("notActions", [])) for s in sets)


@asks("beyond", "It sees nothing outside of its groups, and in them it can't do what isn't of its work", ["door"])
def beyond(job):
    # All of it is asked before saying no: each run costs an approval, and a question that stops at the first surprise, one for each.
    wrong, unknown = [], []
    groups = {g["name"] for g in job.every(f"{job.subscription}/resourcegroups", "2021-04-01")}
    wrong += [f"it sees the group {group}" for group in sorted(groups - GROUPS - {STATE})]
    if not GROUPS <= groups:
        unknown.append(f"it isn't told of {', '.join(sorted(GROUPS - groups))}, where it works, so what it sees says nothing")
    things = [r["id"].split("/") for r in job.every(f"{job.subscription}/resources", "2021-04-01")]
    # The storage of the state may be in the list, for its files. What it is told of it is asked below.
    wrong += [f"it sees {t[-2]} {t[-1]}, in {t[4]}" for t in things if t[4].lower() not in GROUPS and t[-1] != job.env["STATE_ACCOUNT"]]
    for what, (path, version) in REFUSED.items():
        status, _ = job.ask(f"{job.subscription}/resourceGroups/{STATE}/providers/{path.format(account=job.env['STATE_ACCOUNT'])}", version)
        if status == 200:
            wrong.append(f"it reads {what}")
        elif status != 403:
            unknown.append(f"asked for {what}, Azure answers {status}, which isn't a refusal")
    for group, cannot in CANNOT.items():
        sets = job.every(f"{job.subscription}/resourceGroups/{group}/providers/Microsoft.Authorization/permissions")
        if not sets:
            unknown.append(f"Azure says that it may do nothing in {group}, which isn't true: it has just read it")
        wrong += [f"in {group} it could {what}" for action, what in cannot.items() if allowed(action, sets)]
    if wrong:
        raise No("; ".join(wrong + unknown), "what it has, as the owner sees it, is what terraform/bootstrap.sh counts at its end. If it is right, what is wrong is this question")
    if unknown:
        raise NotLooked("; ".join(unknown))
    return f"it sees {', '.join(sorted(groups))}, with {len(things)} things in them. Azure refuses to tell it {'; nor '.join(REFUSED)}. And it can't " + \
           "; nor ".join(what for cannot in CANNOT.values() for what in cannot.values())


# Asking

def answer(job, name, asked):
    began, question = time.time(), QUESTIONS[name]
    missing = [n for n in question.needs if asked[n]["answer"] != "yes" and asked[n]["stops"]]
    out = {"stops": True, "do": ""}
    try:
        if missing and job.github:
            raise NotLooked(f"it has no sense without {', '.join(missing)}")
        out |= {"answer": "yes", "said": question.ask(job)}
    except No as no:
        out |= {"answer": "no", "said": no.why, "do": no.do, "stops": no.stops}
    except NotLooked as why:
        out |= {"answer": "not looked at", "said": str(why)}
    except Exception as error:
        # The question broke, which is no answer, and the others go on.
        out |= {"answer": "not looked at", "said": f"the question broke, at line {error.__traceback__.tb_next.tb_lineno}: {type(error).__name__}: {error}"}
    return public(out) | {"seconds": round(time.time() - began)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--summary", type=pathlib.Path, help="a file where the table of the answers is added")
    args = parser.parse_args()

    def cut(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, cut)      # as Ctrl+C: Terraform has to let go of the state
    job = Job()
    if not job.github:      # here, what the job has in its secrets
        for name, command in (("ARM_SUBSCRIPTION_ID", "id"), ("ARM_TENANT_ID", "tenantId")):
            job.env.setdefault(name, subprocess.run(["az", "account", "show", "--query", command, "--output", "tsv"],
                                                    capture_output=True, text=True).stdout.strip())
        backend = ROOT / "terraform/state.tfbackend"
        job.env.setdefault("STATE_ACCOUNT", backend.read_text().split('"')[1] if backend.exists() else "")
        job.env.setdefault("ARM_CLIENT_ID", "nobody")
    asked = ask_all(job)
    if args.summary:
        rows = (f"| {n} | {QUESTIONS[n].question} | {({'yes': '✅', 'no': '❌'}).get(a['answer'], '❔ not looked at:')} {a['said']}"
                f"{'<br>What to do: ' + a['do'] if a['do'] else ''} |".replace("\n", " ") for n, a in asked.items())
        with args.summary.open("a") as file:
            file.write("## GitHub in Azure\n\nNothing has been created. That the permissions are enough for the plan doesn't say that they are to create and "
                       "destroy: only a session says that.\n\n| Question | | |\n|---|---|---|\n" + "\n".join(rows) + "\n")
    count = collections.Counter(a["answer"] for a in asked.values())
    print(f"\n{count['yes']} yes, {count['no']} no, {count['not looked at']} not looked at, of {len(asked)}. Nothing has been created.")
    return 0 if count["yes"] == len(asked) else 1


def ask_all(job):
    asked = {}
    for name, question in QUESTIONS.items():
        a = asked[name] = answer(job, name, asked)
        print(f"\n{a['answer'] if a['answer'] == 'yes' else a['answer'].upper()}, {name}: {question.question} ({a['seconds']} s)\n    {a['said']}")
        if a["do"]:
            print(f"    What to do: {a['do']}")
        if job.github and a["answer"] != "yes" and not a["said"].startswith("it has no sense without"):
            text = (a["said"] + (f" What to do: {a['do']}" if a["do"] else "")).replace("%", "%25").replace("\r", "").replace("\n", "%0A")
            print(f"::{'error' if a['answer'] == 'no' else 'warning'} title=infra: {name}::{text}")
        sys.stdout.flush()
    return asked


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("Cut halfway. If Terraform was planning, it has let go of the state before ending.")
