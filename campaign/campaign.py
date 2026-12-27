#!/usr/bin/env python3
"""Run every experiment of a plan, one after another, and go on where it was if it is stopped (README.md).

    python3 campaign/campaign.py plan campaign/pilot.toml       # the order and how long it takes; runs nothing
    python3 campaign/campaign.py run campaign/pilot.toml        # all of it, or what is missing
    python3 campaign/campaign.py index campaign/pilot.toml      # a row for each run, and what is missing

For each run it deploys the scenario from scratch (argocd/scenario.py), runs the experiment (k6/run.sh), deletes the
scenario, exports what Prometheus has of it (observability/export.py) and says whether it counts (results.py). One that
doesn't is repeated at once, and never because of its number (ADR 0011).

run takes --session N, --round N (or next), --run ID (several), and --for 5h15m, which begins nothing that couldn't end
within that time. Exit code: 0 if every run is there and valid; 1 if one is missing; 2 if it couldn't go on; 3 if its time
was up.
"""
import argparse
import contextlib
import csv
import datetime
import fcntl
import json
import os
import pathlib
import random
import re
import signal
import subprocess
import sys
import threading
import time
import tomllib
import traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
for folder in ("argocd", "chaos", "campaign"):
    sys.path.insert(0, str(ROOT / folder))
import results  # noqa: E402
import scenario  # noqa: E402
from inject import experiments, get, iso, kubectl, seconds  # noqa: E402

SCENARIOS = {"a0", "a", "b", "c", "d", "c-prime"}
IN_A_ROW = 4            # attempts in a row that fail before giving up: it is the cluster, not the run
DEPLOYS = 3             # times that a scenario is deployed before giving up
PATIENCE = 1800         # s that it waits for the machine to be quiet
LATE = 45               # s until the last readings of a run are in Prometheus (observability/rules.yaml)
OVERHEAD = 75           # s around each run: the scenario up and down, the checks, the export
MARGIN = 600            # s past its length after which a run is stuck
PULLING = 300           # s that a registry may refuse an image before giving up
PAUSE = "registry.k8s.io/pause:3.10"


class Stop(Exception):
    """The campaign can't go on, whatever the next run is."""


class TimeUp(Exception):
    """The time that it was given is over before the next attempt could end: the same command goes on."""


def say(text):
    print(f"{datetime.datetime.now():%H:%M:%S}  {text}", flush=True)


# The plan and its order

def read_plan(path):
    plan = tomllib.loads(pathlib.Path(path).read_text())
    for name, e in plan["experiments"].items():
        if unknown := set(e["scenarios"]) - SCENARIOS:
            raise Stop(f"{name}: there is no scenario {', '.join(sorted(unknown))}")
        if "a0" in e["scenarios"] and e.get("fault"):
            raise Stop(f"{name}: A0 is only for the load without a fault: without a mesh, nothing is comparable")
        if "fault" in e and not (ROOT / e["fault"]).exists():
            raise Stop(f"{name}: there is no {e['fault']}")
        # What H1 compares is the step at the rate of the campaign: without it, every run would count and have no number.
        if "steps" in e and plan["load"]["rate"] not in e["steps"]:
            raise Stop(f"{name}: its steps {e['steps']} don't have the rate of the campaign, {plan['load']['rate']}")
    return plan


def cells(plan):
    """Every run of the plan, in its order: each experiment is a block, with its scenarios one after another, drawn from
    the seed; and every second round goes backwards (ADR 0011)."""
    out = []

    def add(name, experiment, which, session, number):
        out.append({"id": name, "experiment": experiment, "scenario": which, "session": session, "round": number,
                    "position": len(out) + 1, **plan["experiments"].get(experiment, {})})

    number = 0
    for session, rounds in enumerate(plan["sessions"], 1):
        for i in range(rounds):
            if i == 0 and plan.get("reference"):
                add(f"ref-{session}-0", "ref", plan["reference"]["scenario"], session, number + 1)
            number += 1
            draw = random.Random(f"{plan['seed']}/{session}/{i // 2}")
            for experiment in draw.sample(sorted(plan["experiments"]), len(plan["experiments"])):
                block = sorted(plan["experiments"][experiment]["scenarios"])
                block = draw.sample(block, len(block))
                for which in reversed(block) if i % 2 else block:
                    add(f"r{number}-{experiment}-{which}", experiment, which, session, number)
            if plan.get("reference"):
                add(f"ref-{session}-{i + 1}", "ref", plan["reference"]["scenario"], session, number)
    return out


