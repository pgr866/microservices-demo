#!/usr/bin/env python3
"""Look with Trivy for known vulnerabilities and secrets in the ten images, after e2e/run.sh has tried them.

Here it only informs: a vulnerability is published on any day, without a change here, and whoever opens a pull request
that day has nothing to do with it. The CD blocks with the critical ones (publish.py, which scans with the same
functions, in the registry), because there it is decided whether an image goes out. What can't happen, not even
informing, is that nothing found and nothing looked at are the same, and Trivy makes it easy: it ends with 0 whatever
it finds, and told to fail, with the same 1 as when it couldn't download its list of vulnerabilities. So it is told to
end with 10, and its report has to say that it read the packages of the system and the libraries of the service.

    BUILD=0 e2e/run.sh; python3 ci/images.py           # from the root of the repo, with the images built

--summary <file> adds the table to it. Exit code: 1 only if an image isn't the one that was tried.
"""
import argparse
import collections
import concurrent.futures
import json
import os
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
# Where docker login leaves what gets into a registry, for the tools that run in a container.
DOCKER_CONFIG = pathlib.Path(os.environ.get("DOCKER_CONFIG", pathlib.Path.home() / ".docker"))


def run(*command, **kwargs):
    return subprocess.run(command, capture_output=True, text=True, cwd=ROOT, **kwargs)


def registry_flags(image):
    """A registry of this computer, only to try the CD: by HTTP, and reached from inside a container by the host's network."""
    return ["--network", "host"] if image.startswith("localhost:") else []


def trivy(*args, volumes=(), docker=()):
    """The exit code of Trivy, its report and, if there is none, why."""
    mounts = [m for v in ("ci-trivy:/root/.cache", *volumes) for m in ("--volume", v)]
    # With the list that download() left, and nothing kept between images: that is what lets them go at once.
    out = run("docker", "run", "--rm", *docker, *mounts, "ci-trivy", *args, "--quiet", "--list-all-pkgs",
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
                  "--download-db-only", "--quiet")
        if out.returncode == 0:
            return None
        time.sleep(wait)
    return "the list of vulnerabilities couldn't be downloaded: " + (out.stderr.strip().splitlines() or ["?"])[-1]


def libraries(service):
    """A folder with the list of the libraries that Trivy can't see in the image of a service, if it has one."""
    folder = ROOT / "e2e/logs/lists" / service
    folder.mkdir(parents=True, exist_ok=True)
    built = run("docker", "build", "--quiet", "--target", "builder", f"src/{service}")
    listed = run("docker", "run", "--rm", "--entrypoint", "sh", built.stdout.strip() or "none", "-c",
                 f"cat {LISTS[service]}")
    (folder / LISTS[service].rpartition("/")[2]).write_text(listed.stdout)
    return folder


def reach(image):
    """What Trivy needs to read an image: where from, and with what. From the Docker of this machine, or from its
    registry when the image is there by its digest, with what docker login left."""
    if "@sha256:" not in image:
        return [], {"volumes": ["/var/run/docker.sock:/var/run/docker.sock"]}
    config = (DOCKER_CONFIG / "config.json").exists()
    return ["--image-src", "remote", *["--insecure"] * image.startswith("localhost:")], {
        "volumes": [f"{DOCKER_CONFIG}:/docker:ro"] * config,
        "docker": registry_flags(image) + ["--env", "DOCKER_CONFIG=/docker"] * config}


def scan(service, image, needs=("os-pkgs", "lang-pkgs")):
    """What Trivy has read of an image and what it has found; and why it isn't enough, if it isn't. needs: what it has
    to have read for its «nothing» to count; an image of others may have no library on a list."""
    source, where = reach(image)
    code, report, why = trivy("image", "--scanners", "vuln,secret", "--image-config-scanners", "misconfig", "--format",
                              "json", *source, image, **where)
    if report is None:
        return [], f"Trivy ended with {code}: {why}"
    results = report.get("Results") or []
    if service in LISTS:
        code, report, why = trivy("fs", "--scanners", "vuln", "--format", "json", "/list",
                                  volumes=[f"{libraries(service)}:/list:ro"])
        if report is None:
            return results, f"its list of libraries: Trivy ended with {code}: {why}"
        results += report.get("Results") or []
    for kind, what in (("os-pkgs", "the packages of its system"), ("lang-pkgs", "its libraries")):
        if kind in needs and not sum(len(r.get("Packages") or []) for r in results if r["Class"] == kind):
            return results, f"Trivy ended with {code}, but it didn't see {what}"
    return results, None


