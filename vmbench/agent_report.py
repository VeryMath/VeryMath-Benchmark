from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from math import isfinite
from pathlib import Path
from statistics import median

from .agentic import ARMS, SEED, SUITE, checked_record, plan_rows, schedule
from .grading import equal, grade, numeric
from .protocol import write_once
from .report import paired
from .suite import digest, load_json, read_suite, source_lock


def check_config(config,cases):
    if (config["protocol"]!="opencode-agentic-v1" or config["arms"]!=list(ARMS)
            or config["suite"]!=SUITE or config["sources"]!=source_lock()
            or config["order_seed"]!=SEED or config["schedule_sha256"]!=digest(list(schedule(cases)))
            or config["agent"]["steps"]!=8 or config["agent"]["timeout_seconds"]!=240):
        raise ValueError("Unknown source, task version or comparison order")


def read_sessions(run, *, partial=False):
    cases=read_suite()
    config=load_json(run/"config.json")
    check_config(config,cases)
    records=[]
    expected=set()
    seen=set()
    for binding in plan_rows(config,cases):
        path=run/"sessions"/binding["key"]/(binding["arm"]+".json")
        expected.add(path)
        if not path.exists() and partial:
            continue
        entry,receipt=checked_record(path,binding)
        result=entry["result"]
        case=cases[binding["key"]]
        if result["status"]!="time_limit":
            session=result["session_hash"]
            if session in seen or result["model"]!=config["agent"]["model_id"]:
                raise ValueError("Repeated session or mismatched model")
            seen.add(session)
            if result["input_hash"]!=digest({"question":case.task,"fields":case.fields}):
                raise ValueError("Wrong user inputs")
            saves=[e for e in result["observations"] if e["action"]=="submit"]
            if saves:
                body=json.dumps(result["submission"],ensure_ascii=False,allow_nan=False).encode()
                if hashlib.sha256(body).hexdigest()!=saves[-1]["digest"]:
                    raise ValueError("Final answer differs from the saved artifact")
            if bool(saves)!=(result["status"]=="submitted"):
                raise ValueError("Inconsistent saved artifact state")
        records.append((binding,case,result,receipt))
    if set((run/"sessions").glob("*/*.json"))-expected:
        raise ValueError("Unexpected session records")
    return config,records


def progress(run):
    _,entries=read_sessions(run,partial=True)
    covered=Counter(a["key"] for a,_,_,_ in entries)
    print("Completed",len(entries),"/ 468. Fully paired",sum(n==3 for n in covered.values()),"/ 156")
    for arm in ARMS:
        subset=[r for b,c,r,_ in entries if b["arm"]==arm]
        print(arm,dict(Counter(r["status"] for r in subset)),
              "loaded",sum(bool(r.get("loaded")) for r in subset),
              "Python actions",sum(s["action"]=="python" for r in subset for s in r["observations"]),
              "steps",sum(r.get("steps",0) for r in subset))


def score_one(binding,case,r,receipt):
    arm=binding["arm"]
    all_events=r["observations"]
    tools=r.get("tools",[])
    python=[e for e in all_events if e["action"]=="python"]
    state=[v["exit"]==0 and not v["limit"] for v in python]
    result={"correct":False,"status":r["status"],"field_hits":0}
    relaxed=False
    if r["status"]=="submitted":
        result=grade(json.dumps(r["submission"],ensure_ascii=False),case)
        if result["status"] in ("wrong","correct"):
            relaxed=all(equal(value,gold) or (type(gold) is bool and type(value) is str
                        and value==str(gold).lower())
                        for value,gold in zip(result["answer"],case.expected,strict=True))
    loaded=r.get("loaded",[])
    if arm=="none" and loaded:
        raise ValueError("Unexpected document in control session")
    return {
        "case":case.key,"skill":case.skill,"track":case.track,"kind":case.kind,"arm":arm,
        "receipt":receipt,"state":r["status"],"grade":result["status"],"correct":result["correct"],
        "fields":len(case.expected),"hits":result["field_hits"],"boolean_equivalent":relaxed,
        "loaded":loaded,"intended":case.skill in loaded,
        "steps":r.get("steps"),"elapsed":r["elapsed"],"tokens":r.get("usage"),
        "tool_calls":len(tools) if tools else None,"tool_errors":sum(t["status"]!="completed" for t in tools),
        "python_runs":len(python),"python_successes":sum(state),
        "recovered":any(not ok and any(state[i+1:]) for i,ok in enumerate(state)),
        "package_access":sum(bool(v["package"]) for v in python),
        "materials":sum(e["action"]=="material" for e in all_events),
        "readbacks":sum(e["action"]=="inspect" for e in all_events),
        "saves":sum(e["action"]=="submit" for e in all_events),
    }


