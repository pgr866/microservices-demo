#!/usr/bin/env python3
"""The steps of a session in Azure that create or destroy, run from this computer: each plan goes to a file outside the
repository, is compared with what was decided, and only that file is applied, which asks nothing (ADR 0021).

    python3 terraform/session.py enter                    # the second factor, in the pass and in one asked for again
    python3 terraform/session.py create registry          # plans, compares with ci/terraform.toml and, if it is the same, applies
    python3 terraform/session.py create cluster           # the same, but it stops at the summary, for the author's yes; then
    python3 terraform/session.py apply cluster            #   the plan that was checked, and no other
    python3 terraform/session.py create argocd -var revision=session/2
    python3 terraform/session.py destroy argocd -var revision=session/2       # compares with the state, and applies
    python3 terraform/session.py clean                    # at the end: whatever plan is left

To create, the plan has to make what ci/terraform.toml lists for its folder, by name, and touch nothing else; what of that
list is already there it leaves as it is, so that a create cut halfway can be repeated. To destroy, it has to delete what
the state has, by name, and the state can't hold anything that the folder doesn't create. Before either, the pass of Azure
and one asked for again have to say that the second factor was used: a policy of the university lets create without it,
and refuses to delete.

What is paid for by the hour, the cluster, waits for the author's yes, given once the summary has been seen. The rest was
authorized before, if its plan is the one that was expected.

A plan has the numbers of the account: it goes to a folder that only the user of this computer can read and that a restart
empties ($XDG_RUNTIME_DIR), with the fingerprint of what was checked, and it is deleted once applied or refused. What
Terraform and Azure say goes through azure/public.py. Exit code: 0 if what was asked is done, or waits for the yes; 1 if
not. Only the standard library of Python, Terraform and az, signed in.
"""
import argparse
import base64
import hashlib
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

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "azure"))
from public import public  # noqa: E402

# Each folder with its state in Azure, with its list in ci/terraform.toml and what its addresses begin with.
FOLDERS = {"budget": ("budget", ""), "registry": ("registry", ""), "cluster": ("cluster", ""), "argocd": ("modules/argocd", "module.argocd.")}
ASKS = {"cluster"}
STORAGE = "https://storage.azure.com/"
PLANS = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()) / "boutique-plans"
BACKEND = ROOT / "terraform/state.tfbackend"        # where the state is, which terraform/bootstrap.sh writes


class No(Exception):
    """It isn't what was decided, or it can't be done: what happens, and what to do."""

    def __init__(self, why, do):
        super().__init__(why)
        self.why, self.do = why, do


def reason(text):
    """Why Terraform or az stopped, in a line, without its frames."""
    text = " ".join(re.sub(r"[│╷╵]", " ", text).split())
    return public(text[text.find("Error: ") + 7 if "Error: " in text else 0:][:400]) or "it doesn't say why"


def az(*command):
    done = subprocess.run(["az", *command], capture_output=True, text=True, env=os.environ | {"AZURE_CORE_ONLY_SHOW_ERRORS": "true"})
    return done.returncode, done.stdout.strip(), done.stderr


def terraform(folder, *command, show=False):
    """Terraform in a folder of terraform/. With show, what it does while it applies, a line at a time, without those that
    only say that it goes on. Cut halfway, it is asked to end, and waited for: killed, it would leave the state locked."""
    env = os.environ | {"TF_IN_AUTOMATION": "1", "TF_INPUT": "0", "CHECKPOINT_DISABLE": "1"}
    # In a group of its own: Ctrl+C would reach it twice, and the second time it doesn't wait.
    process = subprocess.Popen(["terraform", f"-chdir={ROOT / 'terraform' / folder}", *command], env=env, text=True, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT if show else subprocess.PIPE)
    try:
        if not show:
            out, err = process.communicate()
            return process.returncode, out, err
        for line in process.stdout:
            if line.strip() and not re.search(r"Still (creating|destroying|modifying|reading)", line):
                print("  " + public(line.rstrip()), flush=True)
        return process.wait(), "", ""
    except KeyboardInterrupt:
        process.send_signal(signal.SIGINT)
        process.communicate()
        raise


def claims(token):
    """What a pass says of who carries it: its middle part, which anybody can read and nobody can change, since it is signed."""
    middle = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))


def second_factor():
    """The pass of Azure, and another one asked for again, for the storage of the state: what Terraform uses, and what
    destroying will use, an hour later. Both have to say mfa."""
    said = []
    for resource, what in (([], "the pass of Azure"), (["--resource", STORAGE], "a new pass for the state")):
        code, out, err = az("account", "get-access-token", *resource, "--query", "accessToken", "--output", "tsv")
        if code:
            raise No(f"az gives no pass: {reason(err)}", "az login --use-device-code (terraform/README.md, step 1)")
        says = claims(out)
        if "mfa" not in says.get("amr", []):
            raise No(f"{what} says «{' '.join(says.get('amr', [])) or 'nothing'}», without the second factor",
                     "a policy of the university lets create without it, and refuses to delete: az logout, and az login --use-device-code again")
        said.append(f"{what}, mfa, worth {(says['exp'] - time.time()) / 60:.0f} min more")
    return "; ".join(said)


