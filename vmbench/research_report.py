import argparse
from collections import Counter
from copy import deepcopy
import csv
import io
from itertools import product
import math
from pathlib import Path
import random
from statistics import median

import numpy as np

from .protocol import write_once
from .research_judge import KEYS, RUBRIC, artifacts, records
from .research_oracles import CHECKS, PROJECTS
from .research_review import prepare_ids, saved_text
from .research_runtime import ARMS
from .research_studies import MAX_STUDY, SEQUENCE, bindings, label_prefix, registered, verify_steps
from .suite import ROOT, digest, load_json


LABELS={"control":"无 Skill","skills":"使用 Skill","sequence":"指定六项"}
CRITERIA=dict(zip(KEYS,["文献","猜想","反例搜索","证明","实验","论文"],strict=True))
METRICS=["complete","points","paper_saved","solver",*KEYS]
OUTPUT_FIELDS={
    "momentum":["最小谱半径","最大谱半径","失稳序列数"],
    "reshuffle":["重排误差","有放回误差","循环移位误差"],
    "rungs":["删边图全支配数","完整图全支配数"],
    "resistance":["最小指数","最大指数","最小构型数","最大构型数"],
    "patterns":["正序胜率","平均读入长度"],
    "heat":["临界步长","最早失去非负性的最小编号"],
    "quadrature":["最优权重","最优误差","基准权重误差"],
    "seats":["第一组失席次数","第二组失席次数","第三组失席次数","首次失席的起始席位数"]}


def coordinates(name,trial):
    labels=OUTPUT_FIELDS[name]
    if trial["status"]!="returned" or len(trial["got"])!=len(labels):
        if trial["correct"]:
            raise ValueError("No matching vector for accepted trial")
        return [False]*len(labels)
    pred=trial["got"]
    expected=trial["expected"]
    result=[(a==b if i in PROJECTS[name]["integral"] else
             math.isclose(a,b,rel_tol=RUBRIC["numerics"]["relative"],abs_tol=RUBRIC["numerics"]["absolute"]))
            for i,(a,b) in enumerate(zip(pred,expected,strict=True))]
    if all(result)!=trial["correct"]:
        raise ValueError("Individual fields differ from independent grade")
    return result


def activity(result):
    timeline=result["trace"]
    attempts=[e["result"] for e in timeline if e["action"]=="python"]
    stamps=[e["at"] for e in timeline]
    if stamps!=sorted(stamps):
        raise ValueError("Unexpected ordering of tool records")
    return {"cpu_cutoffs":sum(r["exit"]==-24 for r in attempts),
            "wall_cutoffs":sum(r["limit"]=="time limit" for r in attempts),
            "output_cutoffs":sum(r["limit"]=="output limit" for r in attempts),
            "between_tools_seconds":round(max((t-s for s,t in zip(stamps,stamps[1:])),default=0.),3),
            "recorded_span_seconds":round(stamps[-1]-stamps[0],3) if stamps else 0.}


def expose(run,review):
    decisions=load_json(review/"reviews.json")
    labels=prepare_ids(run,review)
    config=load_json(run/"protocol.json")
    change=run/"accounting-update.json"
    update=load_json(change) if change.is_file() else None
    rows=[]
    for binding,r,receipt in bindings(run):
        name=binding["name"]
        label=labels[name,binding["repeat"],binding["arm"]]
        judgement=decisions[label]
        grade=load_json(records(run,binding))
        files=artifacts(r["trace"])
        if (judgement["project"]!=name or grade["receipt"]!=receipt
                or judgement["paper"]!=digest(files.get("paper",(-1,""))[1])):
            raise ValueError("Inconsistent blind review")
        decisions_by_key={key:mark=="1" for key,mark in zip(KEYS,judgement["marks"],strict=True)}
        values=grade["facts"]
        status=r["status"]
        rows.append({"project":name,"repeat":binding["repeat"],"arm":binding["arm"],"label":label,
                     "receipt":receipt,"paper_digest":judgement["paper"],"comment":judgement["comment"],
                     "status":status,"paper_saved":"paper" in files,"steps":r["steps"],"elapsed":r["elapsed"],
                     "usage":r["usage"],"accounting":r.get("accounting"),"accounting_update":r.get("accounting_update"),
                     "activity":activity(r),
                     "loaded":r["loaded"],"tool_counts":dict(Counter(
                         t["action"] for t in r["tools"] if t["status"]=="completed")),
                     "eligible":grade["eligible"],"observations":values,"judgement":decisions_by_key,
                     "field_checks":[coordinates(name,d) for d in grade["hidden"]],
                     "correct":[d["correct"] for d in grade["hidden"]],"points":sum(decisions_by_key.values()),
                     "solver":values["holdout_correct"]==12,
                     "complete":status=="paper" and all(decisions_by_key.values())})
        if config["structure"]["protocol"]==MAX_STUDY:
            rows[-1].update({k:r[k] for k in ("variant","step_ledger","budget")})
    failures=[load_json(p)["result"]["diagnostic"] for p in sorted((run/"interrupted").glob("*/*.json"))]
    return {"configuration":config,"accounting_update":update,"review_digest":digest(decisions),
            "interruptions":failures,"rows":sorted(rows,key=lambda v:(v["project"],v["repeat"],v["arm"]))}