def roles(cell):
    if cell.get("steps"):
        return ["calibration"]
    return [] if "intruder" in cell.get("fault", "") else ["load", "witness"]


def pending(out, plan, cell):
    """Whether a run has something left to do: no attempt of it counts, and it may be tried again."""
    tried = results.found(out, plan, cell)
    return not any(results.judge(d, plan, cell)["valid"] for d in tried) and len(tried) < plan["attempts"]


def next_round(out, plan, todo):
    """The first round with something left to do; None if there is none."""
    return next((c["round"] for c in todo if pending(out, plan, c)), None)


def fits(deadline, plan, cell):
    """Whether an attempt of the run can end before the time that was given is over."""
    return not deadline or time.time() + length(plan, cell) + OVERHEAD + LATE <= deadline


def length(plan, cell):
    """How long a run lasts, in seconds."""
    if cell.get("steps"):
        return seconds(plan["load"]["warmup"]) + len(cell["steps"]) * seconds(cell["step"]) + 30
    return seconds(plan["load"]["warmup"]) + seconds(plan["load"]["duration"]) + 30 if roles(cell) else 70


# What is measured

def commit():
    """The commit of this checkout, which can't have changes on top of it."""
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout.strip()
    if changed := git("status", "--porcelain", "--untracked-files=no"):
        raise Stop(f"this checkout has changes that aren't in any commit, and the runs would measure them: {changed}")
    return git("rev-parse", "HEAD")


def same_campaign(out, path, plan, head, why):
    """The plan and the commit are those that these results were begun with; the first time, it writes them down."""
    record = out / "campaign.json"
    now = {"plan": plan, "order": [c["id"] for c in cells(plan)]}
    if not record.exists():
        record.write_text(json.dumps({**now, "file": str(path), "commits": [{"commit": head, "since": iso(time.time())}]}, indent=1) + "\n")
        return
    before = json.loads(record.read_text())
    if {k: before[k] for k in now} != now:
        raise Stop(f"{path} isn't the plan that {out} was begun with: give the new one another name")
    if before["commits"][-1]["commit"] != head:
        if not why:
            raise Stop(f"{out} was measured at {before['commits'][-1]['commit'][:8]}, and this is {head[:8]}. With --why 'the "
                       "reason', it goes on and the reason stays in campaign.json")
        before["commits"].append({"commit": head, "since": iso(time.time()), "why": why})
        record.write_text(json.dumps(before, indent=1) + "\n")


# Before each run

def behind(head):
    """The applications of this repository that Argo CD doesn't have at a commit yet."""
    git, late = scenario.application("tools")["spec"]["source"]["repoURL"], []
    for app in get("applications.argoproj.io", "-n", scenario.ARGOCD)["items"]:
        name, spec, sync = app["metadata"]["name"], app["spec"], app.get("status", {}).get("sync", {})
        if not any(s["repoURL"] == git for s in spec.get("sources") or [spec["source"]]):
            continue
        at = sync.get("revisions") or [sync.get("revision", "")]
        # The scenarios are only synced when one is brought up.
        if head not in at or (not name.startswith("boutique-") and (sync.get("status") != "Synced" or "operation" in app)):
            late.append(f"{name} ({sync.get('status', 'Unknown')}, at {', '.join(r[:8] for r in at)})")
    return late


def ready_at(head):
    """The tools are ready, and Argo CD has everything at the commit of this checkout: otherwise it would sync it in the
    middle of a run."""
    if behind(head):
        say(f"waiting for Argo CD to read {head[:8]}")
        for app in get("applications.argoproj.io", "-n", scenario.ARGOCD)["items"]:
            scenario.patch(app["metadata"]["name"], {"metadata": {"annotations": {"argocd.argoproj.io/refresh": "normal"}}})
        scenario.poll(180, lambda: not behind(head), every=5)
    if late := behind(head):
        raise Stop(f"this checkout is {head[:8]}, and these applications aren't: {'; '.join(late)}. Push it, or have them read "
                   "this branch (argocd/README.md)")
    if problems := scenario.missing_tools():
        raise Stop("the tools aren't ready: " + "; ".join(problems))
    # A production would deploy each new commit in the middle of a run, and the internet would reach it (ADR 0029).
    if following := scenario.production():
        raise Stop(f"{following} plays production, and follows git by itself: argocd/scenario.py production none")


def deployed(name):
    """A scenario as Argo CD deploys it."""
    return kubectl("kustomize", str(ROOT / "kustomize/overlays" / name))


