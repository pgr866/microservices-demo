"""A GitHub, an Azure, a storage and a campaign that aren't there, for campaign/pipeline.py. The first two are those of
fake_infra.py; the campaign is a script of a few lines that does what it is told in a file next to it.
"""
import json
import os
import sys
import urllib.parse
from xml.sax.saxutils import escape

import fake_infra

SHA, OTHER = "c" * 40, "d" * 40
PLAN = """name = "x"
sessions = [3, 2]
seed = "x"
attempts = 3

[load]
rate = 20
witness = 2
warmup = "3m"
duration = "5m"
fault_at = "2m"

[experiments.e2]
scenarios = ["a", "b"]
fault = "chaos/e2-pod-kill.yaml"
"""


class World(fake_infra.World):
    """What there is, besides that of fake_infra.World: whether a commit is in main (compare), the files of each commit and the
    storage (blobs)."""

    def __init__(self, creates, permissions, roles):
        super().__init__(creates, permissions, roles)
        self.env |= {"GITHUB_TOKEN": "x", "CLUSTER": "aks", "PLAN": "campaign/x.toml", "SESSION": "1", "REVISION": "campaign-1",
                     "EXPECTED": SHA, "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
        self.revisions |= {"campaign-1": SHA, "lab": OTHER, SHA: SHA, OTHER: OTHER}
        self.compare = {SHA: "behind", OTHER: "ahead"}
        self.files = {"campaign/x.toml": PLAN, "campaign/lab/x.toml": PLAN}
        self.blobs, self.puts, self.refuses_storage, self.storage, self.written = {}, [], 0, [], []

    def http(self, method, url, headers=None, form=None, context=None):
        at = urllib.parse.urlsplit(url)
        path = at.path.removeprefix("/repos/owner/repository/")
        if at.hostname == "api.github.com" and path.startswith("compare/"):
            base, sha = path.removeprefix("compare/").split("...")
            assert base == "main", base
            return 200, {}, json.dumps({"status": self.compare.get(sha, "diverged")})
        if at.hostname == "api.github.com" and path.startswith("contents/"):
            ref = urllib.parse.parse_qs(at.query)["ref"][0]
            text = self.files.get(path.removeprefix("contents/")) if ref in self.revisions.values() else None
            return (200, {}, text) if text is not None else (404, {}, json.dumps({"message": "Not Found"}))
        return super().http(method, url, headers, form, context)

    def request(self, method, url, headers, data=None):
        """The storage of the state, for campaign/pipeline.py: List Blobs, Get Blob and Put Blob."""
        at = urllib.parse.urlsplit(url)
        assert at.hostname == f"{fake_infra.ACCOUNT}.blob.core.windows.net", at.hostname
        assert headers["Authorization"].startswith("Bearer x.") and headers["x-ms-version"], "the storage is asked without a pass"
        name = urllib.parse.unquote(at.path).removeprefix("/tfstate").removeprefix("/")
        self.storage.append((method, name))
        if self.refuses_storage:
            self.refuses_storage -= 1
            return 403, {"x-ms-error-code": "AuthorizationPermissionMismatch"}, b""
        if method == "GET" and not name:
            prefix = urllib.parse.parse_qs(at.query)["prefix"][0]
            listed = "".join(f"<Blob><Name>{escape(n)}</Name></Blob>" for n in sorted(self.blobs) if n.startswith(prefix))
            return 200, {}, f'<?xml version="1.0"?><EnumerationResults><Blobs>{listed}</Blobs><NextMarker/></EnumerationResults>'.encode()
        if method == "GET":
            return (200, {}, self.blobs[name]) if name in self.blobs else (404, {"x-ms-error-code": "BlobNotFound"}, b"")
        assert method == "PUT" and headers.get("x-ms-blob-type") == "BlockBlob", method
        self.blobs[name], self.puts, self.written = data, self.puts + [name], self.written + [(name, data)]
        return 201, {}, b""


# The campaign that isn't there: run, the next round, as it is told in the file told.json next to it; index, an index.
CAMPAIGN = '''
import json, os, pathlib, signal, sys, time
told = json.loads((pathlib.Path(__file__).parent / "told.json").read_text())
out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))
if sys.argv[1] == "index":
    (out / "index.csv").write_text("position,run,status\\n1,r1-e2-a,valid\\n")
    (out / "measures.csv").write_text("run,measure,value\\nr1-e2-a,served_again_s,3.1\\n")
    print("12 runs in the plan: 12 done, 0 missing. 0 attempts weren't valid, 0 were cut, and 0 directories aren't of the plan.")
    sys.exit(0)
(pathlib.Path(__file__).parent / "env.json").write_text(json.dumps(dict(os.environ)))
if not (out / "campaign.json").exists():
    (out / "campaign.json").write_text('{"plan": "x"}')
(pathlib.Path(__file__).parent / "argv.json").write_text(json.dumps(sys.argv[1:]))
config = pathlib.Path(os.environ["KUBECONFIG"])
assert json.loads(config.read_text())["clusters"][0]["cluster"]["server"].startswith("https://"), "a kubeconfig without its cluster"
assert config.stat().st_mode & 0o077 == 0, "a kubeconfig that others may read"
for name in told.get("write", []):
    (out / name).mkdir(parents=True, exist_ok=True)
    (out / name / "attempt.json").write_text("{}")
    time.sleep(told.get("between", 0))
    (out / name / "done.json").write_text("{}")
for line in told.get("say", []):
    print(line, flush=True)
time.sleep(told.get("sleep", 0))
sys.exit(told.get("code", 0))
'''


def campaign(folder, **told):
    """The campaign that isn't there, in a folder of its own, told what to do; its path."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "campaign.py").write_text(CAMPAIGN)
    (folder / "told.json").write_text(json.dumps(told))
    (folder / "tables.py").write_text("print('the tables')\n")
    return folder / "campaign.py", folder / "tables.py"


if __name__ == "__main__":
    sys.exit("only for ci/checks.py")
