#!/usr/bin/env python3
"""The pipeline of the experiment: the campaign from GitHub, a session at a time, each round in a job of its own (Task 12,
ADR 0033). .github/workflows/experiment.yaml runs it, in a container of its image (campaign/Dockerfile).

    python3 campaign/pipeline.py plan                               # the job plan: what is measured, at which commit, which rounds
    python3 campaign/pipeline.py round                              # a job round, in AKS: the next round of the session
    python3 campaign/pipeline.py round --cluster kind --keep DIR    # the rehearsal, with kind inside the machine of GitHub

What was typed in the form comes by the environment, never into a command: CLUSTER (kind or aks), PLAN (a file of campaign/),
SESSION (its number) and REVISION (a branch, a tag or a commit; in AKS the tag of the campaign, in kind this commit if empty).

plan has no pass. It looks that the plan is one, that the session is in it, that it isn't for kind on a desktop (no
[machine]), and in AKS that the revision is in the history of main: the jobs round check it out and run it next to the pass
of Azure, and Azure believes only main. It says which commit they check out, and the rounds of the session, a job each.

round goes step by step, and stops at the first that doesn't say yes; but save, which runs always:

    commit    this checkout is what plan checked
    door      in AKS, the paper of GitHub for a pass of Azure (azure/infra.py), and with it a kubeconfig of its own with the
              cluster and nothing else, which is all that the campaign gets: never the variables of Azure nor of GitHub. In
              kind, the kubeconfig of kind
    restore   what was measured before, by the jobs before and by the session before, from where it is kept: the storage of
              the state of Terraform, under campaign/<plan>/, never a state of it. In kind, a folder
    round     campaign/campaign.py run --round next: the first round of the session with something left to do, and no attempt
              that couldn't end before GitHub cuts the job at 6 h. Each minute, what changed is kept: a job that dies loses its
              last minute, and a run that it cut still counts as one of its three attempts (ADR 0011)
    save      what is left to keep, also when it was cut
    index     the index and the tables, and measures.csv for the job of the analysis, which has no pass

The storage is asked by HTTP, by hand: List Blobs, Get Blob and Put Blob, only what WRITES lets, and never a delete. What
it says goes through azure/public.py: the log of a job is public. Exit code: 0 if the round ended, also with runs missing (a
warning) or with its time up (the next job goes on with it); 1 if not; 130 if it was cut. Only the standard library of
Python, and kubectl.
"""
import argparse
import base64
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import signal
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "azure"))
import infra  # noqa: E402
from infra import No, NotLooked  # noqa: E402
from public import public  # noqa: E402

BASE = "main"
CAMPAIGN, TABLES = ROOT / "campaign/campaign.py", ROOT / "campaign/tables.py"
PLANS = re.compile(r"campaign/(?:lab/)?[a-z0-9][a-z0-9._-]*\.toml")
NAMES = re.compile(r"[a-z0-9][a-z0-9._-]*")
# Where the results are kept: the container of the states, which the identity already writes, under a folder of its own.
CONTAINER, PREFIX = "tfstate", "campaign"
BUDGET = "5h15m"            # what a job gives the campaign: GitHub cuts it at 6 h, and the image, restoring and the index take minutes
EVERY = 60                  # s between two times that what changed is kept
LIMIT = 900_000             # bytes of what goes to the job of the analysis: GitHub passes 1 MB of outputs of a job
KEPT = re.compile(r"(?:campaign\.json|[a-z0-9][a-z0-9._-]*\.tar\.gz)")      # what may be kept, and nothing else
# What a campaign gets from here: the cluster, and nothing of Azure nor of GitHub. The CI looks that it gets no more.
GIVEN = ("PATH", "LANG", "TZ")


def say(step, answer, text, do=""):
    print(f"\n{answer if answer == 'yes' else answer.upper()}, {step}: {public(text)}" + (f"\n    What to do: {public(do)}" if do else ""), flush=True)
    if "GITHUB_ACTIONS" in os.environ and answer != "yes":
        kind = "warning" if answer == "note" else "error"
        print(f"::{kind} title=experiment: {step}::{public(text + (' What to do: ' + do if do else '')).replace(chr(10), '%0A')}", flush=True)


