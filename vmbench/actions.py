from __future__ import annotations

from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory

import networkx as nx

from .sources import git, load_guides
from .suite import ROOT, digest_bytes, load_json


TOOLS = {
    "research-primer": {"bound":"check the specified error and first power up to 10000",
                        "endpoint":"evaluate the power at x=1"},
    "result-comparison":{"full":"integrate all signed segments, compute norms and endpoint bound",
                         "first":"integrate only the first time segment"},
    "example-lab":{"graph":"decode graph6 and count cuts and spanning cycles",
                   "degrees":"decode graph6 and return just the degree sequence"},
    "model-formulation":{"design":"compute rank, identifiable parameters and inverse sensitivity",
                         "trajectory":"derive the symbolic decay trajectory"},
    "statistical-inference":{"higher":"analyze paired data with higher values preferred",
                             "lower":"analyze paired data with lower values preferred"},
    "certified-computation":{"enclose":"make and check a positive square-root enclosure on the requested grid",
                             "square":"compute the input number squared"},
    "research-compendium":{"audit":"audit the supplied inventory and input digests",
                           "replay":"recompute the specified polynomial on the original interval if possible",
                           "compare":"audit the submitted outputs against the manifest if supplied"},
}


@contextmanager
def working_copies(repos):
    guides = load_guides(repos,1)
    staging = ROOT / ".work"
    staging.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=staging) as name:
        root = Path(name)
        packages = {}
        for key in TOOLS:
            guide = guides[key]
            repo = root / guide.repo
            if not repo.exists():
                repo.mkdir()
                git(repo,"init","-q")
                git(repo,"fetch","-q","--no-tags","--depth=1","--no-recurse-submodules",
                    str((repos/guide.repo).resolve()),guide.ref)
                git(repo,"switch","-q","--detach",guide.ref)
                if git(repo,"rev-parse","HEAD").decode().strip()!=guide.ref:
                    raise ValueError("Incorrect program revision")
            entry = repo / guide.path
            if digest_bytes(entry.read_bytes())!=guide.sha256:
                raise ValueError("Incorrect Skill file")
            packages[key] = entry.parent
        yield packages, guides
        for repo in {guides[k].repo for k in packages}:
            git(root/repo,"diff","--quiet","HEAD","--")


def run_tool(key, selection, data, package):
    # 模型只选择预先列出的动作。所有参数和文件路径来自固定的公开输入。
    if selection == "skip":
        return {"status":"skipped"}
    if selection not in TOOLS[key]:
        return {"status":"invalid_selection"}
    def script(filename):
        return runpy.run_path(str(package / "scripts" / filename))
    if key=="research-primer":
        n,a,eps = data
        if selection=="endpoint":
            return {"n":n, "value_at_one":1**n}
        fn = script("powers.py")["powers"]
        try:
            return fn(n,Fraction(a),Fraction(eps))
        except ValueError as exc:
            if str(exc)!="no strict threshold within the 10000-power search budget":
                raise
            return {"status":"search_limit", "message":str(exc)}
    if key=="result-comparison":
        segments = [(Fraction(h), Fraction(v)) for h,v in data]
        return script("endpoints.py")["endpoint_checks"](segments if selection=="full" else segments[:1])
    if key=="example-lab":
        graph = nx.from_graph6_bytes(data.encode("ascii"))
        if selection=="degrees":
            return {"degrees":sorted(k for v,k in graph.degree())}
        return script("graphs.py")["describe"](graph)
    if key=="model-formulation":
        module = script("decay.py")
        if selection=="trajectory":
            return {"trajectory":module["trajectory_check"]()}
        conditions,rates,error=data
        return module["design"](list(map(Fraction,conditions)),rates=list(map(Fraction,rates)),
                                epsilon=Fraction(error))
    if key=="statistical-inference":
        stats=script("paired.py")
        rows=stats["read_pairs"](package / "examples/admm.csv")
        if data=="first-five":
            rows=rows[:5]
        return stats["analyze"](rows, "tuning", selection)
    if key=="certified-computation":
        number, digits = data
        if selection=="square":
            return {"square":number**2}
        cert=script("enclose.py")["enclose"](Fraction(number),digits)
        expected={"coefficients":["1","0",str(-number)],"domain":["0",str(number)],
                  "max_width":str(Fraction(1,10**digits))}
        return script("verify.py")["verify"](expected,cert)
    if key=="research-compendium":
        return packet(package,selection,data)
    raise ValueError("Method has no approved program")


def packet(package, selection, case):
    checker = runpy.run_path(str(package / "scripts/audit.py"))
    example = package / "examples/euler"
    manifest = checker["parse"]((example/"manifest.json").read_bytes())
    with TemporaryDirectory(dir=ROOT / ".work") as name:
        scratch = Path(name)
        for relative in ("LICENSE","manifest.json","replay.py","input.json"):
            if case=="missing" and relative=="input.json":
                continue
            shutil.copyfile(example/relative,scratch/relative)
        record = checker["audit"](manifest,scratch)
        if selection=="audit" or record["status"]=="restricted":
            return record
        compute = runpy.run_path(str(scratch/"replay.py"))["first_composite"]
        inputs=load_json(scratch/"input.json")
        original=compute(inputs)
        if selection=="replay":
            return {"result":original, "audit":checker["audit"](manifest,scratch,original)}
        if case!="shifted":
            return {"status":"no_submission"}
        submitted=compute(dict(inputs,start=1))
        try:
            verdict = checker["audit"](manifest,scratch,submitted)
        except ValueError as exc:
            if not str(exc).startswith("outside tolerance for "):
                raise
            verdict = {"status":"outside_tolerance","message":str(exc)}
        return {"original":original,"submission":submitted,"audit":verdict}
