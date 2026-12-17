#!/usr/bin/env python3
"""Push to the registry the ten images that e2e/run.sh has just tried, with the four of others that run next to them in
B and D, scan them there, and only if every one passes, sign them and attach the list of what each one carries: the CD
(.github/workflows/cd.yaml).

A signature says: built by the CD of main and tried with the shop, and scanned by Trivy in the registry, by the same
digest that is signed. So nothing is signed until all of them have passed: a critical vulnerability, a secret, or an
image of which Trivy couldn't read the whole, and none is. Kyverno lets into B and D only what has that signature
(kustomize/policies/verify-images.yaml): any other digest, also of the same image, is one that nobody scanned.

The images of others aren't built here: they are copied as they are, with the same digest, from where ci/mirrors.toml
says, and the manifests name the copy: what runs in B and D is only what this registry has and this job has signed.

    export IMAGES=ghcr.io/pgr866/boutique TAG=$(git rev-parse --short=12 HEAD)
    docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
    python3 ci/publish.py                          # in the CD: it signs with the paper of GitHub, in the public log
    python3 ci/publish.py --key /tmp/test.key      # anywhere else: a key of test, and nothing in the public log

--summary <file> adds there the table of what went out. Exit code: 0 if everything was pushed, scanned and signed; 1 if
something stopped it, and then nothing was signed.
"""
import argparse
import concurrent.futures
import json
import os
import pathlib
import sys
import tempfile
import time
import tomllib

import images as scanner

ROOT = scanner.ROOT
IMAGES, TAG = os.environ.get("IMAGES", ""), os.environ.get("TAG", "")
# The images of others that run in the namespaces of B and D, and where each one comes from: the manifests name the copy.
MIRRORS = ROOT / "ci/mirrors.toml"
# Who signs in GitHub Actions: the workflow, at its branch. What Kyverno compares, letter by letter.
SIGNER = os.environ.get("GITHUB_WORKFLOW_REF", "")
ISSUER = "https://token.actions.githubusercontent.com"


def others():
    """Each image of others that runs in B and D, by its digest where it comes from, and its name in our registry with the
    tag that it has there (ci/mirrors.toml)."""
    return {i["from"]: f"{i['name']}:{i['from'].split('@')[0].rsplit(':', 1)[1]}"
            for i in tomllib.loads(MIRRORS.read_text())["image"]}


# A folder of this run, the same inside the containers: the lists to attach, the key of test, and what cosign keeps
# between calls (the keys of Sigstore, which it would download each time).
WORK = pathlib.Path(tempfile.mkdtemp())


