#!/usr/bin/env python3
"""Ask Azure whether anything of a session is still there. Terraform only speaks of what it remembers.

    python3 azure/left.py                   # at the end of a session

It asks for the groups, for every thing in the subscription, for each kind of thing that is paid for, and for how many CPUs and
addresses Azure counts as used. What has just been deleted may take a while to go: it asks again for up to 5 min (--wait).

Exit code: 0 if nothing is left; 1 if something is; 2 if nobody knows, which isn't a yes. It needs az, signed in.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time

from public import public

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
STATE = "boutique-state"
# The groups that stay; and the one that Azure makes by itself with the first network, which is free.
GROUPS = {STATE, "boutique-cluster"}
AZURES = "NetworkWatcherRG"
# What stays, with the group it is in.
STAYS = {("microsoft.storage/storageaccounts", STATE), ("microsoft.managedidentity/userassignedidentities", STATE),
         ("microsoft.network/networkwatchers", AZURES.lower())}
# The group of the old registry of Azure (ADR 0027).
OLD = "boutique-registry"
# What is paid for: who is asked for it, what it costs, and the folder of Terraform that should have taken it.
PAID = {
    "the cluster": (["aks", "list"], "0.40 € an hour, with its machines", "cluster"),
    "sets of machines": (["vmss", "list"], "0.12 to 0.15 € an hour for each machine", "cluster"),
    "machines": (["vm", "list"], "0.12 to 0.15 € an hour each", "cluster"),
    # az disk list only looks at one group: this asks for all of them.
    "disks": (["rest", "--method", "get", "--url", "/subscriptions/{subscriptionId}/providers/Microsoft.Compute/disks?api-version=2024-03-02"], "some euros a month each, also when nobody uses them", "cluster"),
    "public addresses": (["network", "public-ip", "list"], "0.005 € an hour each", "cluster"),
    "balancers": (["network", "lb", "list"], "0.02 € an hour each", "cluster"),
    "ways out to the internet": (["network", "nat", "gateway", "list"], "0.04 € an hour each", "cluster"),
    # Nothing here makes one any more (ADR 0027).
    "registries": (["acr", "list"], "0.15 € a day", None),
}


class Unknown(Exception):
    """Azure hasn't answered, or it isn't the account that it should be."""


def az(*command):
    done = subprocess.run(["az", *command, "--output", "json"], capture_output=True, text=True,
                          env=os.environ | {"AZURE_CORE_ONLY_SHOW_ERRORS": "true"})
    if done.returncode:
        raise Unknown(f"az {' '.join(command)}: {(done.stderr.strip().splitlines() or ['no reason'])[0]}")
    answer = json.loads(done.stdout or "null")
    return answer["value"] if command[0] == "rest" else answer


def regions():
    return re.findall(r'"(\w+)"', re.search(r"regions\s*=\s*\[(.*?)\]", (ROOT / "terraform/cluster/limits.tf").read_text())[1])


def look():
    """What is left, a line for each thing; and what was looked at."""
    asked = {"groups": ["group", "list"], "resources": ["resource", "list"], **{name: command for name, (command, *_) in PAID.items()}}
    for region in regions():
        asked[f"CPUs in {region}"] = ["vm", "list-usage", "--location", region]
        asked[f"addresses in {region}"] = ["network", "list-usages", "--location", region]
    with concurrent.futures.ThreadPoolExecutor(8) as together:
        found = dict(zip(asked, together.map(lambda command: az(*command), asked.values())))

    kind = lambda r: (r["type"].lower(), r["resourceGroup"].lower())
    there = {kind(r) for r in found["resources"]}
    always = {t for t in STAYS if t[1] == STATE}
    if not always <= there or STATE not in {g["name"] for g in found["groups"]}:
        raise Unknown(f"the state of Terraform and the identity of GitHub aren't in {STATE}: it is another account, or it can't see this one, "
                      "and there being nothing says nothing")

    left = {}
    for group in sorted({g["name"] for g in found["groups"]} - GROUPS - {AZURES}):
        left[f"group {group}"] = (("the one that Azure makes for the machines: it goes with the cluster", "cluster") if group == "boutique-nodes" else
                                  ("the one that the registry of Azure had, which is no more: terraform/bootstrap.sh deletes it", None) if group == OLD else
                                  ("nobody here makes it", "cluster"))
    for r in found["resources"]:
        if kind(r) not in STAYS:
            left[f"{r['type']} {r['name']}, in {r['resourceGroup']}"] = ("in the list of the subscription", "cluster")
    for name, (_, costs, folder) in PAID.items():
        for thing in found[name]:
            left[f"{name}: {thing['name']}, in {thing.get('resourceGroup') or thing['id'].split('/')[4]}"] = (costs, folder)
    for name in (n for n in found if " in " in n and n not in PAID):
        wanted = "cores" if name.startswith("CPUs") else "PublicIPAddresses"
        for usage in found[name]:
            if usage["name"]["value"] == wanted and int(usage["currentValue"]):
                left[f"{usage['currentValue']} {name}, used"] = ("Azure counts them, whoever has them", "cluster")
    return left, f"{len(found['groups'])} groups, {len(found['resources'])} things in them, {len(PAID)} kinds of what is paid for, and the use of " \
                 f"{len(regions())} regions"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--wait", type=int, default=300, help="s that it goes on asking before it says no (300)")
    parser.add_argument("--name", help="of the file of the answers of the session (aks-<date>), where this one goes too if it is there")
    args = parser.parse_args()
    answer, deadline = {}, time.time() + args.wait
    try:
        account = az("account", "show")
        print(f"In the subscription «{account['name']}»:")
        while True:
            left, looked = look()
            if not left or time.time() > deadline:
                break
            print(f"  {len(left)} still there, asking again: {next(iter(left))}", flush=True)
            time.sleep(min(30, max(1, deadline - time.time())))
    except Unknown as why:
        print(f"NOBODY KNOWS: {why}", file=sys.stderr)
        answer, code = {"answer": "not looked at", "said": str(why)}, 2
    else:
        for what, (why, folder) in left.items():
            print(f"STILL THERE: {what} ({why})")
        if left:
            folders = sorted({folder for _, folder in left.values() if folder})
            if folders:
                print("What to do: " + "; ".join(f"terraform -chdir=terraform/{f} destroy" for f in folders) + ". If it says that there is nothing to "
                      "destroy, Terraform doesn't remember it: az resource delete --resource-group <its group> --name <its name> --resource-type <its type>. "
                      "Never the group: the permissions of terraform/bootstrap.sh are in it. Then, ask again.")
            if len(folders) < len({folder for _, folder in left.values()}):
                print("What to do with what nothing here makes any more: the group of the old registry, terraform/bootstrap.sh; anything else, "
                      "by hand, in the portal. Then, ask again.")
        else:
            print(f"Nothing is left. Looked at: {looked}.")
            print("Now, az logout, and tomorrow the cost in the portal, which arrives 8 to 24 hours late.")
        answer, code = {"answer": "no" if left else "yes", "said": "; ".join(left) or looked}, int(bool(left))
    file = HERE / "answers" / f"{args.name or f'aks-{datetime.date.today()}'}.json"
    if file.exists():
        record = json.loads(file.read_text())
        answer["said"] = public(answer["said"])
        record["left"] = {**answer, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        file.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