def by_arm(rows):
    count=len(rows)
    correct=sum(r["correct"] for r in rows)
    usage=Counter()
    for row in rows:
        if row["tokens"] is not None:
            usage.update(row["tokens"])
    return {"n":count,"correct":correct,"pass_percent":round(100*correct/count,3),
            "boolean_equivalent":sum(r["boolean_equivalent"] for r in rows),
            "submitted":sum(r["state"]=="submitted" for r in rows),
            "timeouts":sum(r["state"]=="time_limit" for r in rows),
            "no_submission":sum(r["state"]=="no_submission" for r in rows),
            "field_hits":sum(r["hits"] for r in rows),"fields":sum(r["fields"] for r in rows),
            "loaded_any":sum(bool(r["loaded"]) for r in rows),"intended":sum(r["intended"] for r in rows),
            "used_other_only":sum(bool(r["loaded"]) and not r["intended"] for r in rows),
            "multi_method":sum(len(set(r["loaded"]))>1 for r in rows),
            "python_tasks":sum(r["python_runs"]>0 for r in rows),
            "any_python_success":sum(r["python_successes"]>0 for r in rows),
            "package_tasks":sum(r["package_access"]>0 for r in rows),
            "failed_then_succeeded":sum(r["recovered"] for r in rows),
            "revised_submissions":sum(r["saves"]>1 for r in rows),
            "readback_tasks":sum(r["readbacks"]>0 for r in rows),
            "input_file_tasks":sum(r["materials"]>0 for r in rows),
            "steps":sum(r["steps"] or 0 for r in rows),
            "at_step_limit":sum(r["steps"]==8 for r in rows),
            "tool_calls":sum(r["tool_calls"] or 0 for r in rows),
            "tool_errors":sum(r["tool_errors"] for r in rows),
            "python_runs":sum(r["python_runs"] for r in rows),
            "python_successes":sum(r["python_successes"] for r in rows),
            "total_saves":sum(r["saves"] for r in rows),
            "token_usage":dict(usage),"usage_coverage":sum(r["tokens"] is not None for r in rows),
            "median_seconds":round(median(r["elapsed"] for r in rows),3),
            "seconds":round(sum(r["elapsed"] for r in rows),3)}


def comparisons(rows):
    pairs=[("none","native"),("none","named"),("native","named")]
    return {new+"-"+base:paired(rows,base,new) for base,new in pairs}


def behavior(rows):
    matched=defaultdict(dict)
    for row in rows:
        matched[row["case"]][row["arm"]]=row
    report={}
    for arm in ("native","named"):
        exposure={key:[] for key in ("no_load","intended","other_only")}
        losses=defaultdict(list)
        gained=defaultdict(list)
        for key,arms in sorted(matched.items()):
            base,actual=arms["none"],arms[arm]
            category="intended" if actual["intended"] else ("other_only" if actual["loaded"] else "no_load")
            exposure[category].append((base,actual))
            if base["correct"] and not actual["correct"]:
                losses[actual["grade"]].append(key)
            if not base["correct"] and actual["correct"]:
                gained[base["grade"]].append(key)
        report[arm]={"losses":dict(losses),"gains":dict(gained),"observational_subsets":{
            name:{"n":len(cases),"control_correct":sum(a["correct"] for a,b in cases),
                  "condition_correct":sum(b["correct"] for a,b in cases),
                  "gains":sum(not a["correct"] and b["correct"] for a,b in cases),
                  "losses":sum(a["correct"] and not b["correct"] for a,b in cases)}
            for name,cases in exposure.items()}}
    return report


def summarize(data):
    questions=read_suite()
    config,rows=data["configuration"],data["rows"]
    check_config(config,questions)
    names={case.skill for case in questions.values()}
    if len(rows)!=468 or len({r["receipt"] for r in rows})!=468:
        raise ValueError("Missing or repeated session records")
    for (key,arm),row in zip(schedule(questions),rows,strict=True):
        q=questions[key]
        if ((row["case"],row["arm"],row["skill"],row["track"],row["kind"])!=(key,arm,q.skill,q.track,q.kind)
                or row["fields"]!=len(q.expected) or row["correct"] is not (row["hits"]==row["fields"])
                or row["correct"] is not (row["grade"]=="correct") or (row["correct"] and not row["boolean_equivalent"])
                or not 0<=row["hits"]<=row["fields"] or row["state"] not in ("time_limit","submitted","no_submission")
                or row["intended"] is not (q.skill in row["loaded"]) or not set(row["loaded"])<=names
                or (arm=="none" and (row["loaded"] or row["package_access"]))
                or not 0<row["elapsed"] or not isfinite(row["elapsed"])
                or (row["state"]=="submitted" and not row["saves"])
                or (row["state"]!="submitted" and row["boolean_equivalent"])
                or not 0<=row["python_successes"]<=row["python_runs"]):
            raise ValueError(f"Invalid record for {key}/{arm}")
        if row["state"]!="time_limit" and not 1<=row["steps"]<=8:
            raise ValueError("Invalid step count")
        if row["state"]!="time_limit":
            if set(row["tokens"])!={"input","output","reasoning","cache_read","cache_write"} or any(
                    type(v) is not int or v<0 for v in row["tokens"].values()):
                raise ValueError("Unexpected usage record")
            if row["package_access"]>0 and not row["loaded"]:
                raise ValueError("Package access without an approved method")
    def summary(group):
        return {"arms":{arm:by_arm([r for r in group if r["arm"]==arm]) for arm in ARMS},
                "differences":comparisons(group)}
    new={"research-primer","result-comparison","example-lab","model-formulation",
         "statistical-inference","certified-computation","research-compendium"}
    unavailable={r["case"] for r in rows if r["state"]!="submitted"}
    labels={key for key,c in questions.items() if any(
        type(v) is str and numeric(v) is None for v in c.expected)}
    def diagnostics(keys):
        sample=[r for r in rows if r["case"] not in keys]
        return {"n":len(sample)//len(ARMS),
                "correct":{a:sum(v["correct"] for v in sample if v["arm"]==a) for a in ARMS}}
    return {**summary(rows),"tracks":{t:summary([r for r in rows if r["track"]==t])
            for t in ("math","evidence","workflow")},
            "seven_additions":summary([r for r in rows if r["skill"] in new]),
            "descriptive_sensitivity":{"all_submitted":diagnostics(unavailable),
                                       "no_text_identifiers":diagnostics(labels)},
            "activity":behavior(rows),
            "allow_boolean_strings":comparisons([dict(r,correct=r["boolean_equivalent"]) for r in rows])}