def images(plan):
    """Every image that a run needs, on every node that may need it: otherwise it would be downloaded in the middle of a
    run. A DaemonSet for each pool mounts each image as a volume, so the node has to download it and nothing runs."""
    read = lambda *files: "\n".join((ROOT / f).read_text() for f in files)
    used = {s for e in plan["experiments"].values() for s in e["scenarios"]}
    shop = "\n".join(deployed(s) for s in sorted(used))
    faults = {e["fault"] for e in plan["experiments"].values() if e.get("fault", "").startswith("isolation/")}
    proxy = read("values/istiod-values.yaml")
    pools = {"app": shop + proxy + read(*sorted(faults)), "carga": proxy + read("k6/job.yaml")}
    names = []
    for pool, text in pools.items():
        wanted = sorted(set(re.findall(r"^\s*(?:- )?image: (\S+)\s*$", text, flags=re.MULTILINE)))
        names.append(name := f"images-{pool}")
        labels = {"app.kubernetes.io/name": name}
        volumes = [{"name": f"image-{i}", "image": {"reference": w}} for i, w in enumerate(wanted)]
        tolerations = [{"key": "pool", "operator": "Equal", "value": pool, "effect": "NoSchedule"}]
        daemon = {"apiVersion": "apps/v1", "kind": "DaemonSet", "metadata": {"name": name, "namespace": "default", "labels": labels},
                  "spec": {"selector": {"matchLabels": labels}, "template": {"metadata": {"labels": labels}, "spec": {
                      "nodeSelector": {"pool": pool}, "tolerations": tolerations,
                      "automountServiceAccountToken": False, "terminationGracePeriodSeconds": 0, "volumes": volumes,
                      "containers": [{"name": "pause", "image": PAUSE,
                                      "volumeMounts": [{"name": v["name"], "mountPath": f"/{v['name']}"} for v in volumes]}]}}}}
        subprocess.run(["kubectl", "apply", "-f", "-"], input=json.dumps(daemon), text=True, capture_output=True, check=True)
    try:
        for pool, name in zip(pools, names):
            nodes, refused = len(get("nodes", "-l", f"pool={pool}")["items"]), {}

            def missing():
                """Why one will never get there: its registry goes on saying no."""
                pods = get("pods", "-n", "default", "-l", f"app.kubernetes.io/name={name}")["items"]
                waiting = [(p["spec"].get("nodeName"), c["state"]["waiting"]) for p in pods for c in p["status"].get("containerStatuses", [])
                           if "waiting" in c["state"]]
                for node, w in waiting:
                    if w["reason"] in ("ErrImagePull", "ImagePullBackOff") and time.time() - refused.setdefault(node, time.time()) > PULLING:
                        return f"{node}: {w.get('message', w['reason'])}"
                return None

            ready = lambda: get("daemonset", name, "-n", "default")["status"].get("numberReady", 0) == nodes > 0
            scenario.poll(900, lambda: ready() or missing(), every=2)
            if not ready():
                raise Stop(f"an image isn't on every node of {pool}: {missing() or 'it is taking more than 15 min'}")
        say("every image is on every node that needs it")
    finally:
        kubectl("delete", "daemonset", *names, "-n", "default", "--ignore-not-found", check=False)


def clean():
    """Nothing of another run: a load that goes on alone would be measured with the next one."""
    for job in get("jobs", "-n", "k6")["items"]:
        say(f"left by a run that was cut: the Job {job['metadata']['name']}, deleted")
        kubectl("delete", "job", job["metadata"]["name"], "-n", "k6", "--timeout=120s")
    for left in experiments():
        kind, name = left.split()
        where, name = name.split("/")
        say(f"left by a run that was cut: {left}, deleted")
        kubectl("delete", f"{kind}.chaos-mesh.org", name, "-n", where, "--timeout=60s", check=False)
        # Chaos Mesh keeps it until it has undone it in every pod. If it can't, it is taken off by force: its pods go right
        # below, with their scenario.
        if kubectl("get", f"{kind}.chaos-mesh.org", name, "-n", where, "--ignore-not-found", "-o", "name"):
            say(f"Chaos Mesh can't undo it: {left} is taken off by force, and its pods go with their scenario")
            kubectl("patch", f"{kind}.chaos-mesh.org", name, "-n", where, "--type", "merge", "-p", '{"metadata":{"finalizers":null}}')
    # And the staging of the CD, if its job was cut before it took it down.
    for s in sorted(SCENARIOS | {"staging"}):
        if scenario.get("namespace", f"boutique-{s}"):
            say(f"left from before: boutique-{s}, taken down")
            scenario.down(f"boutique-{s}")