def tool(name, *args, image=""):
    """cosign, from ci/Dockerfile, as whoever runs this: with what docker login left, which only they can read,
    and with the paper of GitHub if there is one."""
    paper = [f for v in ("ACTIONS_ID_TOKEN_REQUEST_URL", "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "COSIGN_PASSWORD")
             if v in os.environ for f in ("--env", v)]
    config = scanner.DOCKER_CONFIG
    mounts = ["--volume", f"{config}:/docker:ro", "--env", "DOCKER_CONFIG=/docker"] if (config / "config.json").exists() else []
    return scanner.run("docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", *scanner.registry_flags(image),
                       *mounts, *paper, "--volume", f"{WORK}:{WORK}", "--env", f"HOME={WORK}", f"ci-{name}", *args)


def http(image):
    return ["--allow-http-registry"] if image.startswith("localhost:") else []


def push(images):
    """Each image of the shop, pushed, by its digest. docker remembers which digest each one was given. The registry may refuse
    a push in passing (an «unknown blob», once, on the second day of the CD), so up to three tries, as the copies: what was
    uploaded stays, and nothing is signed until every one is there."""
    pushed = {}
    for service, image in images.items():
        for wait in (10, 30, 0):
            out = scanner.run("docker", "push", "--quiet", image)
            if out.returncode == 0:
                break
            print(f"{service}: the push failed, again in {wait} s: {(out.stderr.strip().splitlines() or ['?'])[-1]}")
            time.sleep(wait)
        else:
            raise SystemExit(f"{service}: it couldn't be pushed: {(out.stderr.strip().splitlines() or ['?'])[-1]}")
        digests = scanner.run("docker", "image", "inspect", image, "--format", "{{json .RepoDigests}}").stdout
        digest = [d for d in json.loads(digests or "[]") if d.startswith(image.rsplit(":", 1)[0] + "@")]
        if len(digest) != 1:
            raise SystemExit(f"{service}: the registry gave it {len(digest)} digests")
        pushed[service] = digest[0]
    return pushed


def copy(mirrors):
    """Each image of others, copied as it is: the same digest, now in our registry. With docker, as docker push: the
    same way in, which is the one that GitHub let create its packages. A package that is born in the middle of a copy
    may refuse the first writes (it happened with Redis, the first time), so up to three tries: what is there stays."""
    copied = {}
    for source, name in mirrors.items():
        target = f"{IMAGES}/{name}"
        for wait in (10, 30, 0):
            out = scanner.run("docker", "buildx", "imagetools", "create", "--tag", target, source)
            if out.returncode == 0:
                break
            print(f"{source}: the copy failed, again in {wait} s: {(out.stderr.strip().splitlines() or ['?'])[-1]}")
            time.sleep(wait)
        else:
            raise SystemExit(f"{source}: it couldn't be copied: {(out.stderr.strip().splitlines() or ['?'])[-1]}")
        digest = scanner.run("docker", "buildx", "imagetools", "inspect", target, "--format", "{{json .Manifest.Digest}}").stdout
        digest = json.loads(digest or '""')
        if digest != source.split("@")[1]:
            raise SystemExit(f"{source}: in our registry it is {digest or 'nothing'}, not the same image")
        copied[name.split(":")[0]] = f"{target.rsplit(':', 1)[0]}@{digest}"
    return copied


def signer(key):
    """With the paper of GitHub, in the public log; or with a key of test, in no log."""
    return ["--key", key, "--tlog-upload=false", "--use-signing-config=false"] if key else []


def sign(references, key):
    """One signature for each digest, all with the same paper."""
    how = signer(key)
    out = tool("cosign", "sign", "--yes", *how, *http(references[0]), *references, image=references[0])
    if out.returncode:
        raise SystemExit(f"cosign couldn't sign: {(out.stderr.strip().splitlines() or ['?'])[-1]}")


def attest(name, reference, bom, key):
    """The list of what an image carries, signed in the same way and attached to its digest."""
    file = WORK / f"{name}.cdx.json"
    file.write_text(json.dumps(bom))
    out = tool("cosign", "attest", "--yes", *signer(key), *http(reference), "--type", "cyclonedx", "--predicate", str(file),
               reference, image=reference)
    if out.returncode:
        raise SystemExit(f"{name}: cosign couldn't attach its list: {(out.stderr.strip().splitlines() or ['?'])[-1]}")


def verify(name, reference, key):
    """What Kyverno will do: the signature of this digest, by whom it has to be. And the list, by the same."""
    who = (["--key", key.removesuffix(".key") + ".pub", "--insecure-ignore-tlog"] if key
           else ["--certificate-identity", f"https://github.com/{SIGNER}", "--certificate-oidc-issuer", ISSUER])
    for what in (["verify"], ["verify-attestation", "--type", "cyclonedx"]):
        out = tool("cosign", *what, *who, *http(reference), reference, image=reference)
        if out.returncode:
            return f"{name}: {what[0]} says no: {(out.stderr.strip().splitlines() or ['?'])[-1]}"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--key", help="a private key of cosign, to try it out of GitHub: nothing goes to the public log")
    parser.add_argument("--summary", type=pathlib.Path, help="a file where the table of what went out is added")
    args = parser.parse_args()
    if not IMAGES or not TAG:
        parser.error("IMAGES and TAG say where they go: the same that built them")
    if args.key:
        # Inside the containers, in the folder of this run: the private one signs and the public one, next to it, checks.
        given = pathlib.Path(args.key)
        for suffix in (".key", ".pub"):
            (WORK / f"cosign{suffix}").write_bytes(given.with_suffix(suffix).read_bytes())
        args.key = str(WORK / "cosign.key")
    elif not SIGNER:
        parser.error("without --key it signs with the paper of GitHub, and there is none: this isn't GitHub Actions")
    scanner.run("docker", "build", "--quiet", "--target", "cosign", "--tag", "ci-cosign", "ci", check=True)

    # What was tried, and only that, goes out.
    built = scanner.built()
    if wrong := scanner.others(built):
        raise SystemExit("What would go out isn't what was tried: " + "; ".join(wrong))
    pushed = push(built)
    mirrors = others()
    copied = copy(mirrors)
    print(f"pushed {len(pushed)} of the shop and copied {len(copied)} of others to {IMAGES}")

    # Scanned in the registry, by the digest that will be signed.
    missing = scanner.download()
    every = {**{s: (r, ("os-pkgs", "lang-pkgs")) for s, r in pushed.items()}, **{n: (r, ("os-pkgs",)) for n, r in copied.items()}}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        scans = dict(zip(every, pool.map(lambda item: ([], missing) if missing else scanner.scan(item[0], item[1][0], item[1][1]),
                                         every.items())))
    rows, found, stopped = [], [], []
    for name, (results, why) in scans.items():
        seen = scanner.judge(results, why)
        print(f"{name}: {seen['read']['os-pkgs']} packages of the system and {seen['read']['lang-pkgs']} libraries: {seen['state']}")
        if seen["stops"]:
            stopped.append(f"{name}: {seen['stops']}")
        rows.append([name, every[name][0], seen])
        found += scanner.details(name, seen["found"])

    signed = []
    if not stopped:
        sign([r for _, r, _ in rows], args.key)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda row: attest(row[0], row[1], scanner.sbom(row[0], row[1]), args.key), rows))
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            signed = [w for w in pool.map(lambda row: verify(row[0], row[1], args.key), rows) if w]
    lines = ["## What went out", "",
             "Nothing is signed if one doesn't pass: a critical vulnerability, a secret, or an image that Trivy couldn't read whole.",
             "", "| Image | By its digest | Packages of the system | Libraries | What Trivy found | Signed, with its list |",
             "|---|---|---|---|---|---|"]
    for name, reference, seen in rows:
        state = "no: something stopped it" if stopped else "❌" if any(w.startswith(f"{name}:") for w in signed) else "✅"
        lines.append(f"| {name} | `{reference}` | {seen['read']['os-pkgs']} | {seen['read']['lang-pkgs']} | "
                     f"{seen['state'].replace('|', '/')} | {state} |")
    if found:
        lines += ["", "<details><summary>Each vulnerability</summary>", "",
                  "| Image | Severity | Vulnerability | In | Fixed in |", "|---|---|---|---|---|", *found[:200], "", "</details>"]
    if args.summary:
        with args.summary.open("a") as file:
            file.write("\n".join(lines) + "\n")
    for why in stopped:
        print(f"::error title=CD: it doesn't go out::{why}. Nothing has been signed.")
    for why in signed:
        print(f"::error title=CD: signature::{why}")
    sys.exit(1 if stopped or signed else 0)


if __name__ == "__main__":
    main()