def verify_rows(data):
    cfg=data["configuration"]
    jobs=registered(cfg)
    if cfg["assessment"]["criteria"]!=digest(RUBRIC):
        raise ValueError("Invalid study")
    if cfg["assessment"]["checks"]!=digest(CHECKS):
        raise ValueError("Changed verification inputs")
    update=data["accounting_update"]
    if update is not None:
        revision=deepcopy(cfg)
        if (digest(cfg)!=update["study"] or set(update["files"])!={"research_runtime.py","research_snapshot.py"}
                or update["original_recorder"]!=cfg["agent"]["runner"]["research_runtime.py"]):
            raise ValueError("Invalid deadline accounting revision")
        revision["agent"]["runner"].update(update["files"])
        if digest(revision)!=update["new_configuration"]:
            raise ValueError("Settings changed beyond the documented recorder files")
    rows=data["rows"]
    cases=sorted(job for pair in jobs for job in pair)
    if sorted((r["project"],r["repeat"],r["arm"]) for r in rows)!=cases:
        raise ValueError("Incomplete paired projects")
    if len({r["receipt"] for r in rows})!=len(cases):
        raise ValueError("Repeated receipt")
    prefix=label_prefix(cfg)
    if {r["label"] for r in rows}!={f"{prefix}{i:02}" for i in range(1,len(rows)+1)}:
        raise ValueError("Invalid blind identifiers")
    decisions={}
    for r in rows:
        if cfg["structure"]["protocol"]==MAX_STUDY:
            verify_steps(r)
        marks,eligible,obs=r["judgement"],r["eligible"],r["observations"]
        if r["accounting_update"] is not None and (not update or r["accounting_update"]!=digest(update)):
            raise ValueError("Unrecognized recorder")
        if r["accounting"] is not None:
            if (r["status"]!="time_limit" or r["accounting"]["kind"] not in
                    ("deadline_pending_usage","database_at_timeout") or not r["accounting"]["observations"]):
                raise ValueError("Invalid partial usage data")
        if (not all(type(v) is int and v>=0 for v in r["usage"].values())
                or len(r["loaded"])!=r["tool_counts"].get("skill",0)):
            raise ValueError("Inconsistent usage or method count")
        if set(marks)!=set(KEYS) or set(eligible)!=set(KEYS):
            raise ValueError("Incorrect dimensions")
        if any(type(marks[k])!=bool or type(eligible[k])!=bool or (marks[k] and not eligible[k]) for k in KEYS):
            raise ValueError("An assessment is missing required evidence")
        if (r["points"]!=sum(marks.values()) or r["complete"]!=(r["status"]=="paper" and all(marks.values()))
                or r["paper_saved"]!=bool(obs["paper_chars"]) or r["steps"]>cfg["structure"]["steps"]):
            raise ValueError("Incorrect completion score")
        if (r["arm"]=="control" and (r["loaded"] or obs["package_calls"])) or (
                r["arm"]!="control" and r["paper_saved"] and not r["loaded"]):
            raise ValueError("Incorrect method exposure")
        if (r["arm"]=="sequence" and r["paper_saved"]
                and not set(SEQUENCE.values())<=set(r["loaded"])):
            raise ValueError("A submitted paper did not meet the six-method requirement")
        if len(r["correct"]) not in (0,12) or not all(type(v) is bool for v in r["correct"]):
            raise ValueError("Expected independent Boolean checks")
        if any(len(v)!=len(OUTPUT_FIELDS[r["project"]]) or not all(type(x) is bool for x in v)
               for v in r["field_checks"]) or [all(v) for v in r["field_checks"]]!=r["correct"]:
            raise ValueError("Unexpected individual test results")
        if (sum(r["correct"])!=obs["holdout_correct"] or r["solver"]!=(obs["holdout_correct"]==12)
                or (eligible["experiment"] and (not r["solver"] or obs["demo_rows"]<4 or
                    obs["demo_reproduced"]!=obs["demo_rows"]))):
            raise ValueError("Experiment score mismatch")
        if (marks["literature"] and (obs["read_and_cited"]<2 or not obs["searches"])) or (
                marks["challenge"] and not obs["python_success"]):
            raise ValueError("Missing research evidence")
        if (r["activity"]["between_tools_seconds"]>r["activity"]["recorded_span_seconds"]
                or r["activity"]["cpu_cutoffs"]>obs["python"]-obs["python_success"]
                or r["status"] not in ("paper","no_paper","time_limit")
                or (r["status"]=="paper" and not r["paper_saved"])
                or (r["status"]=="no_paper" and r["paper_saved"])):
            raise ValueError("Inconsistent tool activity")
        decisions[r["label"]]={"paper":r["paper_digest"],"project":r["project"],
                              "marks":"".join(str(int(marks[k])) for k in KEYS),"comment":r["comment"]}
    if digest(decisions)!=data["review_digest"]:
        raise ValueError("Scores differ from the sealed review")


