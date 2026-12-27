import argparse
from collections import Counter
import csv
from pathlib import Path

from .suite import ROOT, load_json


def overview(root):
    inventory=ROOT / "results/routing/methods.csv"
    with inventory.open(encoding="utf-8",newline="") as stream:
        methods={r["skill"]:r for r in csv.DictReader(stream)}
    primary=load_json(root/"primary.json")["rows"]
    adjusted=load_json(root/"primary-quoted-booleans.json")
    programs=load_json(root/"programs.json")["rows"]
    short=load_json(root/"short.json")["rows"]
    explained=load_json(root/"explanation.json")["rows"]
    changed={row["receipt"] for row in adjusted}
    if set(methods)!={r["skill"] for r in primary} or set(methods)!={r["skill"] for r in short}:
        raise ValueError("Methods are missing")
    for skill, info in sorted(methods.items()):
        plain=Counter()
        adjusted=Counter()
        short_pass=Counter()
        explanation_pass=Counter()
        tool_pass=Counter()
        flags=Counter()
        for item in primary:
            if item["skill"]!=skill:
                continue
            arm=item["arm"]
            plain[arm]+=item["correct"]
            adjusted[arm]+=item["correct"] or item["receipt"] in changed
            flags[arm]+=int(item["finish"]=="length")
        for item in short:
            if item["skill"]==skill:
                short_pass[item["arm"]]+=item["correct"]
        for item in programs:
            if item["skill"]==skill:
                tool_pass[item["arm"]]+=item["correct"]
        for item in explained:
            if item["skill"]==skill:
                explanation_pass[item["arm"]]+=item["correct"]
        row={"Skill":skill,"名称":info["中文名称"],"仓库":info["repository"],
             "类别":{"math":"数学","evidence":"证据","workflow":"流程"}[info["track"]],
             "版本":info["version"],"自动首选命中数_共3题":info["auto52_top1"],
             "无手册_共3题":plain["none"],"指定手册_共3题":plain["target"],
             "净增题数":plain["target"]-plain["none"],"新版自动_共3题":plain["auto52"],
             "旧版自动_共3题":plain["auto45"],"无手册截断数":flags["none"],
             "指定手册截断数":flags["target"],"布尔统一后无手册_共3题":adjusted["none"],
             "布尔统一后指定_共3题":adjusted["target"],
             "布尔统一后净增":adjusted["target"]-adjusted["none"],
             "短答无手册_共1题":short_pass["none"],"短答指定手册_共1题":short_pass["target"],
             "短答新版自动_共1题":short_pass["auto52"],
             "短答省版本说明_共1题":short_pass["without_version_section"],
             "同题需说明无手册_共1题":explanation_pass["none"],
             "同题需说明指定手册_共1题":explanation_pass["target"]}
        for arm,name in (("none","无辅助"),("target","只给手册"),("tool","只给程序"),("bundle","手册和程序")):
            row["程序对照"+name+"_共3题"]=tool_pass[arm] if arm in tool_pass else "未纳入"
        row["固定源码"]=info["source"]
        yield {k:str(v) for k,v in row.items()}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Build and verify the 52-method comparison table")
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--verify",action="store_true")
    args=cli.parse_args()
    records=list(overview(args.out))
    if len(records)!=52:
        raise ValueError("Expected 52 rows")
    path=args.out/"overview.zh-CN.csv"
    if not args.verify:
        with path.open("w",encoding="utf-8-sig",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=list(records[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    with path.open(encoding="utf-8-sig",newline="") as stream:
        if list(csv.DictReader(stream))!=records:
            raise ValueError("Method table disagrees with per-condition scores")
    print(f"Verified {len(records)} methods")
