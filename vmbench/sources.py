from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory

from .suite import ROOT, digest_bytes, source_lock


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE,
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")).stdout


def fetch_sources(parent: Path):
    parent.mkdir(parents=True, exist_ok=True)
    for name, refs in source_lock()["sources"].items():
        path = parent / name
        if not path.exists():
            path.mkdir()
            git(path, "init", "-q", "--bare")
        if path.is_symlink() or git(path, "rev-parse", "--is-bare-repository").strip() != b"true":
            raise ValueError(f"Use a dedicated empty or bare repository directory for {name}")
        for commit in refs:
            git(path, "fetch", "-q", "--no-tags", "--no-recurse-submodules", "--depth=1",
                f"https://github.com/VeryMath/{name}.git", commit)
            git(path, "update-ref", f"refs/keep/{commit}", commit)
        print(f"Fetched both revisions of {name}", flush=True)


@dataclass(frozen=True)
class Guide:
    repo: str
    ref: str
    path: str
    sha256: str
    version: str | None
    text: str
    catalog: dict

    def reference(self):
        return {k: getattr(self, k) for k in ("repo", "ref", "path", "sha256", "version")}


def load_guides(parent, generation):
    guides = {}
    for repo, refs in source_lock()["sources"].items():
        if repo == "co-mathematician":
            continue
        ref = refs[generation]
        path = parent / repo
        manifest = json.loads(git(path, "show", f"{ref}:scripts/skill-version.json"))
        if manifest["repository"] != "VeryMath/" + repo:
            raise ValueError(f"Incorrect source identity {repo}")
        catalog = {}
        if generation:
            data = json.loads(git(path, "show", f"{ref}:scripts/skill-catalog.json"))
            catalog = {row["id"]:row for row in data["skills"]}
            if data["repo"] != repo or len(catalog) != len(data["skills"]):
                raise ValueError(f"Unexpected catalog in {repo}")
        entries = manifest.get("packages")
        if entries is None:
            entries = {scope:{"id":PurePosixPath(scope).name} for entry, scope in manifest["skills"].items()
                       if scope not in (".", "skills") and entry == scope + "/SKILL.md"}
        if generation and set(catalog) != {item["id"] for item in entries.values()}:
            raise ValueError(f"Manifest and catalog disagree for {repo}")
        for scope, item in entries.items():
            key = item["id"]
            rel = scope + "/SKILL.md"
            if key in guides or manifest["skills"].get(rel) != scope:
                raise ValueError(f"Duplicate or missing entry for {key}")
            raw = git(path, "show", ref + ":" + rel)
            guides[key] = Guide(repo, ref, rel, digest_bytes(raw), item.get("version"),
                                raw.decode("utf-8-sig"), catalog.get(key, {}))
    if len(guides) != (45, 52)[generation]:
        raise ValueError("Wrong public method count")
    return guides


def route(parent: Path, generation: int, guides, queries):
    # 两份检索程序在各自进程中运行，只接收问题和原有的检索资料。
    name = "co-mathematician"
    ref = source_lock()["sources"][name][generation]
    staging = ROOT / ".work"
    staging.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=staging) as temp:
        directory = Path(temp)
        git(directory, "init", "-q")
        git(directory, "fetch", "-q", "--no-tags", "--no-recurse-submodules", "--depth=1",
            str((parent / name).resolve()), ref)
        git(directory, "switch", "-q", "--detach", ref)
        if git(directory, "rev-parse", "HEAD").decode().strip() != ref:
            raise ValueError("Unpinned router")
        data = {"questions":queries,
                "sources":{k:{"text":v.text,"catalog":v.catalog,"path":v.repo+"/"+v.path}
                           for k,v in guides.items()}}
        result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "vmbench" / "router_adapter.py"),
                                 str(directory)], input=json.dumps(data).encode(), capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        ranking = json.loads(result.stdout)
        if set(ranking) != set(queries) or any(
                len(l) > 3 or len(l) != len(set(l)) or set(l)-guides.keys() for l in ranking.values()):
            raise ValueError("Invalid method ranking")
        return ranking