def sbom(service, image):
    """The list of what an image carries (CycloneDX), as Trivy read it, with what of cartservice is only on its list."""
    source, where = reach(image)
    code, bom, why = trivy("image", "--scanners", "", "--format", "cyclonedx", *source, image, **where)
    if bom is None:
        raise RuntimeError(f"{image}: Trivy ended with {code}: {why}")
    if service in LISTS:
        code, more, why = trivy("fs", "--scanners", "", "--format", "cyclonedx", "/list",
                                volumes=[f"{libraries(service)}:/list:ro"])
        if more is None:
            raise RuntimeError(f"{image}, its list of libraries: Trivy ended with {code}: {why}")
        refs = {c.get("bom-ref") for c in bom.get("components", [])}
        bom.setdefault("components", []).extend(c for c in more.get("components", []) if c.get("bom-ref") not in refs)
        bom.setdefault("dependencies", []).extend(d for d in more.get("dependencies", []) if d.get("ref") not in refs)
    return bom


def judge(results, why):
    """What was read and found in an image, in words, and whether it may go out: nothing critical, no secret, all read."""
    read = {kind: sum(len(r.get("Packages") or []) for r in results if r["Class"] == kind) for kind in ("os-pkgs", "lang-pkgs")}
    found = [v for r in results for v in r.get("Vulnerabilities") or []]
    count = collections.Counter(v["Severity"] for v in found)
    secrets = sum(len(r.get("Secrets") or []) for r in results)
    config = sum(len(r.get("Misconfigurations") or []) for r in results)
    text = ", ".join([f"{count[s]} {s.lower()}" for s in SEVERITIES if count[s]]
                     + [f"{secrets} secrets"] * bool(secrets) + [f"{config} in how it is built"] * bool(config))
    if why:
        state = f"❔ not scanned: {why}" + (f" (so far, {text})" if text else "")
    else:
        state = f"⚠️ {text}" if text else "✅ nothing"
    # A secret of any severity: in an image that anybody can download, it is already out.
    stops = why or (f"{count['CRITICAL']} critical" if count["CRITICAL"] else "") or (f"{secrets} secrets" if secrets else "")
    return {"read": read, "found": found, "text": text, "state": state, "stops": stops,
            "fixed": sum(bool(v.get("FixedVersion")) for v in found)}


def details(name, found):
    return [f"| {name} | {v['Severity'].lower()} | {v['VulnerabilityID']} | {v['PkgName']} {v['InstalledVersion']} | "
            f"{v.get('FixedVersion') or 'none yet'} |" for v in sorted(found, key=lambda v: SEVERITIES.index(v["Severity"]))]


def table(rows, found):
    lines = ["| Image | Packages of the system | Libraries | What Trivy found |", "|---|---|---|---|", *rows]
    if found:
        lines += ["", "<details><summary>Each vulnerability</summary>", "",
                  "| Image | Severity | Vulnerability | In | Fixed in |", "|---|---|---|---|---|", *found[:200], "", "</details>"]
    return "\n".join(lines) + "\n"


def built():
    """The images that e2e/compose.yaml builds, by service, with the names that IMAGES and TAG give them."""
    compose = json.loads(run("docker", "compose", "-f", "e2e/compose.yaml", "config", "--format", "json", check=True).stdout)
    return {name: s["image"] for name, s in sorted(compose["services"].items()) if "build" in s}


def others(images):
    """Each image that isn't the one that e2e/run.sh tried, in words."""
    tried = {service: ident for service, _, ident in
             map(str.split, (ROOT / "e2e/logs/images").read_text().splitlines())}
    wrong = []
    for service, image in images.items():
        ident = run("docker", "image", "inspect", "--format", "{{.Id}}", image).stdout.strip()
        if tried.get(service) != ident:
            wrong.append(f"{service}: {image} is {ident or 'nowhere'}, and e2e/ tried {tried.get(service)}")
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--summary", type=pathlib.Path, help="a file to add the table to: that of the summary of the run")
    args = parser.parse_args()
    images = built()
    missing = download()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        scans = list(pool.map(lambda item: ([], missing) if missing else scan(*item), images.items()))
    rows, found = [], []
    if missing:
        print(f"::warning title=images: not scanned::Nobody has looked at any of the ten: {missing}")
    for (service, image), (results, why) in zip(images.items(), scans):
        seen = judge(results, why)
        if why and not missing:
            print(f"::warning title={service}: not scanned::Nobody has looked at all of this image. {why}")
        elif seen["text"] and not why:
            print(f"::warning title={service}: vulnerabilities::{seen['text']}; {seen['fixed']} of them have a version that "
                  "fixes them. Which ones: in the summary of the run.")
        print(f"{service}: {seen['read']['os-pkgs']} packages of the system and {seen['read']['lang-pkgs']} libraries: {seen['state']}")
        rows.append(f"| {service} | {seen['read']['os-pkgs']} | {seen['read']['lang-pkgs']} | {seen['state'].replace('|', '/')} |")
        found += details(service, seen["found"])
    if args.summary:
        with args.summary.open("a") as summary:
            summary.write(f"## The images\n\n{table(rows, found)}\n")
    wrong = others(images)
    for other in wrong:
        print(f"::error title=images::What was tried isn't what was scanned. {other}")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