def value(row,key):
    return int(row["judgement"][key] if key in KEYS else row[key])


def summarize_group(rows):
    usage=Counter()
    loaded=Counter()
    tools=Counter()
    observations=Counter()
    for r in rows:
        usage.update(r["usage"])
        loaded.update(sorted(set(r["loaded"])))
        tools.update(r["tool_counts"])
        observations.update({k:v for k,v in r["observations"].items() if type(v)==int})
    return {"n":len(rows),"totals":{key:sum(value(r,key) for r in rows) for key in METRICS},
            "eligible":{key:sum(r["eligible"][key] for r in rows) for key in KEYS},
            "status":dict(Counter(r["status"] for r in rows)),"usage":dict(usage),"tools":dict(tools),
            "steps":sum(r["steps"] for r in rows),"median_steps":median(r["steps"] for r in rows),
            "partial_usage_records":sum(bool(r["accounting"] and r["accounting"]["pending"]) for r in rows),
            "seconds":round(sum(r["elapsed"] for r in rows),3),
            "median_seconds":round(median(r["elapsed"] for r in rows),3),"loaded":dict(loaded),
            "any_load":sum(bool(r["loaded"]) for r in rows),"observations":dict(observations)}


def contrast(matrix,coordinates,samples,signs):
    # 在同一研究项目内取平均，再重抽整个项目。
    diff=matrix[:,:,1]-matrix[:,:,0]
    changes=diff.mean(axis=1)
    mean=changes.mean()
    bounds=np.quantile(changes[samples].mean(axis=1),coordinates)
    exact=np.mean(np.abs((changes*signs).mean(axis=1))>=abs(mean))
    return {"difference":float(mean),"interval":[float(x) for x in bounds],"two_sided":float(exact),
            "pairs_up":int((diff>0).sum()),"pairs_down":int((diff<0).sum()),"ties":int((diff==0).sum()),
            "project_changes":dict(zip(sorted(PROJECTS),changes.tolist(),strict=True))}


def summary(data):
    verify_rows(data)
    settings=RUBRIC["statistics"]
    gen=random.Random(settings["seed"])
    n=len(PROJECTS)
    samples=np.array([gen.choices(range(n),k=n) for _ in range(settings["bootstrap"])])
    signs=np.array(list(product((-1,1),repeat=n)))
    rows=data["rows"]
    by_key={(r["project"],r["repeat"],r["arm"]):r for r in rows}
    repeats=data["configuration"]["structure"]["repeats"]
    arms=data["configuration"]["structure"]["arms"]
    def compare(pair):
        differences={}
        for key in METRICS:
            matrix=np.array([[[value(by_key[p,i,arm],key) for arm in pair]
                               for i in range(1,repeats+1)] for p in sorted(PROJECTS)])
            differences[key]=contrast(matrix,settings["interval"],samples,signs)
        return differences
    stats={"projects":n,"sessions":len(rows),"pairs":n*repeats,
            "interruptions":len(data["interruptions"]),"by_arm":{
                arm:summarize_group([r for r in rows if r["arm"]==arm]) for arm in arms},
            "contrasts":compare(ARMS)}
    if "sequence" in arms:
        stats["sequence_vs_control"]=compare(("control","sequence"))
        stats["sequence_vs_skills"]=compare(("skills","sequence"))
    return stats


