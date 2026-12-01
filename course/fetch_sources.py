#!/usr/bin/env python3
"""Fetch the third-party open-source courses into course/sources/.

Uses git when available, otherwise downloads a GitHub tarball (e.g. on CI).
Respects SDP_SOURCES: with "open", the CC BY-NC-ND sources are skipped.

Usage:  python course/fetch_sources.py
"""
import io
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
# name: (repo, branch, needs SDP_SOURCES=all)
REPOS = {
    "system-design": ("karanpratapsingh/system-design", "main", True),
    "system-design-101": ("ByteByteGoHq/system-design-101", "main", True),
    "awesome-scalability": ("binhnguyennus/awesome-scalability", "master", False),
}


def fetch_tarball(repo, branch, dest):
    url = "https://codeload.github.com/%s/tar.gz/refs/heads/%s" % (repo, branch)
    req = urllib.request.Request(url, headers={"User-Agent": "course-builder"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    tmp = dest + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        members = [m for m in tar.getmembers()
                   if m.isfile() or m.isdir()]  # skip links
        for m in members:
            if m.name.startswith("/") or ".." in m.name.split("/"):
                sys.exit("unsafe path in archive: " + m.name)
        if hasattr(tarfile, "data_filter"):
            tar.extractall(tmp, members=members, filter="data")
        else:
            tar.extractall(tmp, members=members)
    top = os.path.join(tmp, os.listdir(tmp)[0])
    shutil.rmtree(dest, ignore_errors=True)
    shutil.move(top, dest)
    shutil.rmtree(tmp, ignore_errors=True)


def main(default_mode="all"):
    mode = os.environ.get("SDP_SOURCES") or default_mode
    have_git = shutil.which("git") is not None
    os.makedirs(os.path.join(HERE, "sources"), exist_ok=True)
    for name, (repo, branch, nc) in REPOS.items():
        if nc and mode != "all":
            print("Skipping %s (CC BY-NC-ND; set SDP_SOURCES=all to include)" % name)
            continue
        dest = os.path.join(HERE, "sources", name)
        if have_git and os.path.isdir(os.path.join(dest, ".git")):
            print("Updating", name)
            subprocess.run(["git", "-C", dest, "pull", "--ff-only", "-q"], check=True)
        elif have_git:
            print("Cloning", name)
            shutil.rmtree(dest, ignore_errors=True)
            subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", branch,
                            "https://github.com/%s.git" % repo, dest], check=True)
        else:
            print("Downloading", name)
            fetch_tarball(repo, branch, dest)
    print("Done.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