class Machine(threading.Thread):
    """Only in kind, whose nodes share the machine with a desktop: every 5 s, the CPU that the desktop uses and the memory
    left."""

    FIELDS = ["time", "desktop_cpu", "free_mib"]

    def __init__(self, path=None):
        super().__init__(daemon=True)
        self.path, self.rows, self.over, self.last = path, [], threading.Event(), None

    def sample(self):
        read = lambda path: pathlib.Path(path).read_text()
        desktop = int(re.search(r"usage_usec (\d+)", read("/sys/fs/cgroup/user.slice/cpu.stat"))[1]) / 1e6
        free = int(re.search(r"MemAvailable:\s+(\d+) kB", read("/proc/meminfo"))[1]) // 1024
        now, before, self.last = time.time(), self.last, (time.time(), desktop)
        if before:
            self.rows.append([iso(now), round((desktop - before[1]) / (now - before[0]), 2), free])

    def run(self):
        self.sample()
        while not self.over.wait(5):
            self.sample()
        with self.path.open("w", newline="") as f:
            csv.writer(f).writerows([self.FIELDS, *self.rows])

    def stop(self):
        self.over.set()
        self.join()


def fresh_apiserver(node):
    """Only in kind: the API server started again, since it grows with every deployment and gives nothing back
    (kind/README.md#before-measuring)."""
    subprocess.run(["docker", "exec", node, "sh", "-c", "crictl stop $(crictl ps --name kube-apiserver -q)"], capture_output=True, check=True)
    answers = lambda: subprocess.run(["kubectl", "get", "--raw", "/readyz"], capture_output=True).returncode == 0
    time.sleep(10)
    if not scenario.poll(180, answers, every=3):
        raise Stop("the API server didn't come back")
    time.sleep(60)          # everybody asks it for everything again
    tools = lambda: not scenario.missing_tools()
    if not scenario.poll(300, tools, every=10):
        raise Stop("after starting the API server again: " + "; ".join(scenario.missing_tools()))


def quiet(limits):
    """Waits until the machine is quiet enough to measure."""
    deadline, said, restarted = time.time() + PATIENCE, False, False
    while limits:
        machine = Machine()
        machine.sample()
        time.sleep(5)
        machine.sample()
        _, desktop, free = machine.rows[0]
        if desktop <= limits["desktop_cpu"] and free >= limits["before_mib"]:
            return
        if free < limits["before_mib"] and not restarted:
            say(f"{free} MiB left with no scenario up, under {limits['before_mib']}: the API server is started again")
            fresh_apiserver(limits["control_plane"])
            restarted = True
            continue
        if time.time() > deadline:
            raise Stop(f"the machine isn't quiet in {PATIENCE // 60} min: {desktop} CPU used outside the cluster, {free} MiB left")
        if not said:
            say(f"waiting for a quiet machine: {desktop} CPU used outside the cluster, {free} MiB left")
            said = True
        time.sleep(15)


# A run

def deploy(namespace, head):
    """The scenario, from scratch, at the commit of the campaign."""
    for left in reversed(range(DEPLOYS)):
        try:
            scenario.up(namespace)
            break
        except (scenario.Problem, RuntimeError) as problem:
            say(f"{namespace} wasn't deployed: {problem}")
            if not left:
                raise Stop(f"{namespace} can't be deployed, {DEPLOYS} times") from None
            time.sleep(60)
    if (revision := scenario.state(scenario.application(namespace))[2]) != head:
        raise Stop(f"{namespace} is at {revision[:8]}, and the campaign at {head[:8]}: what Argo CD reads has changed")


