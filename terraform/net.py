#!/usr/bin/env python3
"""The net of a session in Azure: if the session is lost, at the time that was fixed when it was armed, it destroys Argo
CD, the cluster and the registry, in that order, and then asks Azure whether anything is left (ADR 0021).

    python3 terraform/net.py arm 18:30              # or "2026-12-12 18:30", or +4h; armed again, it moves
    python3 terraform/net.py look                   # when, whether the computer is kept awake, whether it could get in, what it did
    python3 terraform/net.py off                    # all of it away: nothing of it is left on this computer
    python3 terraform/net.py arm +1m --rehearse     # the same, but at its time it only says what it would run, and asks nothing

It runs outside of whatever runs the session: three units of systemd, the program that starts the services of this computer,
those of its user. A timer, which goes off at its time and, after a restart, at the login if its time has passed; the net,
which the timer starts; and a lock that keeps the computer from going to sleep by itself until the net has run. Closing the
lid isn't by itself: on this computer it sleeps all the same.

Argo CD goes first, and for 5 min at most: the cluster takes it with it anyway. Then the cluster and the registry, three
times each if they fail. If Azure doesn't answer, it asks again each minute, for two hours. What it does is written in
~/.local/state/boutique-net/log, without whose the account is. It destroys what the states have, whatever it is: a net that
refused would leave the cluster on. Only the standard library of Python, Terraform and az, signed in.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "azure"))
from public import public  # noqa: E402

# Each one before what it stands on: Argo CD lives in the cluster, and the cluster downloads its images from the registry.
# Never the budget, which is the warning. The CI compares it with ci/terraform.toml, and with what the net does.
ORDER = ("argocd", "cluster", "registry")
# How many times, and for how long each one at most.
TRIES = {"argocd": (1, 300), "cluster": (3, None), "registry": (3, None)}
# What its folder needs to be told, and destroying doesn't use.
VARIABLES = {"argocd": ["-var", "revision=destroyed"]}
NAME = "boutique-net"
BACKEND = ROOT / "terraform/state.tfbackend"        # where the state is, which terraform/bootstrap.sh writes
AZURE = 120         # times that it asks again for Azure, one each minute
# What azure/left.py is told: it asks again for 5 min, since what has just been deleted may take a while to go.
ASK = ["--wait", "300"]
LONGEST = datetime.timedelta(hours=12)      # half a day is the longest session


def home(*parts):
    return pathlib.Path.home().joinpath(*parts)


def units():
    return home(".config/systemd/user")


def state():
    return home(".local/state", NAME)


def run(*command):
    """What a command says, and whether it ended well. One that isn't there has ended badly."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, env=os.environ | {"AZURE_CORE_ONLY_SHOW_ERRORS": "true"})
    except FileNotFoundError:
        return 127, "", f"{command[0]} isn't there"
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def systemctl(*command):
    return run("systemctl", "--user", *command)


# Going off

class Log:
    """What the net does, in its file and as it goes: each line through azure/public.py."""

    def __init__(self):
        state().mkdir(parents=True, exist_ok=True)
        self.file = state() / "log"

    def __call__(self, line):
        line = public(str(line))
        print(line, flush=True)
        with self.file.open("a") as file:
            file.write(line + "\n")


def reason(text):
    text = " ".join(re.sub(r"[│╷╵]", " ", text).split())
    return text[text.find("Error: ") + 7 if "Error: " in text else 0:][:300] or "it doesn't say why"


def reach(log):
    """Whether az can get into Azure, asking again each minute: after a restart the network may come late. With the
    subscription, which Terraform needs."""
    for attempt in range(AZURE):
        code, token, err = run("az", "account", "get-access-token", "--query", "accessToken", "--output", "tsv")
        if not code:
            code, subscription, err = run("az", "account", "show", "--query", "id", "--output", "tsv")
        if not code:
            os.environ["ARM_SUBSCRIPTION_ID"] = subscription
            return True
        if not attempt:
            log(f"-- Azure doesn't let it in: {reason(err)}. It asks again each minute, for {AZURE // 60} hours")
        time.sleep(60)
    return False


