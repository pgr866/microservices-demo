#!/usr/bin/env python3
"""Run every experiment of a plan, one after another, and go on where it was if it is stopped (README.md).

    python3 campaign/campaign.py plan campaign/pilot.toml       # the order and how long it takes; runs nothing
    python3 campaign/campaign.py run campaign/pilot.toml        # all of it, or what is missing
    python3 campaign/campaign.py index campaign/pilot.toml      # a row for each run, and what is missing

For each run it deploys the scenario from scratch (argocd/scenario.py), runs the experiment (k6/run.sh), deletes the
scenario, exports what Prometheus has of it (observability/export.py) and says whether it counts (results.py). One that
doesn't is repeated at once, and never because of its number (ADR 0011).

To run only a part: --session N, --round N, or --run ID (several). Exit code: 0 if every run is there and valid.
"""
import argparse
import contextlib
import datetime
import json
import os
import pathlib
import random
import re
import signal
import subprocess
import sys
import time
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
for folder in ("argocd", "chaos", "campaign"):
    sys.path.insert(0, str(ROOT / folder))
import results  # noqa: E402
import scenario  # noqa: E402
from inject import experiments, get, iso, kubectl, seconds  # noqa: E402

SCENARIOS = {"a0", "a", "b", "c", "d", "c-prime"}
IN_A_ROW = 4            # attempts in a row that fail before giving up: it is the cluster, not the run
DEPLOYS = 3             # times that a scenario is deployed before giving up
LATE = 45               # s until the last readings of a run are in Prometheus (observability/rules.yaml)
OVERHEAD = 75           # s around each run: the scenario up and down, the checks, the export
MARGIN = 600            # s past its length after which a run is stuck
PAUSE = "registry.k8s.io/pause:3.10"


class Stop(Exception):
    """The campaign can't go on, whatever the next run is."""


def say(text):
    print(f"{datetime.datetime.now():%H:%M:%S}  {text}", flush=True)


# The plan and its order

def read_plan(path):
    """The plan of a file, whose name is that of its results."""
    plan = tomllib.loads(pathlib.Path(path).read_text()) | {"name": pathlib.Path(path).stem}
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


def length(plan, cell):
    """How long a run lasts, in seconds."""
    if cell.get("steps"):
        return seconds(plan["load"]["warmup"]) + len(cell["steps"]) * seconds(cell["step"]) + 30
    return seconds(plan["load"]["warmup"]) + seconds(plan["load"]["duration"]) + 30 if roles(cell) else 70


# Before the runs

def commit():
    """The commit of this checkout, which can't have changes on top of it."""
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout.strip()
    if changed := git("status", "--porcelain", "--untracked-files=no"):
        raise Stop(f"this checkout has changes that aren't in any commit, and the runs would measure them: {changed}")
    return git("rev-parse", "HEAD")


def one_commit(out, head):
    """A campaign is measured at one commit, its plan included."""
    if others := {json.loads(f.read_text())["commit"][:8] for f in out.glob("*/attempt.json")} - {head[:8]}:
        raise Stop(f"{out} was measured at {', '.join(sorted(others))}, and this is {head[:8]}: take that folder away, or give the "
                   "plan another name")


def ready():
    """The tools are ready, and no scenario plays production: Argo CD would deploy each new commit of it in the middle of a
    run, and the internet would reach it (ADR 0029)."""
    if problems := scenario.missing_tools():
        raise Stop("the tools aren't ready: " + "; ".join(problems))
    if following := scenario.production():
        raise Stop(f"{following} plays production, and follows git by itself: argocd/scenario.py production none")


def deployed(name):
    """A scenario as Argo CD deploys it."""
    return kubectl("kustomize", str(ROOT / "kustomize/overlays" / name))


def images(plan):
    """Every image that a run needs, on every node that may need it: otherwise it would be downloaded in the middle of a
    run (fault 56). A DaemonSet for each pool mounts each image as a volume: the node downloads it, and nothing of it runs."""
    read = lambda *files: "\n".join((ROOT / f).read_text() for f in files)
    shop = "\n".join(deployed(s) for s in sorted({s for e in plan["experiments"].values() for s in e["scenarios"]}))
    faults = {e["fault"] for e in plan["experiments"].values() if e.get("fault", "").startswith("isolation/")}
    proxy = read("values/istiod-values.yaml")
    pools = {"app": shop + proxy + read(*sorted(faults)), "carga": proxy + read("k6/job.yaml")}
    for pool, text in pools.items():
        wanted = sorted(set(re.findall(r"^\s*(?:- )?image: (\S+)\s*$", text, flags=re.MULTILINE)))
        labels = {"app.kubernetes.io/name": f"images-{pool}"}
        volumes = [{"name": f"image-{i}", "image": {"reference": w}} for i, w in enumerate(wanted)]
        daemon = {"apiVersion": "apps/v1", "kind": "DaemonSet",
                  "metadata": {"name": f"images-{pool}", "namespace": "default", "labels": labels},
                  "spec": {"selector": {"matchLabels": labels}, "template": {"metadata": {"labels": labels}, "spec": {
                      "nodeSelector": {"pool": pool},
                      "tolerations": [{"key": "pool", "operator": "Equal", "value": pool, "effect": "NoSchedule"}],
                      "automountServiceAccountToken": False, "terminationGracePeriodSeconds": 0, "volumes": volumes,
                      "containers": [{"name": "pause", "image": PAUSE,
                                      "volumeMounts": [{"name": v["name"], "mountPath": f"/{v['name']}"} for v in volumes]}]}}}}
        subprocess.run(["kubectl", "apply", "-f", "-"], input=json.dumps(daemon), text=True, capture_output=True, check=True)
    try:
        for pool in pools:
            wait = ["kubectl", "rollout", "status", f"daemonset/images-{pool}", "-n", "default", "--timeout=10m"]
            if subprocess.run(wait, capture_output=True).returncode:
                pods = get("pods", "-n", "default", "-l", f"app.kubernetes.io/name=images-{pool}")["items"]
                why = {c["state"]["waiting"].get("message") for p in pods for c in p["status"].get("containerStatuses", [])
                       if "waiting" in c["state"]}
                raise Stop(f"an image isn't on every node of {pool} after 10 min: {'; '.join(filter(None, why)) or 'no reason given'}")
        say("every image is on every node that needs it")
    finally:
        kubectl("delete", "daemonset", *(f"images-{pool}" for pool in pools), "-n", "default", "--ignore-not-found", check=False)