def attempt(out, plan, cell, number, head):
    """One run, with its scenario deployed before and deleted after; its directory."""
    name, namespace = f"{plan['name']}-{cell['id']}-{number}", f"boutique-{cell['scenario']}"
    clean()
    quiet(plan.get("machine"))
    began = time.time()
    deploy(namespace, head)
    where = out / name
    where.mkdir(parents=True)
    # On which node each pod is: what changes most from one deployment to the next.
    nodes = {p["metadata"]["name"]: p["spec"]["nodeName"] for p in get("pods", "-n", namespace)["items"]}
    about = {**cell, "run": name, "attempt": number, "commit": head, "deploy": iso(began), "deploy_s": round(time.time() - began),
             "nodes": nodes}
    (where / "attempt.json").write_text(json.dumps(about, indent=1) + "\n")

    load = plan["load"]
    ours = {"OUT": str(out), "RATE": load["rate"], "WITNESS_RATE": load["witness"], "WARMUP": load["warmup"], "DURATION": load["duration"],
            "FAULT": cell.get("fault", ""), "FAULT_AT": load["fault_at"]}
    if cell.get("steps"):
        ours |= {"RATES": ",".join(map(str, cell["steps"])), "STEP": cell["step"], "STOP": "false"}
    env = {k: v for k, v in os.environ.items() if k not in ("RATES", "STEP", "STOP")}
    machine = Machine(where / "machine.csv") if plan.get("machine") else None
    if machine:
        machine.start()
    with (where / "output.txt").open("w") as log:
        child = subprocess.Popen([str(ROOT / "k6/run.sh"), namespace, name, *roles(cell)], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                 env=env | {k: str(v) for k, v in ours.items()})
        try:
            code = child.wait(timeout=length(plan, cell) + MARGIN)
        except subprocess.TimeoutExpired:
            child.terminate()
            code = child.wait(timeout=180)
            log.write(f"campaign: NOT VALID: still running {MARGIN} s after its length\n")
        except BaseException:
            # Stopped halfway: k6/run.sh stops the load and the fault, and nothing says that the run ended.
            child.terminate()
            child.wait(timeout=180)
            raise
        finally:
            if machine:
                machine.stop()
    (where / "done.json").write_text(json.dumps({"exit": code, "end": iso(time.time())}) + "\n")
    scenario.down(namespace)
    return where


