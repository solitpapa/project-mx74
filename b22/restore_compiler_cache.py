#!/usr/bin/env python3
"""Optional acceleration only. Restore content-checked ccache objects from
a successful, trusted main workflow in this exact repository. No dependency
environment, executable tools, credentials or finished bundles are restored.
On any unexpected state, fall back to a clean compile.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
from urllib.parse import urlencode
import zipfile

MAX_ARCHIVE = 350 * 1024 * 1024
MAX_EXPANDED = 400 * 1024 * 1024
ROOT = Path(os.environ["RUNNER_TEMP"]) / "waves-ccache"

def request(path, output=None):
    cmd = ["curl", "--fail", "--silent", "--show-error", "--location",
           "--connect-timeout", "10", "--max-time", "75",
           "-H", "Authorization: Bearer " + os.environ["GH_TOKEN"],
           "-H", "Accept: application/vnd.github+json",
           "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + path]
    if output:
        subprocess.run(cmd + ["--max-filesize", str(MAX_ARCHIVE), "-o", str(output)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return None
    data = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    return json.loads(data)

def checked_extract(archive, target):
    total = 0
    count = 0
    with zipfile.ZipFile(archive) as z:
        seen = set()
        for item in z.infolist():
            name = PurePosixPath(item.filename)
            if (name.is_absolute() or ".." in name.parts or "\\" in item.filename
                    or len(name.parts) > 5 or item.filename in seen):
                raise ValueError("Unsafe object cache archive")
            seen.add(item.filename)
            mode = (item.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ValueError("Symlink in cache")
            if item.is_dir():
                continue
            # ccache 4 uses hex directory levels and base32hex object names; files are under hexadecimal
            # subdirectories; ignore all configs, logs and other cache metadata.
            if (len(name.parts) != 3 or not all(re.fullmatch(r"[0-9a-f]", x) for x in name.parts[:-1])
                    or not re.fullmatch(r"[0-9a-v]{31}[MR]", name.name)):
                continue
            total += item.file_size
            if total > MAX_EXPANDED:
                raise ValueError("Object cache exceeds allowed size")
            out = target.joinpath(*name.parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, out.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            count += 1
    return count

def main():
    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("Cache restore requires trusted main")
    cache_name = os.environ["CACHE_NAME"]
    if not re.fullmatch(r"waves-trusted-main-ccache-v(?:1|2)-[0-9a-f]{64}-", cache_name):
        raise ValueError("Unexpected cache name")
    repo_id = int(os.environ["GITHUB_REPOSITORY_ID"])
    response = request("/actions/artifacts?" + urlencode({"name":cache_name,"per_page":20}))
    for artifact in response.get("artifacts", []):
        origin = artifact.get("workflow_run") or {}
        if (artifact.get("name") != cache_name or artifact.get("expired")
                or origin.get("head_branch") != "main"
                or origin.get("repository_id") != repo_id
                or origin.get("head_repository_id") != repo_id
                or not 0 < int(artifact.get("size_in_bytes",0)) <= MAX_ARCHIVE):
            continue
        run_id = int(origin["id"])
        run = request(f"/actions/runs/{run_id}")
        if (run.get("conclusion") != "success" or run.get("head_branch") != "main"
                or run.get("head_sha") != origin.get("head_sha")
                or run.get("event") not in ("push","workflow_dispatch")
                or not re.fullmatch(r"\.github/workflows/build-v(?:0211|0212|0213)-b[0-9]+-sonoma\.yml", run.get("path",""))):
            continue
        digest = str(artifact.get("digest") or "").removeprefix("sha256:")
        if cache_name.startswith("waves-trusted-main-ccache-v1-"):
            if (int(artifact["id"]) != 15433872775 or run_id != 46532033126
                    or run.get("head_sha") != "fde16f1829a14d3b96ac9e30ed8502b669499b6b"
                    or digest != "f326a4f043a4ff8f56fa85aefd805294183012c38cff660dda8a0ffe3c51c458"):
                continue
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            continue
        with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as d:
            archive = Path(d)/"cache.zip"
            request(f"/actions/artifacts/{int(artifact['id'])}/zip",archive)
            if archive.stat().st_size > MAX_ARCHIVE:
                raise ValueError("Object archive too large")
            with archive.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest() != digest:
                    raise ValueError("Object archive digest mismatch")
            staging = Path(d)/"objects"
            staging.mkdir()
            n=checked_extract(archive,staging)
            if n:
                ROOT.mkdir(parents=True,exist_ok=True)
                shutil.copytree(staging,ROOT,dirs_exist_ok=True)
                print(f"Restored {n} verified cache entries from successful main run {run_id}")
                return True
    print("No matching trusted compiler cache for this key.")
    return False

if __name__=="__main__":
    try:
        if not main():
            # Only the exact prior successful B21 artifact key; ccache
            # still hashes compiler contents, C sources, flags and headers.
            # Only use if the workflow verified the same compiler toolchain.
            legacy=os.environ.get("VERIFIED_B21_CACHE_NAME","")
            if legacy:
                assert legacy=="waves-trusted-main-ccache-v1-0a302d8575fa69565a2b0918eb8a91aac759a083f44a11db9aa13d1c9f75f047-"
                os.environ["CACHE_NAME"]=legacy
                if not main():
                    print("No compatible trusted B21 objects; cold build.")
            else:
                print("No eligible prior compiler cache; cold build.")
    except Exception as exc:
        # Do not expose tokens or curl headers. Optional acceleration is
        # never a substitute for the complete build and security gates.
        shutil.rmtree(ROOT,ignore_errors=True)
        ROOT.mkdir(parents=True,exist_ok=True)
        print(f"Compiler cache unavailable ({type(exc).__name__}); clean build.")
