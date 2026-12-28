import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .protocol import write_once
from .research_judge import records
from .research_oracles import CHECKS, PROJECTS, matches, oracle
from .research_report import CRITERIA, LABELS, summary, write_table
from .research_studies import bindings
from .suite import ROOT, digest, load_json


DIRECTORY=ROOT/"results/research-comparison"
STUDIES={"primary":"opencode-research-v1","guided":"opencode-guided-v1"}
NAMES={"primary":"自由安排","guided":"带进度提示"}


def reports():
    return {k:load_json(ROOT/"results"/path/"sessions.json") for k,path in STUDIES.items()}


def audit_receipts(raw,public):
    sessions=set()
    proofs={}
    shapes=[]
    for name,run in raw.items():
        archive={r["receipt"]:r for r in public[name]["rows"]}
        for binding,r,receipt in bindings(run):
            row=archive.pop(receipt)
            if r["session_hash"] in sessions:
                raise ValueError("Repeated OpenCode session between studies")
            sessions.add(r["session_hash"])
            grade=load_json(records(run,binding))
            if grade["receipt"]!=receipt or row["observations"]!=grade["facts"]:
                raise ValueError("Different private and public grades")
            proofs[row["label"]]=receipt
            for i,case in enumerate(grade["hidden"]):
                if case["status"]=="returned" and len(case["got"])!=len(case["expected"]):
                    shapes.append({"label":row["label"],"case":i,"values":case["got"]})
        if archive:
            raise ValueError("Public submission without local evidence")
    return {"distinct_sessions":len(sessions),"receipts":digest(proofs),
            "different_length":sorted(shapes,key=lambda x:(x["label"],x["case"]))}


def has_materials(row):
    # 事后核对可审阅材料是否齐全。此处不判定引文、证明或程序的正确性。
    return (row["paper_saved"] and bool(row["correct"]) and all(row["eligible"][k]
            for k in ("literature","conjecture","challenge","proof")))


def normalized(audit,rows):
    adjusted={}
    for item in audit["different_length"]:
        label=item["label"]
        r=rows[label]
        i=item["case"]
        v=item["values"]
        if (r["project"]!="resistance" or len(v)!=6 or not all(type(x)==int for x in v)
                or min(v[1],v[3])<=0 or r["correct"][i]):
            raise ValueError("Unexpected shape discrepancy")
        test=CHECKS[r["project"]][i]
        proposal=[float(Fraction(v[0],v[1])),float(Fraction(v[2],v[3])),v[4],v[5]]
        findings=adjusted.setdefault(label,r["correct"].copy())
        if findings[i]:
            raise ValueError("Repeated normalized case")
        findings[i]=matches(r["project"],proposal,oracle(r["project"],test))
    return {label:sum(v) for label,v in adjusted.items()}


def compare(data,audit):
    rows={r["label"]:r for study in data.values() for r in study["rows"]}
    if (len(rows)!=56 or len(set(r["receipt"] for r in rows.values()))!=56
            or audit["distinct_sessions"]!=56 or audit["receipts"]!=digest({k:r["receipt"] for k,r in rows.items()})):
        raise ValueError("Different research records")
    initial,followup=[study["configuration"] for study in data.values()]
    for k in ("projects","questions","documents","sources","steps","seconds","max_step_output"):
        if initial["structure"][k]!=followup["structure"][k]:
            raise ValueError(f"Different research setting {k}")
    for k in ("model_id","host","layout","provider_adapter"):
        if initial["agent"][k]!=followup["agent"][k]:
            raise ValueError(f"Different backend {k}")
    if initial["assessment"]!=followup["assessment"] or initial["methods"]!=followup["methods"]:
        raise ValueError("Changed assessments or library")
    adjustments=normalized(audit,rows)
    totals={"projects":len(PROJECTS),"distinct_sessions":len(rows),
            "saved_manuscripts":sum(r["paper_saved"] for r in rows.values()),
            "submitted_programs":sum(bool(r["correct"]) for r in rows.values()),
            "evaluated_inputs":sum(len(r["correct"]) for r in rows.values()),
            "time_limits":sum(r["status"]=="time_limit" for r in rows.values()),
            "recorded_input":sum(r["usage"]["input"] for r in rows.values()),
            "recorded_output":sum(r["usage"]["output"] for r in rows.values()),
            "recorded_steps":sum(r["steps"] for r in rows.values()),
            "submitted_materials":sum(has_materials(r) for r in rows.values()),
            "complete":sum(r["complete"] for r in rows.values()),
            "single_method_counts":dict(Counter(s for r in rows.values() if r["arm"]=="skills" and
                                                len(r["loaded"])==1 for s in r["loaded"])),
            "adjusted_cases":adjustments}
    table=[]
    for name,study in data.items():
        stats=summary(study)
        for arm,item in stats["by_arm"].items():
            sample=[r for r in study["rows"] if r["arm"]==arm]
            accepted=item["totals"]
            label="自选 Skill" if arm=="skills" else LABELS[arm]
            table.append({"设置":NAMES[name],"方法条件":label,"会话数":len(sample),
                "六项通过":accepted["complete"],"论文已保存":accepted["paper_saved"],
                "可审材料齐全":sum(has_materials(r) for r in sample),
                "已有程序":sum(bool(r["correct"]) for r in sample),"程序全部输入通过":accepted["solver"],
                "允许分数六字段后程序全部通过":sum(adjustments.get(r["label"],sum(r["correct"]))==12 for r in sample),
                "平均通过项数":accepted["points"]/len(sample),
                **{label+"通过":accepted[k] for k,label in CRITERIA.items()},
                "超时":item["status"].get("time_limit",0),"模型步骤":item["steps"],
                "输入token记录值":item["usage"]["input"],"输出token记录值":item["usage"]["output"]})
    return totals,table


def verify():
    stats,table=compare(reports(),load_json(DIRECTORY/"audit.json"))
    if stats!=load_json(DIRECTORY/"summary.json"):
        raise ValueError("Cross-study totals changed")
    write_table(DIRECTORY/"overview.zh-CN.csv",table,True)
    print("Cross-study review",stats)
    return stats,table


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("export","verify"))
    parser.add_argument("--primary",type=Path)
    parser.add_argument("--guided",type=Path)
    args=parser.parse_args()
    if args.action=="export":
        if not args.primary or not args.guided:
            parser.error("Supply both original private studies")
        public=reports()
        audit=audit_receipts({"primary":args.primary,"guided":args.guided},public)
        stats,table=compare(public,audit)
        write_once(DIRECTORY/"audit.json",audit)
        write_once(DIRECTORY/"summary.json",stats)
        write_table(DIRECTORY/"overview.zh-CN.csv",table,False)
    verify()