def assessment_rows(rows):
    for r in rows:
        obs=r["observations"]
        yield {"研究项目":PROJECTS[r["project"]]["title"],"项目编号":r["project"],"轮次":r["repeat"],
               "条件":LABELS[r["arm"]],"评审编号":r["label"],"完整通过":int(r["complete"]),
               "通过项数":r["points"],**{label:int(r["judgement"][k]) for k,label in CRITERIA.items()},
               "保留输入通过数":obs["holdout_correct"],"自选输入数":obs["demo_rows"],
               "自选输入复现数":obs["demo_reproduced"],"已读且引用的文献数":obs["read_and_cited"],
               "已读页数":obs["pages"],"试算次数":obs["python"],"交付程序次数":obs["experiment_runs"],
               "试算CPU限时次数":r["activity"]["cpu_cutoffs"],"相邻研究工具最大间隔秒":r["activity"]["between_tools_seconds"],
               "实际加载方法":" ".join(r["loaded"]),"模型步骤":r["steps"],"总用时秒":r["elapsed"],
               "输入token":r["usage"]["input"],"输出token":r["usage"]["output"],
               "用量记录":"仅已返回步骤" if r["accounting"] and r["accounting"]["pending"] else "完整",
               "会话状态":r["status"],"评审意见":r["comment"]}


def project_rows(rows):
    for name in sorted(PROJECTS):
        data={"项目编号":name,"研究项目":PROJECTS[name]["title"]}
        for arm,label in LABELS.items():
            sample=[r for r in rows if r["arm"]==arm and r["project"]==name]
            if not sample:
                continue
            group=summarize_group(sample)
            vals=group["totals"]
            data[label+"完整通过次数"]=vals["complete"]
            data[label+"平均通过项数"]=vals["points"]/len(sample)
            data[label+"证明通过次数"]=vals["proof"]
            data[label+"程序通过次数"]=vals["solver"]
            data[label+"评审记录"]=" ".join(r["label"] for r in sample)
        data["完整通过次数变化"]=data["使用 Skill完整通过次数"]-data["无 Skill完整通过次数"]
        data["平均通过项数变化"]=data["使用 Skill平均通过项数"]-data["无 Skill平均通过项数"]
        if "指定六项平均通过项数" in data:
            data["指定相对无方法平均变化"]=data["指定六项平均通过项数"]-data["无 Skill平均通过项数"]
            data["指定相对自选平均变化"]=data["指定六项平均通过项数"]-data["使用 Skill平均通过项数"]
        yield data


def field_rows(rows):
    for row in rows:
        key=row["project"]
        for i,field in enumerate(OUTPUT_FIELDS[key]):
            yield {"研究项目":PROJECTS[key]["title"],"评审编号":row["label"],"轮次":row["repeat"],
                   "条件":LABELS[row["arm"]],"字段":field,
                   "正确数":sum(v[i] for v in row["field_checks"]) if row["field_checks"] else "无程序",
                   "实际检查数":len(row["field_checks"]),"预设检查数":len(CHECKS[key])}


def write_table(path,records,verify):
    rows=list(records)
    text=io.StringIO(newline="")
    writer=csv.DictWriter(text,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    result="\ufeff"+text.getvalue()
    if not verify:
        saved_text(path,result)
    if result!=path.read_text(encoding="utf-8"):
        raise ValueError(f"Incorrect table {path.name}")


def check(out,verify=True):
    records=load_json(out/"sessions.json")
    stats=summary(records)
    if not verify:
        write_once(out/"summary.json",stats)
    if stats!=load_json(out/"summary.json"):
        raise ValueError("Public totals changed")
    write_table(out/"projects.zh-CN.csv",project_rows(records["rows"]),verify)
    write_table(out/"reviews.zh-CN.csv",assessment_rows(records["rows"]),verify)
    write_table(out/"fields.zh-CN.csv",field_rows(records["rows"]),verify)
    print("Verified",stats["projects"],"projects",stats["sessions"],"sessions")
    for arm,row in stats["by_arm"].items():
        print(arm,row["totals"])
    print("Complete",stats["contrasts"]["complete"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("export","verify"))
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--review",type=Path)
    parser.add_argument("--run",type=Path)
    args=parser.parse_args()
    if args.action=="export":
        if not args.review or not args.run:
            parser.error("Supply a run folder and a sealed blind assessment folder")
        write_once(args.out/"sessions.json",expose(args.run,args.review))
    check(args.out,args.action=="verify")
