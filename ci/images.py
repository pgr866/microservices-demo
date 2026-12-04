#!/usr/bin/env python3
"""Look with Trivy for known vulnerabilities and secrets in the ten images, after e2e/run.sh has tried them.

It only informs: a vulnerability is published on any day, without a change here, and whoever opens a pull request
that day has nothing to do with it. The CD will block with the critical ones, because there it is decided whether
an image goes out. What can't happen, not even informing, is that nothing found and nothing looked at are the
same, and Trivy makes it easy: it ends with 0 whatever it finds, and told to fail, with the same 1 as when it
couldn't download its list of vulnerabilities. So it is told to end with 10, and its report has to say that it
read the packages of the system and the libraries of the service.

    BUILD=0 e2e/run.sh; python3 ci/images.py           # from the root of the repo, with the images built

--out <folder> leaves there the table for the summary. Exit code: 1 only if an image isn't the one that was tried.
"""
import argparse
import collections
import concurrent.futures
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
FOUND = 10
# .NET publishes cartservice as one file, with its libraries and .NET itself inside, and Trivy sees none of them
# in the image: it reads the list of what went into the file, which the build leaves in the stage that made it.
LISTS = {"cartservice": "/app/obj/release/*/linux-*/cartservice.deps.json"}


def run(*command, **kwargs):
    return subprocess.run(command, capture_output=True, text=True, cwd=ROOT, **kwargs)


def trivy(*args, volumes=()):
    """The exit code of Trivy, its report and, if there is none, why."""
    mounts = [m for v in ("ci-trivy:/root/.cache", *volumes) for m in ("--volume", v)]
    # With the list that download() left, and nothing kept between images: that is what lets them go at once.
    out = run("docker", "run", "--rm", *mounts, "ci-trivy", *args, "--quiet", "--format", "json", "--list-all-pkgs",
              "--exit-code", str(FOUND), "--skip-db-update", "--skip-check-update", "--cache-backend", "memory")
    try:
        report = json.loads(out.stdout) if out.returncode in (0, FOUND) else None
    except json.JSONDecodeError:
        report = None
    why = (out.stderr.strip().splitlines() or ["no report"])[-1]
    return out.returncode, report, why


def download():
    """The list of vulnerabilities, of today; or why there is none. Never with an older one that was there."""
    run("docker", "build", "--quiet", "--target", "trivy", "--tag", "ci-trivy", "ci", check=True)
    for wait in (5, 20, 0):
        out = run("docker", "run", "--rm", "--volume", "ci-trivy:/root/.cache", "ci-trivy", "image",
                  "--download-db-only", "--quiet", "--db-repository", "localhost:1/trivy-db:2")
        if out.returncode == 0:
            return None
        time.sleep(wait)
    return "the list of vulnerabilities couldn't be downloaded: " + (out.stderr.strip().splitlines() or ["?"])[-1]


def scan(service, image):
    """What Trivy has read of an image and what it has found; and why it isn't enough, if it isn't."""
    code, report, why = trivy("image", "--scanners", "vuln,secret", "--image-config-scanners", "misconfig", image,
                              volumes=["/var/run/docker.sock:/var/run/docker.sock"])
    if report is None:
        return [], f"Trivy ended with {code}: {why}"
    results = report.get("Results") or []
    if service in LISTS:
        folder = ROOT / "e2e/logs/lists" / service
        folder.mkdir(parents=True, exist_ok=True)
        built = run("docker", "build", "--quiet", "--target", "builder", f"src/{service}")
        listed = run("docker", "run", "--rm", "--entrypoint", "sh", built.stdout.strip() or "none", "-c",
                     f"cat {LISTS[service]}")
        (folder / LISTS[service].rpartition("/")[2]).write_text(listed.stdout)
        code, report, why = trivy("fs", "--scanners", "vuln", "/list", volumes=[f"{folder}:/list:ro"])
        if report is None:
            return results, f"its list of libraries: Trivy ended with {code}: {why}"
        results += report.get("Results") or []
    for kind, what in (("os-pkgs", "the packages of its system"), ("lang-pkgs", "its libraries")):
        if not sum(len(r.get("Packages") or []) for r in results if r["Class"] == kind):
            return results, f"Trivy ended with {code}, but it didn't see {what}"
    return results, None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=pathlib.Path, help="a folder for the table of the summary")
    args = parser.parse_args()
    compose = json.loads(run("docker", "compose", "-f", "e2e/compose.yaml", "config", "--format", "json",
                             check=True).stdout)
    images = {name: s["image"] for name, s in sorted(compose["services"].items()) if "build" in s}
    tried = {service: ident for service, _, ident in
             map(str.split, (ROOT / "e2e/logs/images").read_text().splitlines())}
    missing = download()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        scans = list(pool.map(lambda item: ([], missing) if missing else scan(*item), images.items()))
    rows, details, others = [], [], []
    if missing:
        print(f"::warning title=images: not scanned::Nobody has looked at any of the ten: {missing}")
    for (service, image), (results, why) in zip(images.items(), scans):
        ident = run("docker", "image", "inspect", "--format", "{{.Id}}", image).stdout.strip()
        if tried.get(service) != ident:
            others.append(f"{service}: {image} is {ident or 'nowhere'}, and e2e/ tried {tried.get(service)}")
        read = {kind: sum(len(r.get("Packages") or []) for r in results if r["Class"] == kind)
                for kind in ("os-pkgs", "lang-pkgs")}
        found = [v for r in results for v in r.get("Vulnerabilities") or []]
        count = collections.Counter(v["Severity"] for v in found)
        secrets = sum(len(r.get("Secrets") or []) for r in results)
        config = sum(len(r.get("Misconfigurations") or []) for r in results)
        text = ", ".join([f"{count[s]} {s.lower()}" for s in SEVERITIES if count[s]]
                         + [f"{secrets} secrets"] * bool(secrets) + [f"{config} in how it is built"] * bool(config))
        fixed = sum(bool(v.get("FixedVersion")) for v in found)
        if why:
            if not missing:
                print(f"::warning title={service}: not scanned::Nobody has looked at all of this image. {why}")
            state = f"❔ not scanned: {why}" + (f" (so far, {text})" if text else "")
        elif text:
            print(f"::warning title={service}: vulnerabilities::{text}; {fixed} of them have a version that fixes "
                  "them. Which ones: in the summary of the run.")
            state = f"⚠️ {text}"
        else:
            state = "✅ nothing"
        print(f"{service}: {read['os-pkgs']} packages of the system and {read['lang-pkgs']} libraries: {state}")
        rows.append(f"| {service} | {read['os-pkgs']} | {read['lang-pkgs']} | {state.replace('|', '/')} |")
        for v in sorted(found, key=lambda v: SEVERITIES.index(v["Severity"])):
            details.append(f"| {service} | {v['Severity'].lower()} | {v['VulnerabilityID']} | {v['PkgName']} "
                           f"{v['InstalledVersion']} | {v.get('FixedVersion') or 'none yet'} |")
    if args.out:
        table = ["| Image | Packages of the system | Libraries | What Trivy found |", "|---|---|---|---|", *rows]
        if details:
            table += ["", "<details><summary>Each vulnerability</summary>", "",
                      "| Image | Severity | Vulnerability | In | Fixed in |", "|---|---|---|---|---|",
                      *details[:200], "", "</details>"]
        (args.out / "images.md").write_text("\n".join(table) + "\n")
    for other in others:
        print(f"::error title=images::What was tried isn't what was scanned. {other}")
    sys.exit(1 if others else 0)


if __name__ == "__main__":
    main()
