#!/usr/bin/env python3
"""Ask Azure whether anything of a session is still there, which is the only question that costs money if it is forgotten.

It asks Azure and not Terraform, nor the cluster, which by then is gone: «Destroy complete!» speaks of what Terraform
remembers having created, and of nothing else. It only reads, and it is free.

    python3 azure/left.py                   # at the end of a session
    python3 azure/left.py --keep registry   # the same, when the images are kept for the next one (0.15 € a day)

Four questions, none of which is enough alone:

- Whether this is the right account. In another one there is nothing either, and everything would look fine: what always
  lives there (terraform/bootstrap.sh) has to be there.
- Which groups and which things there are in the whole subscription, against those that stay for good.
- The same to who has each thing that is paid for: the list of the subscription is a copy, and it may be late.
- How many CPUs and public addresses Azure counts as used in each region. It has nothing to do with the lists.

What has just been deleted may take a while to go: it asks again for up to 5 min (--wait) before it says no.

Exit code: 0 if nothing is left; 1 if something is; 2 if nobody knows, which isn't a yes. Only the standard library of
Python, and az, signed in.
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

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
STATE = "boutique-state"
# The groups that stay, two of them empty; and the one that Azure makes by itself the first time that there is a network, free.
GROUPS = {STATE, "boutique-cluster", "boutique-registry"}
AZURES = "NetworkWatcherRG"
# What stays, with the group it is in. Case isn't always the same in what Azure answers.
STAYS = {("microsoft.storage/storageaccounts", STATE), ("microsoft.managedidentity/userassignedidentities", STATE),
         ("microsoft.network/networkwatchers", AZURES.lower())}
REGISTRY = ("microsoft.containerregistry/registries", "boutique-registry")
# What is paid for, with who is asked for it, what it costs, and who should have taken it.
PAID = {
    "the cluster": (["aks", "list"], "0.40 € an hour, with its machines", "cluster"),
    "sets of machines": (["vmss", "list"], "0.12 to 0.15 € an hour for each machine", "cluster"),
    "machines": (["vm", "list"], "0.12 to 0.15 € an hour each", "cluster"),
    # az disk list only looks at one group, which would have to be known: this is the same question to who it asks.
    "disks": (["rest", "--method", "get", "--url", "/subscriptions/{subscriptionId}/providers/Microsoft.Compute/disks?api-version=2024-03-02"], "some euros a month each, also when nobody uses them", "cluster"),
    "public addresses": (["network", "public-ip", "list"], "0.005 € an hour each", "cluster"),
    "balancers": (["network", "lb", "list"], "0.02 € an hour each", "cluster"),
    "ways out to the internet": (["network", "nat", "gateway", "list"], "0.04 € an hour each", "cluster"),
    "registries": (["acr", "list"], "0.15 € a day", "registry"),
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


def look(keep):
    """What is left, a line for each thing; and what was looked at."""
    asked = {"groups": ["group", "list"], "resources": ["resource", "list"], **{name: command for name, (command, *_) in PAID.items()}}
    for region in regions():
        asked[f"CPUs in {region}"] = ["vm", "list-usage", "--location", region]
        asked[f"addresses in {region}"] = ["network", "list-usages", "--location", region]
    # Each az takes a second or two to start.
    with concurrent.futures.ThreadPoolExecutor(8) as together:
        found = dict(zip(asked, together.map(lambda command: az(*command), asked.values())))

    kind = lambda r: (r["type"].lower(), r["resourceGroup"].lower())
    stays = STAYS | ({REGISTRY} if keep else set())
    there = {kind(r) for r in found["resources"]}
    always = {t for t in STAYS if t[1] == STATE}
    if not always <= there or STATE not in {g["name"] for g in found["groups"]}:
        raise Unknown(f"the state of Terraform and the identity of GitHub aren't in {STATE}: it is another account, or it can't see this one, "
                      "and there being nothing says nothing")

    left = {}
    for group in sorted({g["name"] for g in found["groups"]} - GROUPS - {AZURES}):
        left[f"group {group}"] = ("the one that Azure makes for the machines: it goes with the cluster" if group == "boutique-nodes" else
                                  "nobody here makes it", "cluster")
    for r in found["resources"]:
        if kind(r) not in stays:
            left[f"{r['type']} {r['name']}, in {r['resourceGroup']}"] = ("in the list of the subscription", "registry" if kind(r) == REGISTRY else "cluster")
    for name, (_, costs, folder) in PAID.items():
        for thing in found[name]:
            if not (keep and folder == "registry"):
                left[f"{name}: {thing['name']}, in {thing.get('resourceGroup') or thing['id'].split('/')[4]}"] = (costs, folder)
    for name in (n for n in found if " in " in n and n not in PAID):
        wanted = "cores" if name.startswith("CPUs") else "PublicIPAddresses"
        for usage in found[name]:
            if usage["name"]["value"] == wanted and int(usage["currentValue"]):
                left[f"{usage['currentValue']} {name}, used"] = ("Azure counts them, whoever has them", "cluster")
    if keep and len(found["registries"]) != 1:
        left[f"{len(found['registries'])} registries, and one was to be kept"] = ("the images of the next session were in it", None)
    return left, f"{len(found['groups'])} groups, {len(found['resources'])} things in them, {len(PAID)} kinds of what is paid for, and the use of " \
                 f"{len(regions())} regions"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--keep", choices=["registry"], help="what stays on purpose")
    parser.add_argument("--wait", type=int, default=300, help="s that it goes on asking before it says no (300)")
    parser.add_argument("--name", help="of the file of the answers of the session (aks-<date>), where this one goes too if it is there")
    args = parser.parse_args()
    answer, deadline = {}, time.time() + args.wait
    try:
        account = az("account", "show")
        print(f"In the subscription «{account['name']}»:")
        while True:
            left, looked = look(args.keep)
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
                print("What to do: nothing costs, and nothing is lost but time: step 3 again, before the next session (terraform/README.md).")
        else:
            print(f"Nothing is left. Looked at: {looked}." + (" The registry stays, at 0.15 € a day." if args.keep else ""))
            print("Now, az logout, and tomorrow the cost in the portal, which arrives 8 to 24 hours late.")
        answer, code = {"answer": "no" if left else "yes", "said": "; ".join(left) or looked}, int(bool(left))
    file = HERE / "answers" / f"{args.name or f'aks-{datetime.date.today()}'}.json"
    if file.exists():
        record = json.loads(file.read_text())
        # As check.py writes it: nothing that says whose account it is. The name of the registry says it, to who knows how it is made.
        answer["said"] = re.sub(r"\bboutique(state)?[0-9a-f]{8}\b", "<name>", answer["said"])
        record["left"] = {**answer, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        file.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