def terraform(folder, *command, limit=None):
    """Terraform in a folder of terraform/: its exit code, and the lines that say what it did. At its limit, it is asked to end,
    and waited for a minute: killed, it would leave the state locked."""
    env = os.environ | {"TF_IN_AUTOMATION": "1", "TF_INPUT": "0", "CHECKPOINT_DISABLE": "1"}
    process = subprocess.Popen(["terraform", f"-chdir={ROOT / 'terraform' / folder}", *command], env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out, _ = process.communicate(timeout=limit)
    except KeyboardInterrupt:
        process.send_signal(signal.SIGINT)
        process.communicate()
        raise
    except subprocess.TimeoutExpired:
        process.send_signal(signal.SIGINT)
        try:
            out, _ = process.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            process.kill()
            out, _ = process.communicate()
        return 124, f"it took more than {limit // 60} min, and was cut"
    said = [line for line in out.splitlines() if re.search(r"Destroy complete|Destruction complete|No changes|Error", line)]
    return process.returncode, reason(out) if process.returncode else " ".join(said[-1:]) or "it says nothing"


def destroy(folder, log):
    tries, limit = TRIES[folder]
    for attempt in range(1, tries + 1):
        code, said = terraform(folder, "init", "-input=false", "-no-color", f"-backend-config={BACKEND}")
        if not code:
            code, said = terraform(folder, "destroy", "-auto-approve", "-input=false", "-no-color", "-lock-timeout=10m",
                                   *VARIABLES.get(folder, []), limit=limit)
        log(f"-- {folder}, try {attempt} of {tries}: {'destroyed' if not code else f'it ends with {code}'}: {said}")
        if not code:
            return True
        if attempt < tries:
            time.sleep(60)
    return False


def fire(rehearse=False):
    """What the timer runs. 0 if Azure says that nothing is left; 1 if something is, or nobody knows."""
    log = Log()
    log(f"== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} the net goes off: {', '.join(ORDER)}, and then Azure is asked"
        + (". A rehearsal: it only says what it would run" if rehearse else ""))
    if rehearse:
        for tool in ("terraform", "az"):
            log(f"-- {tool}: {shutil.which(tool) or 'NOT THERE, and at its time nothing could be destroyed'}")
        if not BACKEND.exists():
            log("-- terraform/state.tfbackend isn't there: terraform/bootstrap.sh writes it, before the net is armed for real")
        for folder in ORDER:
            log(f"-- {folder}: it would run terraform init and destroy, {'once' if TRIES[folder][0] == 1 else f'{TRIES[folder][0]} times at most'}"
                + (f", {TRIES[folder][1] // 60} min at most" if TRIES[folder][1] else ""))
        log("-- and then: python3 azure/left.py")
        log(f"== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} the rehearsal has run")
        code = 0
    elif not reach(log):
        log("== NOBODY COULD GET IN, and nothing has been destroyed. From any device, the portal: the cluster boutique, Delete; then the registry")
        code = 1
    else:
        undone = [folder for folder in ORDER if not destroy(folder, log)]
        # Asked whatever Terraform said: «Destroy complete!» speaks of the state, and of nothing else.
        left = subprocess.run([sys.executable, str(ROOT / "azure/left.py"), *ASK], capture_output=True, text=True)
        for line in (left.stdout + left.stderr).splitlines():
            log(f"   {line}")
        code = int(bool(left.returncode or undone))
        log(f"== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} the net has run: "
            + ("Azure says that nothing is left" if not code else f"SOMETHING MAY BE LEFT ({', '.join(undone) or 'see above'}): the portal"))
    # Its work is over: the computer may sleep again, also after a restart.
    systemctl("disable", "--now", f"{NAME}-awake.service")
    return code


# Arming it, looking at it and taking it away

def when(text):
    """The time at which it goes off, from 18:30, 2026-12-12 18:30 or +4h (also m and s)."""
    now = datetime.datetime.now().replace(microsecond=0)
    if match := re.fullmatch(r"\+(\d+)([hms])", text):
        return now + datetime.timedelta(**{dict(h="hours", m="minutes", s="seconds")[match[2]]: int(match[1])})
    for form in ("%H:%M", "%Y-%m-%d %H:%M"):
        try:
            at = datetime.datetime.strptime(text, form)
        except ValueError:
            continue
        return datetime.datetime.combine(now.date(), at.time()) if form == "%H:%M" else at
    raise SystemExit(f"«{text}» isn't a time: 18:30, «2026-12-12 18:30» or +4h")


def write(name, text):
    units().mkdir(parents=True, exist_ok=True)
    (units() / name).write_text(text)


def arm(text, rehearse):
    at, now = when(text), datetime.datetime.now()
    if not now < at <= now + LONGEST:
        raise SystemExit(f"{at:%Y-%m-%d %H:%M}: it has to be in the next {LONGEST.seconds // 3600} hours, and not before now")
    missing = [tool for tool in ("systemctl", "systemd-inhibit", *(() if rehearse else ("terraform", "az"))) if not shutil.which(tool)]
    if not rehearse and not BACKEND.exists():
        missing.append("terraform/state.tfbackend, which terraform/bootstrap.sh writes")
    if missing:
        raise SystemExit(f"Not armed: without {', '.join(missing)} it couldn't do anything")
    write(f"{NAME}.service", f"""[Unit]
Description=The net of a session in Azure: it destroys what the session left on (terraform/net.py)

[Service]
Type=oneshot
Environment="PATH={os.environ['PATH']}"
WorkingDirectory={ROOT}
ExecStart={sys.executable} {ROOT / 'terraform/net.py'} fire{' --rehearse' if rehearse else ''}
TimeoutStartSec=4h
""")
    write(f"{NAME}-awake.service", f"""[Unit]
Description=The net of a session in Azure: the computer doesn't go to sleep by itself until the net has run

[Service]
ExecStart={shutil.which('systemd-inhibit')} --what=sleep:idle --who={NAME} --why="A session in Azure is on, until its net has run" --mode=block {shutil.which('sleep')} infinity

[Install]
WantedBy=default.target
""")
    write(f"{NAME}.timer", f"""[Unit]
Description=The net of a session in Azure, at its time

[Timer]
OnCalendar={at:%Y-%m-%d %H:%M:%S}
Persistent=true
AccuracySec=1s

[Install]
WantedBy=timers.target
""")
    before = json.loads((state() / "armed.json").read_text()) if (state() / "armed.json").exists() else None
    state().mkdir(parents=True, exist_ok=True)
    # A new arming, a new log: what an earlier one wrote would be taken for this one.
    (state() / "log").unlink(missing_ok=True)
    (state() / "armed.json").write_text(json.dumps({"at": at.isoformat(), "rehearse": rehearse}))
    for command in (["daemon-reload"], ["reset-failed", f"{NAME}.service"], ["enable", "--now", f"{NAME}-awake.service"],
                    ["enable", f"{NAME}.timer"], ["restart", f"{NAME}.timer"]):
        code, _, err = systemctl(*command)
        if code and command[0] != "reset-failed":
            raise SystemExit(f"systemctl --user {' '.join(command)}: {err}")
    if before:
        print(f"It was armed for {datetime.datetime.fromisoformat(before['at']):%Y-%m-%d %H:%M}.")
    return look()


def look():
    """What there is of the net: 0 if it is armed, the computer is kept awake and, unless it is a rehearsal, az could get
    in; 1 if not."""
    armed = json.loads((state() / "armed.json").read_text()) if (state() / "armed.json").exists() else None
    if not armed and not (units() / f"{NAME}.timer").exists():
        print("It isn't armed: nothing of it is on this computer.")
        return 1
    at = datetime.datetime.fromisoformat(armed["at"]) if armed else None
    _, timer, _ = systemctl("show", f"{NAME}.timer", "--property", "ActiveState,NextElapseUSecRealtime")
    _, net, _ = systemctl("show", f"{NAME}.service", "--property", "ActiveState,Result")
    timer, net = dict(line.split("=", 1) for line in timer.splitlines()), dict(line.split("=", 1) for line in net.splitlines())
    _, locks, _ = run("systemd-inhibit", "--list", "--no-pager")
    awake = any(line.split()[:1] == [NAME] for line in locks.splitlines())
    log = (state() / "log").read_text().splitlines() if (state() / "log").exists() else []
    went = net.get("ActiveState") == "activating" or any(line.startswith("== ") and " goes off" in line for line in log)
    ended = [line for line in log if line.startswith("== ")][-1:]
    # Before: armed, and keeping the computer awake. After: what it says at its end.
    good = timer.get("ActiveState") == "active" and awake if not went else bool(ended) and re.search(r"nothing is left|rehearsal has run", ended[0])
    if net.get("ActiveState") == "activating":
        print("It is going off now.")
    elif went:
        print("It has gone off.")
    elif at:
        left = max((at - datetime.datetime.now()).total_seconds(), 0)
        print(f"Armed for {at:%Y-%m-%d %H:%M:%S}, in " + (f"{left // 3600:.0f} h {left % 3600 // 60:.0f} min" if left >= 3600 else f"{left // 60:.0f} min {left % 60:.0f} s")
              + (": a rehearsal, which only says what it would run." if armed["rehearse"] else "."))
        if timer.get("ActiveState") != "active":
            print(f"BUT THE TIMER IS {timer.get('ActiveState', 'not there').upper()}: python3 terraform/net.py arm, again.")
    mains = [p for p in pathlib.Path("/sys/class/power_supply").glob("*") if (p / "type").exists() and (p / "type").read_text().strip() == "Mains"]
    plugged = any((p / "online").read_text().strip() == "1" for p in mains) if mains else True
    if not went:
        print(("The computer is kept from going to sleep by itself" if awake else "NOTHING KEEPS THE COMPUTER AWAKE")
              + ("" if plugged else ", and it is on its battery: plug it in") + ". Closing the lid sleeps it all the same.")
    if not went and not (armed or {}).get("rehearse"):
        code, token, err = run("az", "account", "get-access-token", "--query", "accessToken", "--output", "tsv")
        could = not code
        print("Azure: az has a pass, so at its time it could get in." if could else
              f"AZURE: {reason(err).rstrip('.')}. At its time it couldn't destroy anything: az login --use-device-code.")
        good = good and could
    if log:
        print("What it has written:\n" + "\n".join(f"  {line}" for line in log[-12:]))
    return int(not good)


def off(force):
    _, active, _ = systemctl("show", f"{NAME}.service", "--property", "ActiveState", "--value")
    if active == "activating" and not force:
        raise SystemExit("It is going off now, destroying: wait for it to end (python3 terraform/net.py look). With --force, Terraform is cut, "
                         "and may leave the state locked")
    if (state() / "log").exists():
        print("What it had written:\n" + "\n".join(f"  {line}" for line in (state() / "log").read_text().splitlines()[-12:]))
    for unit in (f"{NAME}.timer", f"{NAME}-awake.service", f"{NAME}.service"):
        systemctl("disable", "--now", unit)
    for name in (f"{NAME}.timer", f"{NAME}-awake.service", f"{NAME}.service"):
        (units() / name).unlink(missing_ok=True)
    # Where the timer writes when it last went off: one of before would be taken for this one.
    home(".local/share/systemd/timers", f"stamp-{NAME}.timer").unlink(missing_ok=True)
    shutil.rmtree(state(), ignore_errors=True)
    systemctl("daemon-reload")
    systemctl("reset-failed", f"{NAME}.service", f"{NAME}-awake.service", f"{NAME}.timer")
    _, listed, _ = systemctl("list-units", "--all", "--no-legend", "--plain", f"{NAME}*")
    _, locks, _ = run("systemd-inhibit", "--list", "--no-pager")
    left = [line.split()[0] for line in listed.splitlines() if line.split()] + [NAME for line in locks.splitlines() if line.split()[:1] == [NAME]]
    if left:
        raise SystemExit(f"Something of it is still there: {', '.join(left)}")
    print("Nothing of the net is left on this computer.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["arm", "look", "off", "fire"])
    parser.add_argument("time", nargs="?", help="for arm: 18:30, «2026-12-12 18:30» or +4h")
    parser.add_argument("--rehearse", action="store_true", help="at its time it only says what it would run, and asks nothing")
    parser.add_argument("--force", action="store_true", help="for off, also while it is destroying")
    args = parser.parse_args()
    if (args.command == "arm") != bool(args.time):
        parser.error("arm, and only arm, takes a time")

    def cut(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, cut)      # what systemd sends to stop it: Terraform has to let go of the state
    if args.command == "arm":
        return arm(args.time, args.rehearse)
    if args.command == "fire":
        return fire(args.rehearse)
    return look() if args.command == "look" else off(args.force)


if __name__ == "__main__":
    sys.exit(main())
