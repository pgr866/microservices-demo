#!/usr/bin/env python3
"""Write the component of the images of the scenarios: each image of the shop by the digest that the CD of main signed
from a commit, and the images of others by the copy that the CD keeps, with the same digest that ci/mirrors.toml says.
Argo CD adds it to every scenario (argocd/scenarios), so that the four run the same images. Before writing one, its
signature is checked as Kyverno will check it, in B and D: a digest that the CD didn't sign never gets into git.

    python3 ci/component.py 84dacc52916f              # the tag of a run of the CD: the first 12 characters of its commit

It writes kustomize/components/images-ghcr/kustomization.yaml, the same in kind and in AKS (ADR 0027). Exit code: 0 if
every image was there and signed; 1 otherwise, and then it writes nothing. The CD runs it itself after signing, in the pull
request that brings its images to git (ci/propose.py, ADR 0028).
"""
import argparse
import concurrent.futures
import json
import re
import sys

import images as scanner
import publish

ROOT = scanner.ROOT
COMPONENT = ROOT / "kustomize/components/images-ghcr/kustomization.yaml"
# The repository whose CD signs, as Argo CD reads it.
REPOSITORY = re.search(r"repoURL: https://github.com/([\w.-]+/[\w.-]+?)(?:\.git)?$",
                       (ROOT / "argocd/scenarios/templates/scenarios.yaml").read_text(), re.MULTILINE)[1]
SIGNER = f"https://github.com/{REPOSITORY}/.github/workflows/cd.yaml@refs/heads/main"


def digest(image):
    out = scanner.run("docker", "buildx", "imagetools", "inspect", image, "--format", "{{json .Manifest.Digest}}")
    return json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None


def signed(reference):
    """Why the CD of main didn't sign this digest, or None if it did."""
    out = publish.tool("cosign", "verify", "--certificate-identity", SIGNER, "--certificate-oidc-issuer", publish.ISSUER,
                       reference, image=reference)
    return None if out.returncode == 0 else (out.stderr.strip().splitlines() or ["?"])[-1]


REGISTRY = f"ghcr.io/{REPOSITORY.split('/')[0]}/boutique"


def write(tag, registry=REGISTRY, into=COMPONENT):
    """The component, with the images of this tag, each one checked before: what is wrong, a line each, or nothing, once it
    is written."""
    scanner.run("docker", "build", "--quiet", "--target", "cosign", "--tag", "ci-cosign", str(ROOT / "ci"), check=True)
    shop = sorted(p.parent.name for p in ROOT.glob("src/*/Dockerfile"))
    wanted = {f"boutique/{s}": f"{registry}/{s}:{tag}" for s in shop}
    wanted |= {source.split("@")[0].rsplit(":", 1)[0]: f"{registry}/{name}" + "@" + source.split("@")[1]
               for source, name in publish.others().items()}
    found = {name: (image.rsplit(":", 1)[0] if "@" not in image else image.split("@")[0],
                    digest(image) if "@" not in image else image.split("@")[1]) for name, image in wanted.items()}
    wrong = [f"{name}: {wanted[name]} isn't in the registry" for name, (_, d) in found.items() if not d]
    if not wrong:
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            checks = dict(zip(found, pool.map(lambda item: signed(f"{item[0]}@{item[1]}"), found.values())))
        wrong = [f"{name}: {found[name][0]}@{found[name][1]} isn't signed by the CD of main: {why}" for name, why in checks.items() if why]
    if wrong:
        return wrong

    lines = ["# The images of the scenarios, from the registry of GitHub, each one by its digest: those of the shop as the CD of main",
             f"# signed them from the commit {tag}, and those of others by the copy that the CD keeps (ci/mirrors.toml). Argo CD adds it to",
             "# every scenario, in kind and in AKS (argocd/scenarios). Written by ci/component.py, which checks each signature before writing it.",
             "apiVersion: kustomize.config.k8s.io/v1alpha1", "kind: Component", "images:"]
    for name, (where, d) in found.items():
        if name.startswith("boutique/"):
            lines += [f"- name: {name}", f"  newName: {where}", f"  digest: {d}"]
    # The images of others that the base names where they come from (Redis): they keep their tag and their digest, which the
    # base already says, and only their place changes. The others name the copy in their own file.
    untagged = lambda w: w.rsplit(":", 1)[0] if ":" in w.rsplit("/", 1)[-1] else w
    copies = {d: untagged(w) for n, (w, d) in found.items() if not n.startswith("boutique/")}
    base = sorted({i for f in ROOT.glob("kustomize/base/*.yaml")
                   for i in re.findall(r"image:\s*(\S+@sha256:[0-9a-f]{64})", f.read_text()) if not i.startswith("boutique/")})
    lines += [line for i in base for line in (f"- name: {i.split('@')[0].rsplit(':', 1)[0]}", f"  newName: {copies[i.split('@')[1]]}")]
    lines += ["patches:", "# In kind the images built here are loaded into the nodes and never downloaded; these are. redis-cart has none.",
              "- target:", "    kind: Deployment", "    labelSelector: app!=redis-cart", "  patch: |-",
              "    - op: replace", "      path: /spec/template/spec/containers/0/imagePullPolicy", "      value: IfNotPresent"]
    into.parent.mkdir(parents=True, exist_ok=True)
    into.write_text("\n".join(lines) + "\n")
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("tag", help="the tag of a run of the CD: the first 12 characters of the commit that it built")
    parser.add_argument("--registry", default=REGISTRY)
    args = parser.parse_args()
    if wrong := write(args.tag, args.registry):
        print(*wrong, sep="\n", file=sys.stderr)
        sys.exit(1)
    print(f"written: {COMPONENT.relative_to(ROOT)}, each image signed by {SIGNER}")


if __name__ == "__main__":
    main()
