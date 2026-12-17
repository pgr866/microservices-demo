#!/usr/bin/env python3
"""An az and a gh that only remember: enough of both to run terraform/bootstrap.sh and azure/left.py without an account.

checks.py puts it first in the PATH under both names. It keeps what is created in a file, $FAKE_AZURE, and refuses any
command or option that it doesn't know. What it proves is what the scripts do with the answers, and what they ask for.
Not that Azure would answer so: it is written from its documentation, by the same people as the scripts. What a session
would have left behind is in its "left", put there by who tries it: {"type", "name", "resourceGroup"}, and "late" for what
the list of the subscription doesn't have yet. And the passes that it gives, in "without": the services for which the second
factor wasn't asked ("arm", or the address of one), or "all" when nobody has entered.
"""
import base64
import json
import os
import pathlib
import sys
import time

import jmespath

FILE = pathlib.Path(os.environ["FAKE_AZURE"])
NOBODY = "00000000-0000-0000-0000-00000000000"
ACCOUNT = {"id": NOBODY + "1", "tenantId": NOBODY + "2", "name": "Azure for Students"}
ME, GITHUB = NOBODY + "3", {"principalId": NOBODY + "4", "clientId": NOBODY + "5"}
state = json.loads(FILE.read_text()) if FILE.exists() else {
    "services": ["Microsoft.Compute"], "made": [], "groups": [], "accounts": [], "locks": [], "identities": [],
    "credentials": [], "permissions": [], "secrets": {}, "environment": None, "branches": [], "left": []}
before = json.dumps(state)


def parse(words):
    """The command, and its options. A value starts with -- in none of them."""
    command, options = [], {}
    while words and not words[0].startswith("--"):
        command.append(words.pop(0))
    while words:
        name = words.pop(0)
        options[name] = words.pop(0) if words and not words[0].startswith("--") else True
    return " ".join(command), options


def new(kind, what):
    if what in state[kind]:
        sys.exit(f"{kind}: {what} is already there")
    state[kind].append(what)
    state["made"].append(f"{kind}: {what}")


# Who is asked for each kind of thing, without going through the list of the subscription.
KINDS = {"aks list": "Microsoft.ContainerService/managedClusters", "vmss list": "Microsoft.Compute/virtualMachineScaleSets",
         "vm list": "Microsoft.Compute/virtualMachines",
         "network public-ip list": "Microsoft.Network/publicIPAddresses", "network lb list": "Microsoft.Network/loadBalancers",
         "network nat gateway list": "Microsoft.Network/natGateways", "acr list": "Microsoft.ContainerRegistry/registries"}


