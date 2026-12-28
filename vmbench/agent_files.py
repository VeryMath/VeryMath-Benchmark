from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
import tarfile

import frontmatter

from .sources import git, load_guides
from .suite import digest_bytes, read_suite, source_lock


@dataclass
class Library:
    native: Path
    packages: Path
    registry: dict


def build_library(repos, folder):
    guides=load_guides(repos,1)
    if {t.skill for t in read_suite().values()}!=guides.keys():
        raise ValueError("Wrong public method coverage")
    packages=folder/"packages"
    catalog=folder/"catalog"
    catalog.mkdir(parents=True,exist_ok=True)
    for repo,refs in source_lock()["sources"].items():
        if repo=="co-mathematician":
            continue
        selected={g.path for g in guides.values() if g.repo==repo}
        shell=packages/repo
        if not shell.exists():
            shell.mkdir(parents=True)
            git(shell,"init","--template=","-q")
            git(shell,"fetch","-q","--no-recurse-submodules","--no-tags","--depth=1",
                str((repos/repo).resolve()),refs[1])
            git(shell,"switch","-q","--detach",refs[1])
        if (git(shell,"rev-parse","HEAD").decode().strip()!=refs[1]
                or git(shell,"status","--porcelain","--untracked-files=all")
                or git(shell,"ls-files","--others","--ignored","--exclude-standard")):
            raise ValueError("Expected a clean pinned Skill checkout")
        # 扁平登记入口，防止子模块被重复发现。读取参考材料时保留原包目录。
        pack=git(shell,"archive","--format=tar",refs[1],"--",*sorted(selected))
        with tarfile.open(fileobj=io.BytesIO(pack),mode="r:") as archive:
            for item in archive:
                if item.name not in selected or not item.isfile():
                    continue
                package=Path(item.name).parent.name
                target=catalog/package
                target.mkdir(exist_ok=True)
                entry=target/"SKILL.md"
                if not entry.exists():
                    item.name="SKILL.md"
                    archive.extract(item,path=target,filter="data")
    if len(list(catalog.rglob("SKILL.md")))!=len(guides):
        raise ValueError("OpenCode catalog size mismatch")
    for key,guide in guides.items():
        path=catalog/key/"SKILL.md"
        if (path.is_symlink() or digest_bytes(path.read_bytes())!=guide.sha256
                or frontmatter.load(path)["name"]!=key):
            raise ValueError(f"Unexpected native Skill entry: {key}")
    return Library(catalog,packages,{name:g.reference() for name,g in sorted(guides.items())})