class Steps:
    """The steps, in order, each with what it said; it stops at the first that doesn't say yes."""

    def __init__(self):
        self.done = []

    def __call__(self, name, do, *more):
        try:
            out = do(*more)
        except No as no:
            self.done.append((name, "no", no.why, no.do))
            say(*self.done[-1])
            raise
        except NotLooked as why:
            self.done.append((name, "not looked at", str(why), ""))
            say(*self.done[-1])
            raise
        said = out[-1] if isinstance(out, tuple) else out
        self.done.append((name, "yes", said, ""))
        say(name, "yes", said)
        return out

    def table(self, title):
        rows = (f"| {name} | {({'yes': '✅', 'no': '❌'}).get(answer, '❔ ' + answer + ':')} {public(text)}"
                f"{'<br>What to do: ' + public(do) if do else ''} |".replace("\n", " ") for name, answer, text, do in self.done)
        return f"## {title}\n\n| Step | |\n|---|---|\n" + "\n".join(rows) + "\n"


def write(file, text):
    if file:
        with open(file, "a") as f:
            f.write(text)


# The plan, without any pass

def github(path, raw=False):
    """A question to GitHub about this repository, with the token of the job, which only reads."""
    token = os.environ.get("GITHUB_TOKEN")
    headers = ({"Authorization": f"Bearer {token}"} if token else {}) | ({"Accept": "application/vnd.github.raw+json"} if raw else {})
    status, _, text = infra.http("GET", f"https://api.github.com/repos/{infra.REPO}/{path}", headers)
    # 422: a name that isn't a branch, a tag nor a commit.
    if status in (404, 422):
        return None
    if status != 200:
        raise NotLooked(f"GitHub doesn't say ({status}): {path.split('?')[0]}")
    return text if raw else json.loads(text)


def revision(cluster):
    """The commit that the jobs check out: what was asked for, and in AKS only one of the history of main."""
    asked = os.environ.get("REVISION", "").strip()
    if not asked:
        if cluster == "aks":
            raise No("no revision: in AKS the campaign is measured at a tag", "the tag of the campaign, which Argo CD reads (infra.yaml, revision)")
        asked = os.environ.get("GITHUB_SHA", "")
    if not infra.REVISION.fullmatch(asked) or ".." in asked:
        raise No(f"«{asked[:100]}» isn't a name of a branch, a tag or a commit", "the tag of the campaign, or main")
    found = github(f"commits/{urllib.parse.quote(asked, safe='')}")
    if not found:
        raise No(f"there is no {asked} in {infra.REPO}", "a branch or a tag that is on GitHub, pushed")
    sha = found["sha"]
    if cluster == "kind":
        return sha, f"{asked}, at {sha[:12]}: in kind, with no pass, any commit"
    # Behind or the same as main: it is in its history, so every line of it went into main by a pull request with the CI green.
    status = (github(f"compare/{BASE}...{sha}") or {}).get("status")
    if status not in ("behind", "identical"):
        raise No(f"{asked} ({sha[:12]}) isn't in the history of {BASE} ({status}): its code would run next to the pass of Azure, which believes "
                 f"only {BASE}", f"a tag of a commit of {BASE}")
    return sha, f"{asked}, at {sha[:12]}, in the history of {BASE}"


def rounds(plan, session):
    """The numbers of the rounds of a session: they go on from one session to the next."""
    before = sum(plan["sessions"][:session - 1])
    return list(range(before + 1, before + plan["sessions"][session - 1] + 1))


def read(path, sha, cluster, session):
    """The plan, as it is at that commit, and the rounds of the session."""
    if not PLANS.fullmatch(path):
        raise No(f"«{path[:100]}» isn't a plan of campaign/", "campaign/<name>.toml, or campaign/lab/<name>.toml")
    text = github(f"contents/{path}?ref={sha}", raw=True)
    if text is None:
        raise No(f"there is no {path} at {sha[:12]}", "a plan that is in that commit")
    try:
        plan = tomllib.loads(text)
        assert NAMES.fullmatch(plan["name"]) and plan["sessions"] and all(isinstance(n, int) and n > 0 for n in plan["sessions"])
    except (tomllib.TOMLDecodeError, KeyError, TypeError, AssertionError):
        raise No(f"{path} isn't a plan: its name, and its sessions as [3, 2]", "campaign/README.md («The plan»)") from None
    if "machine" in plan:
        raise No(f"{path} is for kind on a desktop ([machine]): it looks at the CPU of the desktop, which a machine of GitHub doesn't have",
                 "a plan without [machine]: in kind, campaign/lab/github.toml; in AKS, that of the campaign")
    if not 1 <= session <= len(plan["sessions"]):
        raise No(f"{path} has {len(plan['sessions'])} sessions, and not a session {session}", "the number of the session, from 1")
    numbers = rounds(plan, session)
    return plan, numbers, f"{path}: {plan['name']}, session {session} of {len(plan['sessions'])}, rounds {', '.join(map(str, numbers))}"