def az(command, o):
    as_json = o.pop("--output", None) == "json"
    query, answer = o.pop("--query", None), None
    if command == "account show":
        answer = ACCOUNT
    elif command == "account get-access-token":
        service, without = o.pop("--resource", "arm"), state.get("without", [])
        if "all" in without:
            sys.exit("ERROR: Please run 'az login' to setup account.")
        says = {"oid": ME, "amr": ["pwd"] if service in without else ["pwd", "mfa"], "exp": time.time() + 3600}
        answer = {"accessToken": f"x.{base64.urlsafe_b64encode(json.dumps(says).encode()).decode().rstrip('=')}.y"}
    elif command == "ad signed-in-user show":
        answer = {"id": ME}
    elif command == "provider show":
        answer = {"registrationState": "Registered" if o.pop("--namespace") in state["services"] else "NotRegistered"}
    elif command == "provider register":
        o.pop("--wait")
        new("services", o.pop("--namespace"))
    elif command == "group exists":
        answer = o.pop("--name") in state["groups"]
    elif command == "group create":
        o.pop("--location")
        new("groups", o.pop("--name"))
    elif command in ("storage account list", "lock list", "identity list"):
        kind = {"s": "accounts", "l": "locks", "i": "identities"}[command[0]]
        o.pop("--resource-group")
        answer = [{"name": name} for name in state[kind]]
    elif command == "storage account create":
        asked = {k: o.pop(k) for k in ("--allow-blob-public-access", "--allow-shared-key-access")}
        if set(asked.values()) != {"false"}:
            sys.exit(f"the state would be open: {asked}")
        for k in ("--resource-group", "--location", "--sku", "--kind", "--min-tls-version", "--https-only"):
            o.pop(k)
        new("accounts", o.pop("--name"))
    elif command in ("storage account blob-service-properties update", "storage container-rm create"):
        o.clear()       # the same twice leaves the same
    elif command == "lock create":
        o.pop("--resource-group"), o.pop("--lock-type")
        new("locks", o.pop("--name"))
    elif command == "identity create":
        o.pop("--resource-group"), o.pop("--location")
        new("identities", o.pop("--name"))
    elif command == "identity show":
        o.pop("--resource-group"), o.pop("--name")
        answer = GITHUB
    elif command == "identity federated-credential list":
        o.pop("--resource-group"), o.pop("--identity-name")
        answer = [{"name": "github", "subject": s} for s in state["credentials"]]
    elif command == "identity federated-credential create":
        for k in ("--resource-group", "--identity-name", "--name", "--issuer", "--audiences"):
            o.pop(k)
        new("credentials", o.pop("--subject"))
    elif command == "role assignment list":
        o.pop("--fill-principal-name")
        where = {"scope": o.pop("--scope")} if "--scope" in o else {"principalId": o.pop("--assignee-object-id")}
        if "principalId" in where:
            o.pop("--all")
        answer = [p for p in state["permissions"] if where.items() <= p.items()]
    elif command == "role assignment delete":
        gone = {"principalId": o.pop("--assignee"), "scope": o.pop("--scope")}
        state["permissions"] = [p for p in state["permissions"] if not gone.items() <= p.items()]
    elif command == "group delete":
        o.pop("--yes")
        name = o.pop("--name")
        state["groups"] = [g for g in state["groups"] if g != name]
    elif command == "role assignment create":
        o.pop("--condition-version", None)
        who = {ME: "user", GITHUB["principalId"]: "github"}[o["--assignee-object-id"]]
        given = {"who": who, "principalId": o.pop("--assignee-object-id"), "type": o.pop("--assignee-principal-type"),
                 "roleDefinitionName": o.pop("--role"), "scope": o.pop("--scope"), "condition": o.pop("--condition", "")}
        new("permissions", given)
    elif command in ("vm list-usage", "network list-usages"):
        here = [thing["type"] for thing in state["left"] if thing.get("location", "spaincentral") == o["--location"]]
        o.pop("--location")
        answer = [{"name": {"value": "cores", "localizedValue": "Total Regional vCPUs"}, "limit": 6,
                   "currentValue": 2 * here.count(KINDS["vmss list"])}] if command[0] == "v" else [
            {"name": {"value": "PublicIPAddresses", "localizedValue": "Public IP Addresses"}, "limit": 3,
             "currentValue": here.count(KINDS["network public-ip list"])}]
    elif command == "group list":
        answer = [{"name": name} for name in dict.fromkeys([*state["groups"], *(t["resourceGroup"] for t in state["left"])])]
    elif command == "resource list":
        answer = [{"type": kind, "name": name, "resourceGroup": "boutique-state"} for kind, names in (
            ("Microsoft.Storage/storageAccounts", state["accounts"]), ("Microsoft.ManagedIdentity/userAssignedIdentities", state["identities"]))
            for name in names] + [t for t in state["left"] if not t.get("late")]
    elif command == "rest":
        # As the API answers: each thing with its identifier, and not with its group.
        kind = o.pop("--url").split("/providers/")[1].split("?")[0]
        if o.pop("--method") != "get":
            sys.exit("the fake az only reads with az rest")
        answer = {"value": [{"name": t["name"], "id": f"/subscriptions/{ACCOUNT['id']}/resourceGroups/{t['resourceGroup']}/providers/{kind}/{t['name']}"}
                            for t in state["left"] if t["type"] == kind]}
    elif command in KINDS:
        answer = [t for t in state["left"] if t["type"] == KINDS[command]]
    elif command == "vm list-skus":
        o.pop("--location"), o.pop("--resource-type")
        answer = [{"name": "Standard_D2ds_v4", "locationInfo": [{"zones": ["1", "2", "3"]}],
                   "capabilities": [{"name": "vCPUs", "value": "2"}, {"name": "CachedDiskBytes", "value": "53687091200"}]}]
    else:
        sys.exit(f"the fake az doesn't know: {command}")
    if o:
        sys.exit(f"the fake az doesn't know, in {command}: {' '.join(o)}")
    if query:
        answer = jmespath.search(query, answer)
    if as_json:
        return json.dumps(answer)
    # As --output tsv writes it.
    if isinstance(answer, list):
        return "\n".join("\t".join(map(str, row)) for row in answer)
    return "" if answer is None else json.dumps(answer) if isinstance(answer, (bool, dict)) else str(answer)


def gh(words):
    kind, words = words[0], words[1:]
    if kind == "secret":
        _, name, _, _, _, environment = words       # set NAME --repo R --env E
        if not (value := sys.stdin.read()) or value != value.strip():
            sys.exit(f"{name}: empty, or with a line too many")
        state["secrets"][f"{environment}/{name}"] = value
        return ""
    command, o = parse(words)
    method, path = o.pop("--method", "GET"), command
    if path.endswith("/oidc/customization/sub"):
        return "repo:owner@1/repository@2"
    if path.endswith("/deployment-branch-policies"):
        if method == "POST":
            new("branches", o["--field"].removeprefix("name="))
            return ""
        return " ".join(state["branches"])
    if "/environments/" in path:
        state["environment"] = json.load(sys.stdin)
        return ""
    return "1"      # the number of the owner


name, words = pathlib.Path(sys.argv[0]).name, sys.argv[1:]
if name == "gh" and words[:2] == ["api", "--method"]:
    words = ["api", words[3], *words[1:3], *words[4:]]      # the path, before its options
said = az(*parse(words)) if name == "az" else gh(words)
if said:
    print(said)
# Only if it changed: in a pipe, the az that asks and the gh that takes it run at once.
if json.dumps(state) != before:
    FILE.write_text(json.dumps(state))
