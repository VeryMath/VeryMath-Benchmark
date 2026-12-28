import argparse
import csv
from pathlib import Path

from .agent_report import ARMS, summarize
from .agent_programs import summarize as program_summary
from .reference_trial import counts
from .suite import ROOT, load_json


LABELS={"none":"无方法","native":"自主选择","named":"点名使用"}
GROUPS={"evidence":"证据判断","math":"数学","workflow":"工具流程"}


def build(out):
    data=load_json(out/"sessions.json")
    if summarize(data)!=load_json(out/"summary.json"):
        raise ValueError("Unexpected main scores")
    programs=load_json(out/"program-records.json")
    if program_summary(programs)!=load_json(out/"program-summary.json"):
        raise ValueError("Unexpected program results")
    receipts=[r["receipt"] for group in (data,programs) for r in group["rows"]]
    case_scores={(r["skill"],r["arm"]):r["hits"] for r in programs["rows"]}
    reference={}
    reference_plans=[]
    for layout in ("catalog","packages"):
        trace=load_json(out/layout/"reference-records.json")
        if counts(trace)!=load_json(out/layout/"reference-summary.json"):
            raise ValueError("Unexpected reference results")
        if trace["configuration"]["agent"].get("layout","catalog")!=layout:
            raise ValueError("Mismatched reference layout")
        reference_plans.append(trace["configuration"]["plan"])
        for row in trace["rows"]:
            receipts.append(row["receipt"])
            reference[layout,row["skill"]]=row
    if len(receipts)!=503 or len(set(receipts))!=len(receipts):
        raise ValueError("Incomplete study or duplicate receipt across cohorts")
    if reference_plans[0]!=reference_plans[1]:
        raise ValueError("Reference questions or directions differ between layouts")
    with (ROOT/"results/routing/methods.csv").open(encoding="utf-8",newline="") as inp:
        methods=list(csv.DictReader(inp))
    if len(methods)!=52 or {m["skill"] for m in methods}!={r["skill"] for r in data["rows"]}:
        raise ValueError("Missing or duplicate method")
    for method in methods:
        name=method["skill"]
        result={"Skill":name,"名称":method["中文名称"],"类别":GROUPS[method["track"]],"主测试题数":3}
        subset=[r for r in data["rows"] if r["skill"]==name]
        for arm in ARMS:
            result[LABELS[arm]+"通过数"]=sum(r["correct"] for r in subset if r["arm"]==arm)
        for arm in ("native","named"):
            label=LABELS[arm]
            rows=[r for r in subset if r["arm"]==arm]
            result[label+"净增题数"]=result[label+"通过数"]-result["无方法通过数"]
            result[label+"实际加载题数"]=sum(bool(r["loaded"]) for r in rows)
            result[label+"命中目标题数"]=sum(r["intended"] for r in rows)
        for arm in ARMS:
            label=LABELS[arm]
            rows=[r for r in subset if r["arm"]==arm]
            result[label+"使用Python题数"]=sum(r["python_runs"]>0 for r in rows)
            result[label+"输入token"]=sum(r["tokens"]["input"] for r in rows if r["tokens"])
            result[label+"总耗时秒"]=round(sum(r["elapsed"] for r in rows),2)
            result[label+"程序通过输入数_共20组"]=case_scores.get((name,arm),"未纳入")
        for layout,label in (("catalog","分开目录"),("packages","统一目录")):
            row=reference.get((layout,name))
            for column,field in (("调用参考函数","calls"),("含参考调用的步骤正常结束","completed_calls"),
                                 ("已提交程序","submitted")):
                result[label+column]=("是" if row[field] else "否") if row else "未纳入"
            result[label+"程序通过输入数_共20组"]=row["hits"] if row else "未纳入"
        result["入口版本"]=method["version"]
        result["固定来源"]=method["source"]
        yield {k:str(v) for k,v in result.items()}


def check(out,verify):
    table=list(build(out))
    path=out/"overview.zh-CN.csv"
    if not verify:
        with path.open("x",encoding="utf-8-sig",newline="") as dest:
            writer=csv.DictWriter(dest,fieldnames=list(table[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
    with path.open(encoding="utf-8-sig",newline="") as stream:
        if list(csv.DictReader(stream))!=table:
            raise ValueError("The method report no longer matches its public scores")
    print("Verified method scores",len(table))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    check(args.out,args.verify)