def plan_job(args):
    steps, cluster = Steps(), os.environ.get("CLUSTER", "kind")
    try:
        if cluster not in ("kind", "aks"):
            raise SystemExit(f"CLUSTER is kind or aks, and not {cluster[:20]}")
        try:
            session = int(os.environ.get("SESSION", "1"))
        except ValueError:
            session = 0
        sha, _ = steps("revision", revision, cluster)
        plan, numbers, _ = steps("plan", read, os.environ.get("PLAN", ""), sha, cluster, session)
    except (No, NotLooked):
        write(args.summary, steps.table("What is measured"))
        return 1
    write(args.summary, steps.table("What is measured") + (
        f"\n{len(numbers)} rounds, a job each: the author approves each one when it begins.\n" if cluster == "aks" else ""))
    write(args.output, f"sha={sha}\nrounds={json.dumps(numbers)}\nplan={os.environ['PLAN']}\nname={plan['name']}\n")
    return 0


# Where what was measured is kept

def request(method, url, headers, data=None):
    """What a server answers, in bytes: the code, the headers and the body. A failure of the network, or of the server, is
    tried again: a round costs hours, and an approval."""
    for wait in (2, 10, 30, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers), timeout=60) as answer:
                return answer.status, {k.lower(): v for k, v in answer.headers.items()}, answer.read()
        except urllib.error.HTTPError as error:
            if wait and (error.code >= 500 or error.code == 429):
                time.sleep(wait)
                continue
            return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if not wait:
                raise NotLooked(f"{urllib.parse.urlsplit(url).hostname} doesn't answer: {getattr(error, 'reason', error)}") from None
            time.sleep(wait)


def writes(method, blob):
    """Whether this script may do that: read anything of its folder, and write only what a campaign keeps, in it. Never a
    state of Terraform, never a delete. The CI compares it with ci/jobs.toml."""
    folder, _, name = blob.rpartition("/")
    if method == "GET":
        return blob == "" or blob.startswith(f"{PREFIX}/")
    return method == "PUT" and folder.startswith(f"{PREFIX}/") and folder.count("/") == 1 and NAMES.fullmatch(folder.split("/")[1]) and bool(KEPT.fullmatch(name))


# What it may do in the storage, as ci/jobs.toml says it.
WRITES = {"PUT": f"{CONTAINER}/{PREFIX}/<plan>/<run>.tar.gz and campaign.json"}


class Storage:
    """The storage of the state of Terraform, under campaign/<plan>/: the identity already writes there, the states. Nothing is
    ever deleted, and the storage keeps each version that is written over for 30 days."""

    def __init__(self, account, bearer, name):
        self.url, self.folder = f"https://{account}.blob.core.windows.net/{CONTAINER}", f"{PREFIX}/{name}"
        self.headers = {"Authorization": bearer, "x-ms-version": "2023-11-03"}
        self.where = f"the storage of the state, in {CONTAINER}/{self.folder}/"

    def call(self, method, blob="", query=None, data=None):
        if not writes(method, blob):
            raise SystemExit(f"{method} {blob or 'the list'} isn't among what this script may do in the storage")
        url = f"{self.url}/{urllib.parse.quote(blob)}" if blob else self.url
        headers = self.headers | ({"x-ms-blob-type": "BlockBlob", "Content-Type": "application/octet-stream"} if method == "PUT" else {})
        status, said, body = request(method, url + ("?" + urllib.parse.urlencode(query) if query else ""), headers, data)
        if status == 403:
            raise No(f"the storage refuses it ({said.get('x-ms-error-code', '403')})",
                     "its permission over the state, Storage Blob Data Contributor on tfstate: terraform/bootstrap.sh")
        if status not in (200, 201):
            raise NotLooked(f"the storage says {status} ({said.get('x-ms-error-code', 'no reason')}) to {method} {blob or 'the list'}")
        return body

    def names(self):
        found, marker = [], None
        while True:
            query = {"restype": "container", "comp": "list", "prefix": f"{self.folder}/"} | ({"marker": marker} if marker else {})
            listed = ElementTree.fromstring(self.call("GET", query=query))
            found += [n.text.removeprefix(f"{self.folder}/") for n in listed.iter("Name")]
            if not (marker := listed.findtext("NextMarker")):
                return sorted(found)

    def get(self, name):
        return self.call("GET", f"{self.folder}/{name}")

    def put(self, name, data):
        self.call("PUT", f"{self.folder}/{name}", data=data)