def per_skill(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[r["skill"]].append(r)
    for skill in sorted(groups):
        subset=groups[skill]
        result={"skill":skill,"track":subset[0]["track"],"questions":len(subset)//3}
        for a in ARMS:
            sample=[r for r in subset if r["arm"]==a]
            result[a]=sum(r["correct"] for r in sample)
            result[a+"_python"]=sum(r["python_runs"]>0 for r in sample)
            if a!="none":
                result[a+"_minus_none"]=result[a]-result["none"]
                result[a+"_loaded"]=sum(bool(r["loaded"]) for r in sample)
                result[a+"_intended"]=sum(r["intended"] for r in sample)
                result[a+"_package"]=sum(r["package_access"]>0 for r in sample)
            result[a+"_seconds"]=round(sum(r["elapsed"] for r in sample),2)
            result[a+"_tokens_in"]=sum((r["tokens"] or {}).get("input",0) for r in sample)
            result[a+"_tokens_out"]=sum((r["tokens"] or {}).get("output",0) for r in sample)
            result[a+"_submitted"]=sum(r["state"]=="submitted" for r in sample)
            result[a+"_revised"]=sum(r["saves"]>1 for r in sample)
        yield {k:str(v) for k,v in result.items()}


def task_table(rows):
    paired_rows=defaultdict(dict)
    for row in rows:
        paired_rows[row["case"]][row["arm"]]=row
    for key,group in sorted(paired_rows.items()):
        case={"题号":key, "目标方法":group["none"]["skill"],
              "类别":{"math":"数学","evidence":"证据","workflow":"流程"}[group["none"]["track"]]}
        for arm,label in (("none","无方法"),("native","自主选择"),("named","指定方法")):
            row=group[arm]
            case[label+"判定"]=row["grade"]
            case[label+"正确字段数"]=row["hits"]
            case[label+"字段总数"]=row["fields"]
            case[label+"步骤"]=row["steps"] if row["steps"] is not None else "超时"
            case[label+"计算次数"]=row["python_runs"]
            case[label+"成功计算"]=row["python_successes"]
            case[label+"读取输入"]=row["materials"]
            case[label+"提交次数"]=row["saves"]
            case[label+"耗时秒"]=row["elapsed"]
            if arm!="none":
                case[label+"实际调用"]=" ".join(row["loaded"]) or "未加载"
                case[label+"包内计算次数"]=row["package_access"]
        yield {k:str(v) for k,v in case.items()}


def export(run,out):
    config,entries=read_sessions(run)
    data={"configuration":config,"rows":[score_one(*item) for item in entries]}
    summary=summarize(data)
    write_once(out/"sessions.json",data)
    write_once(out/"summary.json",summary)
    methods=list(per_skill(data["rows"]))
    with (out/"skills.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(methods[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(methods)
    tasks=list(task_table(data["rows"]))
    with (out/"tasks.zh-CN.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(tasks[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(tasks)


def verify(out):
    data=load_json(out/"sessions.json")
    summary=summarize(data)
    if summary!=load_json(out/"summary.json"):
        raise ValueError("Mismatched totals")
    with (out/"skills.csv").open(encoding="utf-8",newline="") as stream:
        if list(csv.DictReader(stream))!=list(per_skill(data["rows"])):
            raise ValueError("Mismatched method results")
    with (out/"tasks.zh-CN.csv").open(encoding="utf-8-sig",newline="") as stream:
        if list(csv.DictReader(stream))!=list(task_table(data["rows"])):
            raise ValueError("Mismatched task records")
    print(json.dumps({k:summary[k] for k in ("arms","differences")},indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Check OpenCode session coverage and paired artifact grades")
    parser.add_argument("action",choices=("progress","export","verify"))
    parser.add_argument("--run",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if args.action!="verify" and not args.run:
        parser.error("Need a run directory")
    if args.action=="progress":
        progress(args.run)
    else:
        if not args.out:
            parser.error("Need a public results directory")
        if args.action=="export":
            export(args.run,args.out)
        verify(args.out)