def subscription():
    """The subscription that Terraform works in: the one of az, which isn't written anywhere."""
    if not os.environ.get("ARM_SUBSCRIPTION_ID"):
        code, out, err = az("account", "show", "--query", "id", "--output", "tsv")
        if code:
            raise No(f"az doesn't say which subscription: {reason(err)}", "az login --use-device-code")
        os.environ["ARM_SUBSCRIPTION_ID"] = out


def init(folder):
    if not BACKEND.exists():
        raise No("there is no terraform/state.tfbackend, which says where the state is", "terraform/bootstrap.sh writes it (terraform/README.md, step 2)")
    code, _, err = terraform(folder, "init", "-input=false", "-no-color", "-lockfile=readonly", f"-backend-config={BACKEND}")
    if code:
        raise No(f"Terraform can't begin in terraform/{folder}: {reason(err)}", "if it speaks of a permission, terraform/bootstrap.sh; a new one takes up to 10 min to count")


def managed(addresses):
    """What is created, without what is only read."""
    return {a for a in addresses if not re.search(r"(^|\.)data\.", a)}


def compare(folder, action, changes, state):
    """What is wrong with a plan, a line for each thing; and what it would do, in number and by name."""
    key, prefix = FOLDERS[folder]
    listed = {prefix + a for a in tomllib.loads((ROOT / "ci/terraform.toml").read_text())[key]["creates"]}
    adds = {a for a, actions in changes.items() if "create" in actions}
    deletes = {a for a, actions in changes.items() if "delete" in actions}
    updates = {a for a, actions in changes.items() if actions == ["update"]}
    same = {a for a, actions in changes.items() if actions == ["no-op"]}
    names = lambda which: ", ".join(sorted(which))
    wrong = []
    if strange := state - listed:
        wrong.append(f"the state has {names(strange)}, which terraform/{folder} doesn't create: it isn't the state that was expected")
    if replaced := {a for a in adds & deletes} | updates:
        wrong.append(f"it would change what is there: {names(replaced)}")
    if action == "create":
        if extra := adds - listed:
            wrong.append(f"it would create as well {names(extra)}, which isn't in ci/terraform.toml")
        if missing := listed - adds - same:
            wrong.append(f"it wouldn't create {names(missing)}, which ci/terraform.toml says")
        if gone := deletes - adds:
            wrong.append(f"it would delete {names(gone)}")
        against = f"ci/terraform.toml lists {len(listed)}" + (f", and {len(same)} of them are already there" if same else "")
    else:
        if left := state - deletes:
            wrong.append(f"it would leave {names(left)}, which the state has")
        if extra := deletes - state:
            wrong.append(f"it would delete {names(extra)}, which the state doesn't have")
        if adds:
            wrong.append(f"it would create {names(adds)}")
        against = f"the state has {len(state)}"
    summary = [f"{action} {folder}: {len(adds)} to add, {len(updates)} to change, {len(deletes)} to destroy; {against}"]
    summary += [f"  {'add' if a in adds else 'destroy' if a in deletes else 'change'}  {a}" for a in sorted(adds | deletes | updates)]
    return wrong, summary


def describe(plan):
    """What the cluster would be, for the author's yes: the version, where, and its machines."""
    after = {r["address"]: r["change"].get("after") or {} for r in plan.get("resource_changes", [])}
    cluster, app = after.get("azurerm_kubernetes_cluster.this"), after.get("azurerm_kubernetes_cluster_node_pool.app")
    if not cluster or not app:
        return []
    pools = [cluster["default_node_pool"][0], app]
    zones = sorted({z for p in pools for z in p.get("zones") or []})
    return [f"  Kubernetes {cluster['kubernetes_version']} in {cluster['location']}, zone {' and '.join(zones) or 'any'}: "
            + ", ".join(f"{p['node_count']} × {p['vm_size']} ({p['name']})" for p in pools)]