class Folder:
    """Where a rehearsal keeps what it measured, as the storage would: a folder of the machine."""

    def __init__(self, path, name):
        self.path = pathlib.Path(path).resolve() / name
        self.path.mkdir(parents=True, exist_ok=True)
        self.where = f"the folder {self.path}"

    def names(self):
        return sorted(p.name for p in self.path.iterdir())

    def get(self, name):
        return (self.path / name).read_bytes()

    def put(self, name, data):
        if not KEPT.fullmatch(name):
            raise SystemExit(f"{name} isn't what a campaign keeps")
        (self.path / name).write_bytes(data)


def things(out, name):
    """What is kept of a campaign: each attempt, its directory, and campaign.json. Never what is written again from them."""
    found = {p.name + ".tar.gz": p for p in sorted(out.iterdir()) if p.is_dir() and p.name.startswith(f"{name}-")} if out.exists() else {}
    return found | ({"campaign.json": out / "campaign.json"} if (out / "campaign.json").exists() else {})


def fingerprint(path):
    digest = hashlib.sha256()
    for f in [path] if path.is_file() else sorted(f for f in path.rglob("*") if f.is_file()):
        s = f.stat()
        digest.update(f"{f.relative_to(path.parent)} {s.st_size} {s.st_mtime_ns}\n".encode())
    return digest.hexdigest()


def pack(path):
    if path.is_file():
        return path.read_bytes()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        tar.add(path, arcname=path.name)
    return buffer.getvalue()


class Keeper:
    """What has been kept and what hasn't, and keeping it: now, and every minute while a round goes on."""

    def __init__(self, where, out, name):
        self.where, self.out, self.name, self.kept, self.lock = where, out, name, {}, threading.Lock()
        self.over, self.thread, self.failed = threading.Event(), None, None

    def restore(self):
        self.out.mkdir(parents=True, exist_ok=True)
        names = self.where.names()
        if strange := [n for n in names if not KEPT.fullmatch(n)]:
            raise No(f"{self.where.where} has what isn't of a campaign: {', '.join(strange[:5])}", "look at it: nothing here wrote it")
        runs = 0
        for blob in names:
            data = self.where.get(blob)
            if blob == "campaign.json":
                (self.out / blob).write_bytes(data)
                continue
            top = blob.removesuffix(".tar.gz")
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                if any(m.name != top and not m.name.startswith(f"{top}/") for m in tar.getmembers()):
                    raise No(f"{blob} has what isn't of its run", "look at it: nothing here wrote it")
                tar.extractall(self.out, filter="data")
            runs += 1
        self.kept = {blob: fingerprint(path) for blob, path in things(self.out, self.name).items()}
        before = "campaign.json and " if "campaign.json" in names else ""
        return f"{before}{runs} attempts measured before, from {self.where.where}" if names else f"nothing measured before, in {self.where.where}: it begins"

    def save(self, last=False):
        """What changed since it was kept. A directory that is being written may fail to pack: next time; the last time, not."""
        with self.lock:
            saved = []
            for blob, path in things(self.out, self.name).items():
                try:
                    now = fingerprint(path)
                    if self.kept.get(blob) == now:
                        continue
                    data = pack(path)
                except (OSError, tarfile.TarError):
                    if last:
                        raise
                    continue
                self.where.put(blob, data)
                self.kept[blob], saved = now, saved + [blob]
            return saved

    def start(self):
        def keep():
            while not self.over.wait(EVERY):
                try:
                    self.save()
                except (No, NotLooked) as why:
                    self.failed = str(getattr(why, "why", why))
        self.thread = threading.Thread(target=keep, daemon=True)
        self.thread.start()

    def stop(self):
        self.over.set()
        if self.thread:
            self.thread.join()


# A round

def same_commit():
    """This checkout is the commit that the job plan checked: in AKS, one of the history of main."""
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    expected = os.environ.get("EXPECTED", "")
    if expected and head != expected:
        raise No(f"this checkout is {head[:12] or 'no commit'}, and plan checked {expected[:12]}", "the job checks out what plan said: .github/workflows/experiment.yaml")
    return f"{head[:12]}, which plan checked" if expected else f"{head[:12]}"


