#!/usr/bin/env python3
"""Open, or bring up to date, the pull request that takes to git the images that the CD has just signed: the component of
the images, written by ci/component.py, which checks each signature before writing it, on a branch of its own, cd/images,
from the commit that the CD built. Merging it is the approval to deploy them (ADR 0024 and 0028).

GitHub doesn't run the workflows of a pull request opened with the token of a workflow, so that one workflow can't wake up
another one for ever. It does run one that is asked for by hand: this asks for the CI on the branch, and the check that
main requires shows on its commit.

    python3 ci/propose.py 84dacc52916f        # in the CD, once it has signed: the tag, the first 12 characters of its commit

With GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_SERVER_URL and GITHUB_API_URL, as GitHub Actions gives them; --summary <file> adds
there what it did. It pushes only to cd/images, never to main, which only takes pull requests. Exit code: 0 if the pull request
is there with these images, or if they were already in git; 1 otherwise. Only the standard library of Python, git, and docker
for ci/component.py.
"""
import argparse
import base64
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

import component

ROOT = component.ROOT
BRANCH, BASE, WORKFLOW = "cd/images", "main", "ci.yaml"
# Who the commit is: the job, with the name that GitHub gives to its token.
BOT = {"GIT_AUTHOR_NAME": "github-actions[bot]", "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
BOT |= {"GIT_COMMITTER_NAME": BOT["GIT_AUTHOR_NAME"], "GIT_COMMITTER_EMAIL": BOT["GIT_AUTHOR_EMAIL"]}
# What GitHub says when the repository doesn't let GitHub Actions open pull requests.
SETTING = ("the repository doesn't let GitHub Actions open pull requests: Settings, Actions, General, Workflow permissions, "
           "«Allow GitHub Actions to create and approve pull requests», which only its owner can turn on")


class No(Exception):
    """It couldn't be done: why, and what to do."""


def http(method, url, token, body=None):
    """GitHub, by its API: the status, and what it answered."""
    request = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "boutique-cd", **({"Content-Type": "application/json"} if body is not None else {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            text = answer.read().decode()
            return answer.status, json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        text = error.read().decode()
        try:
            return error.code, json.loads(text)
        except ValueError:
            return error.code, {"message": text[:200]}


def git(tree, *command, env=None):
    done = subprocess.run(["git", "-C", str(tree), *command], capture_output=True, text=True, env=os.environ | (env or {}))
    if done.returncode:
        raise No(f"git {command[0]}: {(done.stderr.strip().splitlines() or ['?'])[-1]}")
    return done.stdout.strip()


def propose(tag, token, repository, api, remote, tree=ROOT, ask=http, run=None):
    """The pull request with the images of this tag: what was done, a line each. tree: the checkout where the component is
    written and committed; remote: where the branch goes."""
    path = component.COMPONENT.relative_to(ROOT)
    if wrong := component.write(tag, into=tree / path):
        raise No("the component isn't written: " + "; ".join(wrong))
    if not git(tree, "status", "--porcelain", "--", str(path)):
        return [f"the component already has the images of {tag}: nothing to propose"]
    title = f"The images that the CD signed from {tag}"
    git(tree, "commit", "--quiet", "--message", title, "--", str(path), env=BOT)
    # The token goes in a header, as actions/checkout does it: not in the address, which git may write down.
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    git(tree, "push", "--force", "--quiet", remote, f"HEAD:refs/heads/{BRANCH}", env={
        "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
        "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}"})
    done = [f"{BRANCH}: the component with the images of {tag}"]

    body = "\n\n".join([
        f"The images that the CD signed from {tag}" + (f", in {run}" if run else "") + ": the ten of the shop by their digest, and the "
        "copies of the images of others, which change only with `ci/mirrors.toml`.",
        "Written by `ci/component.py`, which checked each signature as Kyverno will. **Merging it is the approval to deploy them** "
        "(ADR 0024): Argo CD takes them to each scenario that is deployed from then on, and to the one that plays production. Going "
        "back is reverting it. Its merge doesn't build again: the CD doesn't run for this file.",
        "The CI was asked for by the CD: GitHub doesn't run by itself the workflows of a pull request opened by a workflow (ADR 0028)."])
    owner = repository.split("/")[0]
    status, found = ask("GET", f"{api}/repos/{repository}/pulls?state=open&base={BASE}&head={owner}:{BRANCH}", token)
    if status != 200:
        raise No(f"GitHub doesn't say which pull requests are open: {status} {(found or {}).get('message', '')}")
    if found:
        number = found[0]["number"]
        status, said = ask("PATCH", f"{api}/repos/{repository}/pulls/{number}", token, {"title": title, "body": body})
        if status != 200:
            raise No(f"the pull request #{number} isn't brought up to date: {status} {(said or {}).get('message', '')}")
        done.append(f"the pull request #{number}, brought up to date")
    else:
        status, said = ask("POST", f"{api}/repos/{repository}/pulls", token, {"title": title, "head": BRANCH, "base": BASE, "body": body})
        if status == 403 and "not permitted to create" in (said or {}).get("message", ""):
            raise No(SETTING)
        if status != 201:
            raise No(f"the pull request isn't opened: {status} {(said or {}).get('message', '')}")
        number = said["number"]
        done.append(f"the pull request #{number}, opened")
    status, said = ask("POST", f"{api}/repos/{repository}/actions/workflows/{WORKFLOW}/dispatches", token, {"ref": BRANCH})
    if status != 204:
        raise No(f"the CI isn't asked for on #{number}, and nothing will run it: {status} {(said or {}).get('message', '')}. "
                 f"By hand: gh workflow run {WORKFLOW} --ref {BRANCH}")
    done.append(f"the CI, asked for on {BRANCH}")
    return done


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("tag", help="the tag of the run of the CD: the first 12 characters of the commit that it built")
    parser.add_argument("--summary", type=pathlib.Path, help="a file where what was done is added")
    args = parser.parse_args()
    env = {v: os.environ.get(v, "") for v in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_SERVER_URL", "GITHUB_API_URL", "GITHUB_RUN_ID")}
    if not all(env[v] for v in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_SERVER_URL", "GITHUB_API_URL")):
        parser.error("this runs in GitHub Actions: GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_SERVER_URL and GITHUB_API_URL")
    server, repository = env["GITHUB_SERVER_URL"], env["GITHUB_REPOSITORY"]
    run = f"{server}/{repository}/actions/runs/{env['GITHUB_RUN_ID']}" if env["GITHUB_RUN_ID"] else None
    try:
        done = propose(args.tag, env["GITHUB_TOKEN"], repository, env["GITHUB_API_URL"], f"{server}/{repository}.git", run=run)
    except No as why:
        print(f"::error title=CD: the pull request of the images::{why}")
        sys.exit(1)
    print(*done, sep="\n")
    if args.summary:
        with args.summary.open("a") as file:
            file.write("\n## The pull request of the images\n\n" + "\n".join(f"- {d}" for d in done) + "\n")


if __name__ == "__main__":
    main()