@contextlib.contextmanager
def prometheus():
    """The address of Prometheus, for as long as it is needed."""
    forward = subprocess.Popen(["kubectl", "port-forward", "-n", "monitoring", "svc/kube-prometheus-stack-prometheus", ":9090"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        port = re.search(r"127\.0\.0\.1:(\d+)", forward.stdout.readline() or "")
        if not port:
            raise RuntimeError("no way to Prometheus")
        yield f"http://localhost:{port[1]}"
    finally:
        forward.terminate()


def export(where):
    """What Prometheus has of a run that ended, with the memory of the tools."""
    if not (where / "done.json").exists() or (where / "prometheus/manifest.json").exists():
        return
    begin, end = json.loads((where / "attempt.json").read_text()), json.loads((where / "done.json").read_text())
    time.sleep(max(0, scenario.when(end["end"]) + LATE - time.time()))
    platform = '{namespace=~"kube-system|monitoring|argocd"}'
    shop, run = f'{{namespace="boutique-{begin["scenario"]}"}}', f'{{run="{begin["run"]}"}}'
    # How many readings there are of the last minute: a hole doesn't show in a curve (results.py).
    queries = {"recorded_containers": f"max(count_over_time(namespace_pod_container:cpu_usage_seconds:rate1m{shop}[1m]))",
               "recorded_k6": f"max by (role) (count_over_time(namespace_role:k6_requests:rate1m{run}[1m]))",
               "platform_memory_bytes": f"namespace_pod_container:memory_working_set_bytes{platform}"}
    for _ in range(3):
        with contextlib.suppress(RuntimeError), prometheus() as url:
            done = subprocess.run([sys.executable, str(ROOT / "observability/export.py"), "--prometheus", url, "--start", begin["deploy"],
                                   "--end", end["end"], "--namespace", f"boutique-{begin['scenario']}", "--out", str(where / "prometheus"),
                                   *[a for q in queries.items() for a in ("--query", "=".join(q))]], capture_output=True, text=True)
            if done.returncode == 0:
                return
            say(f"{where.name}: not exported: {done.stderr.strip()[-300:]}")
        time.sleep(20)
    say(f"{where.name}: its measures are still in Prometheus, and nowhere else")


def run(args, plan, out):
    out.mkdir(parents=True, exist_ok=True)
    lock = (out / ".lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Stop(f"{out} is already being run, by another process") from None
    head = commit()
    todo = [c for c in cells(plan) if (not args.session or c["session"] == args.session) and (not args.run or c["id"] in args.run)]
    if args.run and (unknown := set(args.run) - {c["id"] for c in todo}):
        raise Stop(f"not in the plan: {', '.join(sorted(unknown))}")
    if args.round:
        number = next_round(out, plan, todo) if args.round == "next" else int(args.round)
        if number is None:
            say("nothing left to do" + (f" in session {args.session}" if args.session else ""))
            return 0
        if not (todo := [c for c in todo if c["round"] == number]):
            raise Stop(f"there is no round {number}" + (f" in session {args.session}" if args.session else ""))
        say(f"round {number}: {len(todo)} runs")
    deadline = time.time() + seconds(args.budget) if args.budget else None
    same_campaign(out, args.plan, plan, head, args.why)
    ready_at(head)
    images(plan)
    failed, gaps = 0, []
    for place, cell in enumerate(todo, 1):
        while True:
            tried = results.found(out, plan, cell)
            for where in tried:
                export(where)
            if any(results.judge(d, plan, cell)["valid"] for d in tried):
                break
            if len(tried) >= plan["attempts"]:
                gaps.append(cell["id"])
                say(f"{cell['id']}: not valid {len(tried)} times: it stays missing")
                break
            if commit() != head:
                raise Stop("this checkout is at another commit than when it was started")
            if not fits(deadline, plan, cell):
                raise TimeUp(f"{cell['id']} wouldn't end within the time given ({args.budget}): what is left goes on with the same command")
            say(f"{place} of {len(todo)}: {cell['id']}, attempt {len(tried) + 1}, {length(plan, cell) / 60:.0f} min")
            where = attempt(out, plan, cell, len(tried) + 1, head)
            export(where)
            verdict = results.judge(where, plan, cell)
            say(f"{where.name}: {results.line(verdict)}")
            results.write_index(out, plan, cells(plan))
            failed = 0 if verdict["valid"] else failed + 1
            if failed >= IN_A_ROW:
                raise Stop(f"{failed} attempts in a row weren't valid: it isn't the runs any more")
    say(f"{len(todo)} runs, {len(gaps)} missing" + (f": {', '.join(gaps)}" if gaps else ""))
    return 1 if gaps else 0


def show(plan):
    names = {"ref": "A, nothing happens", "e1": "load in steps", "e2": "pod-kill", "e2b": "gray failure", "e3i": "intruder",
             "e3n": "noisy neighbor"}
    total = 0
    for cell in cells(plan):
        print(f"{cell['position']:3d}  {total // 3600:.0f}h{total % 3600 // 60:02.0f}  {cell['id']:18} {names.get(cell['experiment'], '')}")
        total += length(plan, cell) + OVERHEAD
    print(f"\n{len(cells(plan))} runs, {total // 3600:.0f} h {total % 3600 // 60:.0f} min if none is repeated")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["plan", "run", "index"])
    parser.add_argument("plan", help="the plan (campaign/*.toml)")
    parser.add_argument("--out", help="where the results go (results/<name of the plan>)")
    parser.add_argument("--session", type=int, help="run: only this session of the plan")
    parser.add_argument("--run", action="append", metavar="ID", help="run: only this run of the plan; several")
    parser.add_argument("--round", help="run: only this round of the plan, with its reference runs; next, the first that has something left to do")
    parser.add_argument("--for", dest="budget", metavar="TIME", help="run: begin no attempt that couldn't end within this time, as 5h15m")
    parser.add_argument("--why", help="run: why it goes on at another commit than the one it was begun at")
    args = parser.parse_args()
    # A pipeline that is cancelled sends SIGTERM: as Ctrl+C.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if args.round and args.round != "next" and not args.round.isdigit():
        parser.error("--round is a number, or next")
    if args.budget and not seconds(args.budget):
        parser.error("--for is a time, as 5h15m")
    try:
        plan = read_plan(args.plan)
        out = pathlib.Path(args.out or ROOT / "results" / plan["name"]).resolve()
        if args.command == "plan":
            show(plan)
        elif args.command == "run":
            sys.exit(run(args, plan, out))
        else:
            sys.exit(results.print_index(results.write_index(out, plan, cells(plan)), out))
    except (Stop, scenario.Problem, RuntimeError) as problem:
        say(f"STOPPED: {problem}")
        sys.exit(2)
    except TimeUp as up:
        say(f"TIME IS UP: {up}")
        sys.exit(3)
    except Exception:
        # Python's own 1 would say that the runs ended and some are missing (fault 68).
        traceback.print_exc()
        say("STOPPED: it broke, above. The same command goes on from there, once it is put right")
        sys.exit(2)
    except KeyboardInterrupt:
        say("CUT: what was going on is kept as such, and the same command goes on from there")
        sys.exit(130)


if __name__ == "__main__":
    main()