def door_aks(home):
    """The cluster of AKS from this job: the paper of GitHub for the passes of Azure, its credentials, and a kubeconfig of
    its own, in a folder of this process. The same way as the pipeline of the infrastructure (ADR 0030 and 0031)."""
    job = infra.Job()
    infra.paper(job)
    infra.environment(job)
    infra.enter(job, infra.AZURE, infra.AKS, infra.STORAGE)
    server, authority, bearer = job.cluster()
    job.kube = server, ssl.create_default_context(cadata=authority), bearer
    if (status := infra.kube(job, "/api/v1/namespaces/kube-system")[0]) != 200:
        raise No(f"the cluster doesn't take the pass of the identity ({status})",
                 "its permission over the cluster, Azure Kubernetes Service RBAC Cluster Admin over boutique-cluster: terraform/bootstrap.sh")
    if not os.environ.get("STATE_ACCOUNT"):
        raise No("the job doesn't have AZURE_STATE_ACCOUNT, where what was measured is kept", "a secret of the environment azure: terraform/bootstrap.sh")
    config = home / "kubeconfig"
    config.touch(mode=0o600)
    config.write_text(json.dumps(infra.kubeconfig(server, authority, bearer)))
    return config, job.bearer(infra.STORAGE)["Authorization"], "the paper of GitHub for a pass of Azure, and a kubeconfig with the cluster and nothing else"


def door_kind(config):
    config = pathlib.Path(config).resolve()
    if not config.is_file():
        raise No(f"there is no kubeconfig in {config}", "campaign/rehearse.sh writes it, with the cluster of kind")
    if (status := subprocess.run(["kubectl", "get", "--raw", "/readyz"], env=given(config.parent, config), capture_output=True)).returncode:
        raise No(f"the cluster of kind doesn't answer: {status.stderr.decode()[-200:].strip()}", "campaign/rehearse.sh")
    return config, None, f"the cluster of kind, from {config}"


def given(home, config):
    """All that a campaign gets: a home, the kubeconfig, and what the shell needs. Not the variables of Azure nor of GitHub."""
    return {k: v for k, v in os.environ.items() if k in GIVEN} | {"HOME": str(home), "KUBECONFIG": str(config), "PYTHONUNBUFFERED": "1",
                                                                  "PYTHONDONTWRITEBYTECODE": "1"}


# What campaign.py says of how it ended, and whether the round did.
ENDED = {0: ("yes", "the round ended, and each run of it counts, or there was nothing left to do"),
         1: ("note", "the round ended, with runs missing after three attempts: the index says which, and the campaign goes on"),
         3: ("note", "its time was up before the round ended: the next job goes on with what is left")}


def play(plan, session, budget, out, env):
    """campaign.py, with the next round of the session; what it says, through public.py."""
    command = [sys.executable, str(CAMPAIGN), "run", plan, "--session", str(session), "--round", "next", "--for", budget, "--out", str(out)]
    child = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        for line in child.stdout:
            print("  " + public(line.rstrip()), flush=True)
        code = child.wait()
    except KeyboardInterrupt:
        # As Ctrl+C for it: the run that was going on stops, its load and its fault too, and it is kept as cut (k6/run.sh).
        child.send_signal(signal.SIGTERM)
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            pass
        raise
    if code in ENDED:
        answer, text = ENDED[code]
        if answer == "note":
            say("round", "note", text)
        return text
    raise No(f"the campaign couldn't go on ({code}): what it said, above", "what it says, and then the same session again: it goes on from there")


def index(plan, out, env):
    """The index and the tables, from the files of every run, and what the job of the analysis needs: measures.csv, small."""
    done = subprocess.run([sys.executable, str(CAMPAIGN), "index", plan, "--out", str(out)], cwd=ROOT, env=env, capture_output=True, text=True)
    lines = [public(line) for line in done.stdout.splitlines()]
    print("\n".join("  " + line for line in lines), flush=True)
    if not (out / "index.csv").exists():
        raise NotLooked(f"campaign.py wrote no index: {public(done.stderr.strip()[-300:])}")
    tables = subprocess.run([sys.executable, str(TABLES), plan, "--out", str(out.parent)], cwd=ROOT, env=env, capture_output=True, text=True)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name in ("measures.csv", "index.csv", "tables/tables.md"):
            if (out / name).exists():
                tar.add(out / name, arcname=f"{out.name}/{name}")
    measures = base64.b64encode(buffer.getvalue()).decode()
    if len(measures) > LIMIT:
        raise No(f"measures.csv and the index take {len(measures)} bytes, and GitHub passes {LIMIT} to the next job", "the analysis, by hand: analysis/run.sh")
    status = [line.split(". ")[0] for line in lines if re.match(r"\d+ runs in the plan", line)][-1:]
    return measures, public(tables.stdout) if not tables.returncode else "", f"measures.csv for the analysis{': ' + status[0] if status else ''}"


