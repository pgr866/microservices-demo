#!/usr/bin/env python3
"""A Terraform that only remembers: enough of it to run terraform/session.py and terraform/net.py without an account.

checks.py puts it first in the PATH, as terraform. It keeps in a file, $FAKE_TERRAFORM, what each folder of terraform/ has
in its state, what its code would create, and everything that it was told; and it refuses what it doesn't know. Its plan is
its JSON, so that what is applied can be told from what was checked. What it proves is what the scripts do with what
Terraform says, and what they ask of it. Not that Terraform would say so.

What who tries it can change, for each folder: "code" (each address that the code creates, with its values), "state",
"changes" (what it would do with something that is there, as {address: actions}), "keeps" (what a destroy would leave),
"fails" (how many times destroy fails before it works) and "stops" (after how many things an apply stops, and why, once).
And "kubeconfig": the name of the cluster that the provider of Helm looks for in $HOME/.kube/config, as that of terraform/argocd
does: without it there, with a token, the folder argocd can't be planned nor applied.
"""
import hashlib
import json
import os
import pathlib
import sys

FILE = pathlib.Path(os.environ["FAKE_TERRAFORM"])
SUBSCRIPTION = "00000000-0000-0000-0000-000000000001"
world = json.loads(FILE.read_text())
words = sys.argv[1:]
if not words or not words[0].startswith("-chdir="):
    sys.exit("the fake terraform is always told its folder first")
folder, command, *options = pathlib.Path(words[0].removeprefix("-chdir=")).name, *words[1:]
world.setdefault("ran", []).append([folder, " ".join([command, *options])])
state = world.setdefault("state", {}).setdefault(folder, [])
code = world.get("code", {}).get(folder, {})
# What it prints, as the real one, with the number of the subscription in it.
said = lambda address: f"/subscriptions/{SUBSCRIPTION}/resourceGroups/boutique-{folder}/providers/{address}"


def plan(destroying):
    changes = {}
    if destroying:
        changes = {a: ["delete"] for a in state if a not in world.get("keeps", {}).get(folder, [])}
    else:
        changes = {a: ["no-op"] if a in state else ["create"] for a in code}
        changes |= {a: ["delete"] for a in state if a not in code}
        changes |= world.get("changes", {}).get(folder, {})
    return {"format_version": "1.2", "resource_changes": [
        {"address": a, "mode": "managed", "change": {"actions": actions, "after": code.get(a) if "create" in actions else None}} for a, actions in changes.items()]
        + [{"address": "data.azurerm_client_config.this", "mode": "data", "change": {"actions": ["read"]}}]}


def out(option):
    return next(o.split("=", 1)[1] for o in options if o.startswith(f"{option}="))


def reach():
    """What the provider of Helm needs to plan and apply in a cluster: the way in, under the name that it looks for."""
    file = pathlib.Path(os.environ.get("HOME", "/nowhere")) / ".kube/config"
    try:
        config = json.loads(file.read_text())
        context = next(c["context"] for c in config["contexts"] if c["name"] == world["kubeconfig"])
        assert next(u["user"] for u in config["users"] if u["name"] == context["user"])["token"]
        assert next(c["cluster"] for c in config["clusters"] if c["name"] == context["cluster"])["certificate-authority-data"]
    except (OSError, ValueError, KeyError, StopIteration, AssertionError):
        sys.exit(f"Error: Kubernetes cluster unreachable: context \"{world['kubeconfig']}\" not found in {file}")


if folder == "argocd" and world.get("kubeconfig") and command in ("plan", "apply"):
    reach()
if command == "init":
    # The storage of the state, in a file (terraform/session.py and net.py) or by its name (azure/infra.py).
    if not any(o.startswith("-backend-config=") and (pathlib.Path(o.split("=", 1)[1]).is_file() or o.startswith("-backend-config=storage_account_name="))
               for o in options):
        sys.exit("Error: Backend initialization required")
elif command == "plan":
    pathlib.Path(out("-out")).write_text(json.dumps(plan("-destroy" in options)))
    world.setdefault("planned", []).append([folder, out("-out"), hashlib.sha256(pathlib.Path(out("-out")).read_bytes()).hexdigest()])
    print(f"Saved the plan to: {out('-out')}")
elif command == "show" and options[0] == "-json":
    print(pathlib.Path(options[1]).read_text())
elif command == "state" and options == ["list"]:
    print("\n".join(state + ["data.azurerm_client_config.this"]))
elif command == "apply":
    if "-auto-approve" in options or not pathlib.Path(options[-1]).is_file():
        sys.exit("Error: the fake terraform applies only a plan from a file")
    file = pathlib.Path(options[-1])
    world.setdefault("applied", []).append([folder, str(file), hashlib.sha256(file.read_bytes()).hexdigest()])
    changes = {r["address"]: r["change"]["actions"] for r in json.loads(file.read_text())["resource_changes"] if r["mode"] == "managed"}
    stops = world.get("stops", {}).pop(folder, None)
    for done, (address, actions) in enumerate(changes.items()):
        if stops and done == stops[0]:
            FILE.write_text(json.dumps(world))
            sys.exit(f"│ Error: {stops[1]} {said(address)}")
        print(f"{address}: Still {'creating' if 'create' in actions else 'destroying'}... [10s elapsed]")
        print(f"{address}: {'Creation' if 'create' in actions else 'Destruction'} complete after 1s [id={said(address)}]")
        state[:] = [a for a in state if not ("delete" in actions and a == address)] + ([address] if "create" in actions else [])
    print(f"Apply complete! Resources: {sum('create' in a for a in changes.values())} added, 0 changed, {sum('delete' in a for a in changes.values())} destroyed.")
elif command == "destroy" and "-auto-approve" in options:
    if world.get("fails", {}).get(folder):
        world["fails"][folder] -= 1
        FILE.write_text(json.dumps(world))
        sys.exit(f"│ Error: deleting {said(folder)}: the operation was refused, try again")
    gone, state[:] = len(state), [a for a in state if a in world.get("keeps", {}).get(folder, [])]
    print(f"Destroy complete! Resources: {gone - len(state)} destroyed.")
else:
    sys.exit(f"the fake terraform doesn't know: {' '.join(words[1:])}")
FILE.write_text(json.dumps(world))