def clean():
    """Nothing left of a run that was cut: its load would be measured with the next one (fault 53)."""
    kubectl("delete", "jobs", "--all", "-n", "k6", "--timeout=120s")
    for left in experiments():
        kind, name = left.split()
        where, name = name.split("/")
        kubectl("delete", f"{kind}.chaos-mesh.org", name, "-n", where, "--timeout=60s", check=False)
        # Chaos Mesh keeps it until it has undone it in every pod. If it can't, by force: its pods go now, with their scenario.
        kubectl("patch", f"{kind}.chaos-mesh.org", name, "-n", where, "--type", "merge", "-p", '{"metadata":{"finalizers":null}}', check=False)
    # And the staging of the CD, if its job was cut before it took it down.
    for s in sorted(SCENARIOS | {"staging"}):
        if scenario.get("namespace", f"boutique-{s}"):
            scenario.down(f"boutique-{s}")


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
        raise Stop(f"{namespace} is at {revision[:8]}, and this checkout at {head[:8]}: push it, or have Argo CD read this branch "
                   "(argocd/README.md)")


def attempt(out, plan, cell, number, head):
    """One run, with its scenario deployed before and deleted after; its directory."""
    name, namespace = f"{plan['name']}-{cell['id']}-{number}", f"boutique-{cell['scenario']}"
    clean()
    began = time.time()
    deploy(namespace, head)
    where = out / name
    where.mkdir(parents=True)
    # On which node each pod is: what changes most from one deployment to the next.
    nodes = {p["metadata"]["name"]: p["spec"]["nodeName"] for p in get("pods", "-n", namespace)["items"]}
    (where / "attempt.json").write_text(json.dumps({**cell, "run": name, "attempt": number, "commit": head, "deploy": iso(began),
                                                    "nodes": nodes}, indent=1) + "\n")

    load = plan["load"]
    told = {"OUT": out, "RATE": load["rate"], "WITNESS_RATE": load["witness"], "WARMUP": load["warmup"], "DURATION": load["duration"],
            "FAULT": cell.get("fault", ""), "FAULT_AT": load["fault_at"]}
    if cell.get("steps"):
        told |= {"RATES": ",".join(map(str, cell["steps"])), "STEP": cell["step"], "STOP": "false"}
    with (where / "output.txt").open("w") as log:
        child = subprocess.Popen([str(ROOT / "k6/run.sh"), namespace, name, *roles(cell)], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                 env=os.environ | {k: str(v) for k, v in told.items()})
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
    """What Prometheus has of a run that ended."""
    if not (where / "done.json").exists() or (where / "prometheus/manifest.json").exists():
        return
    begin, end = json.loads((where / "attempt.json").read_text()), json.loads((where / "done.json").read_text())
    time.sleep(max(0, scenario.when(end["end"]) + LATE - time.time()))
    for _ in range(3):
        with contextlib.suppress(RuntimeError), prometheus() as url:
            done = subprocess.run([sys.executable, str(ROOT / "observability/export.py"), "--prometheus", url, "--start", begin["deploy"],
                                   "--end", end["end"], "--namespace", f"boutique-{begin['scenario']}", "--out", str(where / "prometheus")],
                                  capture_output=True, text=True)
            if done.returncode == 0:
                return
            say(f"{where.name}: not exported: {done.stderr.strip()[-300:]}")
        time.sleep(20)


def run(args, plan, out):
    todo = [c for c in cells(plan) if args.session in (None, c["session"]) and args.round in (None, c["round"])
            and (not args.run or c["id"] in args.run)]
    if not todo:
        raise Stop("the plan has no such run")
    out.mkdir(parents=True, exist_ok=True)
    head = commit()
    one_commit(out, head)
    ready()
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
    parser.add_argument("--session", type=int, help="run: only this session of the plan")
    parser.add_argument("--round", type=int, help="run: only this round of the plan, with its reference runs")
    parser.add_argument("--run", action="append", metavar="ID", help="run: only this run of the plan; several")
    args = parser.parse_args()
    # A pipeline that is cancelled sends SIGTERM: as Ctrl+C.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        plan = read_plan(args.plan)
        out = ROOT / "results" / plan["name"]
        if args.command == "plan":
            show(plan)
        elif args.command == "run":
            sys.exit(run(args, plan, out))
        else:
            sys.exit(results.print_index(results.write_index(out, plan, cells(plan)), out))
    except (Stop, scenario.Problem, RuntimeError) as problem:
        sys.exit(f"STOPPED: {problem}")
    except KeyboardInterrupt:
        sys.exit("CUT: the same command goes on from there")


if __name__ == "__main__":
    main()