def last_save(keeper, where):
    try:
        return f"{len(keeper.save(last=True))} things changed since the last time, kept in {where.where}"
    except (OSError, tarfile.TarError) as why:
        raise No(f"what was measured couldn't be packed: {why}", "it is in the results of this job, which go with it: the same session again goes on from what was kept") from None


def round_job(args):
    steps, code = Steps(), 1
    plan_file = os.environ.get("PLAN", "")
    if not PLANS.fullmatch(plan_file) or not (ROOT / plan_file).is_file():
        raise SystemExit(f"PLAN is a plan of campaign/ in this checkout, and not {plan_file[:100]}")
    plan, session = tomllib.loads((ROOT / plan_file).read_text()), int(os.environ.get("SESSION", "1"))
    out = pathlib.Path(args.results).resolve() / plan["name"]
    home = pathlib.Path(tempfile.mkdtemp(prefix="experiment-"))
    keeper, tables = None, ""
    try:
        steps("commit", same_commit)
        if args.cluster == "aks":
            config, bearer, _ = steps("door", door_aks, home)
            where = Storage(os.environ.get("STATE_ACCOUNT", ""), bearer, plan["name"])
        else:
            config, _, _ = steps("door", door_kind, args.kubeconfig or os.environ.get("KUBECONFIG", ""))
            where = Folder(args.keep, plan["name"])
        env = given(home, config)
        keeper = Keeper(where, out, plan["name"])
        steps("restore", keeper.restore)
        keeper.start()
        try:
            steps("round", play, plan_file, session, args.budget, out, env)
            played = True
        except (No, NotLooked):
            played = False
        finally:
            keeper.stop()
        # Also when the round said no: what it measured is kept. Cut, below.
        steps("save", last_save, keeper, where)
        if keeper.failed:
            say("save", "note", f"keeping it failed once while the round went on, and the next time it was kept: {keeper.failed}")
        if played:
            measures, tables, _ = steps("index", index, plan_file, out, env)
            write(args.output, f"measures={measures}\n")
            code = 0
    except (No, NotLooked):
        pass
    except KeyboardInterrupt:
        code = 130
        if keeper:
            try:
                keeper.stop()
                keeper.save(last=True)
                print("\nCut halfway: what was measured is kept, and the run that was going on counts as cut.", file=sys.stderr)
            except (No, NotLooked, OSError, tarfile.TarError) as why:
                print(f"\nCut halfway, and what changed in its last minute wasn't kept: {public(str(why))}", file=sys.stderr)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    write(args.summary, steps.table(f"Session {session} of {plan['name']}, {args.cluster}") + (f"\n<details><summary>The tables</summary>\n\n{tables}\n</details>\n"
                                                                                               if tables else ""))
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["plan", "round"])
    parser.add_argument("--cluster", choices=["aks", "kind"], default=os.environ.get("CLUSTER", "aks"), help="round: where (aks)")
    parser.add_argument("--kubeconfig", help="round, in kind: the kubeconfig of kind (KUBECONFIG)")
    parser.add_argument("--keep", help="round, in kind: the folder where what was measured is kept between jobs")
    parser.add_argument("--results", default=str(ROOT / "results"), help="round: where the results go (results)")
    parser.add_argument("--for", dest="budget", default=BUDGET, help=f"round: the time of the campaign in this job ({BUDGET})")
    parser.add_argument("--summary", help="a file where the table of the steps is added")
    parser.add_argument("--output", help="the outputs of the job (GITHUB_OUTPUT)")
    args = parser.parse_args()
    if args.command == "round" and args.cluster == "kind" and not args.keep:
        parser.error("round in kind needs --keep, the folder where what was measured is kept")

    def cut(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, cut)      # GitHub, cancelling: as Ctrl+C
    return plan_job(args) if args.command == "plan" else round_job(args)


if __name__ == "__main__":
    sys.exit(main())