def fingerprint(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def forget(folder):
    """The plan of a folder, and what was written of it: no plan of before is applied by mistake."""
    for file in PLANS.glob(f"{folder}.*"):
        file.unlink()


def plan(folder, action, variables):
    """Plans a folder into a file outside the repository, says what it would do and, if it is what was decided, keeps it with
    its fingerprint. The number of things that it would change."""
    if PLANS.resolve().is_relative_to(ROOT):
        raise No(f"the plans would be written in the repository ({PLANS}), and they say whose the account is", "XDG_RUNTIME_DIR, outside of it")
    PLANS.mkdir(mode=0o700, parents=True, exist_ok=True)
    PLANS.chmod(0o700)
    forget(folder)
    file = PLANS / f"{folder}.tfplan"
    try:
        code, _, err = terraform(folder, "plan", "-input=false", "-no-color", "-lock-timeout=5m", f"-out={file}",
                                 *(["-destroy"] if action == "destroy" else []), *variables)
        if code:
            raise No(f"there is no plan: {reason(err)}", "if it speaks of a permission or of the lock, terraform/README.md («If something goes wrong»)")
        code, out, err = terraform(folder, "show", "-json", str(file))
        if code:
            raise No(f"Terraform doesn't read its own plan: {reason(err)}", "plan it again")
        shown = json.loads(out)
        code, out, err = terraform(folder, "state", "list")
        if code:
            raise No(f"Terraform doesn't read the state: {reason(err)}", "its permission over the state: terraform/bootstrap.sh")
        changes = {r["address"]: r["change"]["actions"] for r in shown.get("resource_changes", []) if r["mode"] == "managed"}
        wrong, summary = compare(folder, action, changes, managed(out.split()))
        print("\n".join(summary + (describe(shown) if action == "create" else [])))
        if wrong:
            raise No("; ".join(wrong), "nothing has been applied. Look at it before going on: what is decided is in ci/terraform.toml")
    except BaseException:
        forget(folder)
        raise
    (PLANS / f"{folder}.json").write_text(json.dumps({"action": action, "file": file.name, "fingerprint": fingerprint(file)}))
    return sum(actions != ["no-op"] for actions in changes.values())


def apply(folder):
    """The plan of a folder that was checked, if its file is the same one, and no other. It is deleted, whatever happens."""
    record = PLANS / f"{folder}.json"
    if not record.exists():
        raise No(f"there is no checked plan of terraform/{folder}", f"python3 terraform/session.py create {folder}, or destroy {folder}")
    checked = json.loads(record.read_text())
    file = PLANS / checked["file"]
    try:
        if not file.exists() or fingerprint(file) != checked["fingerprint"]:
            raise No("the file of the plan isn't the one that was checked", f"plan it again: python3 terraform/session.py {checked['action']} {folder}")
        code, _, _ = terraform(folder, "apply", "-input=false", "-no-color", "-lock-timeout=10m", str(file), show=True)
    finally:
        forget(folder)
    if code:
        raise No(f"Terraform stopped halfway ({code}): what it made is in the state, and what is on costs",
                 f"repeat it, which goes on from there: python3 terraform/session.py {checked['action']} {folder}")
    print(f"Done, and its plan deleted: {checked['action']} {folder}.")


def step(command, folder=None, variables=()):
    """One step, said in full: 0 if it is done or waits for the yes, 1 if not."""
    try:
        if command == "clean":
            gone = sorted(p.name for p in PLANS.glob("*")) if PLANS.exists() else []
            for name in gone:
                (PLANS / name).unlink()
            print(f"Deleted: {', '.join(gone)}." if gone else "No plan is left.")
            return 0
        if command == "enter":
            print(f"Yes: {second_factor()}.")
            return 0
        if command == "apply":
            apply(folder)
            return 0
        # Before anything is created or deleted: the pass that destroying will use has to be able to.
        print(f"Yes: {second_factor()}.")
        subscription()
        init(folder)
        if not plan(folder, command, list(variables)):
            forget(folder)
            print("Nothing to change: it is as it has to be." if command == "create" else "Nothing to destroy.")
            return 0
        if command == "create" and folder in ASKS:
            print(f"It is what was decided. It waits for the author's yes to this summary; then, python3 terraform/session.py apply {folder}, "
                  "and from that moment it is paid for.")
            return 0
        apply(folder)
        return 0
    except No as no:
        print(f"NO: {no.why}.\nWhat to do: {no.do}.")
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["enter", "create", "apply", "destroy", "clean"])
    parser.add_argument("folder", nargs="?", choices=sorted(FOLDERS))
    # And, after the folder of create or destroy, -var name=value: anything else could plan less than the whole folder.
    args, variables = parser.parse_known_args()
    if (args.command in ("create", "apply", "destroy")) != bool(args.folder):
        parser.error(f"{args.command} {'needs' if args.folder is None else 'takes no'} folder")
    if variables and (args.command not in ("create", "destroy") or len(variables) % 2 or variables[::2] != ["-var"] * (len(variables) // 2)
                      or not all("=" in v for v in variables[1::2])):
        parser.error(f"only -var name=value, after the folder of create or destroy, and not {' '.join(variables)}")

    def cut(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, cut)     # as Ctrl+C: Terraform has to let go of the state
    try:
        return step(args.command, args.folder, variables)
    except KeyboardInterrupt:
        if args.folder:
            forget(args.folder)
        return "Cut halfway. If Terraform was at it, it has let go of the state before ending; the plan is deleted."


if __name__ == "__main__":
    sys.exit(main())
