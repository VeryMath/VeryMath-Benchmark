from __future__ import annotations

import argparse
from collections import Counter
import csv
from pathlib import Path
from statistics import mean

from .actions import TOOLS
from .programs import cases as tool_cases, schedule
from .protocol import read_plan, write_once
from .report import paired, read_results, summarize
from .runner import order
from .suite import ROOT, digest, load_json, read_suite, suite_id


MAIN = ("none","target","auto45","auto52")
EXTRA = ("none","target","tool","bundle")
FIXED_PLAN = "31389a859be0eaaa12272374013e322ec34bb26160803eb516f3bee382755a3f"
FIELDS = ["case","arm","skill","track","kind","language","correct","status","field_hits","fields",
          "input_tokens","output_tokens","elapsed","finish","receipt"]


def export(plan_dir, run_dir, extra_dir, out):
    plan = read_plan(plan_dir)
    main_config, main_rows = read_results(plan, run_dir)
    extra_summary = load_json(extra_dir/"summary.json")
    extra_rows = load_json(extra_dir/"items.json")
    payload = {
        "primary":{"config":main_config,"rows":[{k:r[k] for k in FIELDS+["selected","prompt"]} for r in main_rows]},
        "programs":{"config":extra_summary["configuration"],
                    "rows":[{k:r[k] for k in FIELDS+["operation"]} for r in extra_rows]},
    }
    for group, data in payload.items():
        # 发布记录只含选择、统计和不可逆内容摘要，排除原文、原始回答和项目路径。
        result = validate(group, data, plan)
        write_once(out / (group+".json"),data)
        write_once(out / (group+"-summary.json"),result)
        save_table(data["rows"],out/(group+"-skills.csv"))
    print("Scored and checked",len(main_rows),len(extra_rows),"responses")


def validate(group, data, plan):
    cfg,rows = data["config"],data["rows"]
    if (digest(plan)!=FIXED_PLAN or plan["suite"]!=suite_id(read_suite())):
        raise ValueError("The published comparison must use the frozen plan")
    spec=load_json(ROOT/"locks/model.json")
    extra=group=="programs"
    identity=cfg["model" if extra else "engine"]
    if (identity["backend"]!="mlx" or identity["model"]!=spec["model"] or identity["revision"]!=spec["revision"]
            or identity["model_files"]["model.safetensors"]!=spec["sha256"] or identity["temperature"]!=0):
        raise ValueError("Unexpected model in the published results")
    if extra:
        if (cfg["questions"]!=digest(tool_cases()) or cfg["references"]!=plan["sources"]
                or cfg["budget"]!=384 or cfg["selection_budget"]!=32 or cfg["seed"]!=31031):
            raise ValueError("Unexpected program settings")
        sequence=[(item["id"],arm,item) for item,arm in schedule()]
    else:
        if (cfg["plan"]!=FIXED_PLAN or cfg["count"]!=624 or tuple(cfg["arms"])!=MAIN
                or cfg["order_seed"]!=spec["arm_order_seed"] or cfg["max_tokens"]!=spec["max_tokens"]):
            raise ValueError("Unexpected primary settings")
        sequence=list(order(plan,MAIN,cfg["order_seed"]))
    if len(rows)!=len(sequence) or len({row["receipt"] for row in rows})!=len(sequence):
        raise ValueError("Incomplete run or repeated receipt")
    questions = read_suite()
    for row,(key,arm,request) in zip(rows,sequence,strict=True):
        if row["case"]!=key or row["arm"]!=arm:
            raise ValueError("Case or condition out of order")
        if extra:
            name,expected = request["skill"],request["expected"]
            allowed = [*TOOLS[name],"skip","invalid"] if arm in ("tool","bundle") else [None]
            if row["operation"] not in allowed or row["track"]!="program":
                raise ValueError("Action outside the declared menu")
        else:
            case = questions[key]
            name,expected = case.skill,case.expected
            if (row["selected"]!=request["selected"] or row["prompt"]!=request["input"] or
                    (row["kind"],row["track"],row["language"])!=(case.kind,case.track,case.language)):
                raise ValueError("Incorrect method or case metadata")
        if (row["skill"]!=name or len(expected)!=row["fields"] or
                not 0<=row["field_hits"]<=len(expected) or row["elapsed"]<=0 or
                row["input_tokens"]<1 or not 0<=row["output_tokens"]<=384):
            raise ValueError("Incorrect field or resource accounting")
        if row["status"] not in {"correct","wrong","invalid_format","wrong_length"}:
            raise ValueError("Unknown status")
        if (row["correct"] is not (row["status"]=="correct")
                or row["correct"] is not (row["field_hits"]==len(expected))):
            raise ValueError("Inconsistent grade")
    report = summarize(rows)
    if extra:
        for arm in ("tool","target"):
            report["comparisons"]["bundle-"+arm]=paired(rows,arm,"bundle")
        actions={c["id"]:c["action"] for c in tool_cases()}
        for arm in ("tool","bundle"):
            subset=[r for r in rows if r["arm"]==arm]
            report["totals"][arm].update(
                reference_action=sum(r["operation"]==actions[r["case"]] for r in subset),
                skipped=sum(r["operation"]=="skip" for r in subset),
                invalid_selection=sum(r["operation"]=="invalid" for r in subset))
    else:
        report["routing"]=routing(plan,questions)
        report["sensitivity"]=sensitivity(rows,questions)
        report["diagnosis"]=diagnose(rows)
    # 完整逐项证据另存，避免在同一份报告重复打印每个方法的所有数字。
    del report["skill"]
    return report


def routing(plan,questions):
    groups={}
    for label in ("all","previous","additions"):
        subset=[u for u in plan["units"] if label=="all" or
                (questions[u["case"]].skill in TOOLS)==(label=="additions")]
        groups[label]={}
        for arm in ("auto45","auto52"):
            ranks=[u["rankings"][arm] for u in subset]
            targets=[questions[u["case"]].skill for u in subset]
            groups[label][arm]={"n":len(targets),"none_selected":sum(not v for v in ranks),
                                "top1":sum(key in rank[:1] for key,rank in zip(targets,ranks)),
                                "top3":sum(key in rank for key,rank in zip(targets,ranks))}
    return groups


def sensitivity(rows,questions):
    # 探索性分析。保留原始分母，另列格式、截断及不同检索结果对应的表现。
    answers={(r["case"],r["arm"]):r for r in rows}
    results={}
    for arm in ("target","auto45","auto52"):
        pairs=[(answers[(key,"none")],answers[(key,arm)]) for key in questions]
        def subset(group):
            return {"n":len(group),"none":sum(x["correct"] for x,y in group),
                    "other":sum(y["correct"] for x,y in group)}
        results[arm]={
            "both_formatted":subset([(x,y) for x,y in pairs if all(
                r["status"] in ("correct","wrong") for r in (x,y))]),
            "both_untruncated":subset([(x,y) for x,y in pairs if x["finish"]==y["finish"]=="stop"]),
            "excluding_workflow":subset([(x,y) for x,y in pairs if x["track"]!="workflow"]),
            "excluding_text_identifiers":subset([(x,y) for x,y in pairs if all(
                not isinstance(v,str) or v.lstrip("-").replace("/","").isdigit()
                for v in questions[x["case"]].expected)]),
            "selected_intended":subset([(x,y) for x,y in pairs if y["selected"]==y["skill"]]),
            "other_or_absent":subset([(x,y) for x,y in pairs if y["selected"]!=y["skill"]]),
            "average_extra_input_tokens":round(mean(y["input_tokens"]-x["input_tokens"] for x,y in pairs),2),
            "gain_from_invalid":sum(y["correct"] and x["status"] in ("invalid_format","wrong_length") for x,y in pairs),
            "loss_to_invalid":sum(x["correct"] and y["status"] in ("invalid_format","wrong_length") for x,y in pairs),
        }
    same=Counter()
    for key in questions:
        for a in ("auto45","auto52"):
            selected=answers[(key,a)]
            contrast=answers[(key,"target" if selected["selected"] else "none")]
            if selected["prompt"]==contrast["prompt"]:
                same["matched_inputs"]+=1
                same["different_correctness"]+=selected["correct"]!=contrast["correct"]
    results["same_prompt"]=dict(same)
    return results


def diagnose(rows):
    by_case=group_by_case(rows)
    labels={(True,True):"both_correct",(False,True):"only_with",
            (True,False):"only_without",(False,False):"both_wrong"}
    outcomes={key:[] for key in labels.values()}
    flags={key:[] for key in ("missed_entry_target_correct_auto_wrong",
                             "other_entry_correct_target_wrong","only_with_format_recovered",
                             "only_without_format_lost","truncated_target","truncated_none")}
    for key,group in sorted(by_case.items()):
        a,d,c=(group[k] for k in ("none","target","auto52"))
        outcomes[labels[(a["correct"],d["correct"])]].append(key)
        if c["selected"]!=c["skill"]:
            if d["correct"] and not c["correct"]:
                flags["missed_entry_target_correct_auto_wrong"].append(key)
            if c["correct"] and not d["correct"]:
                flags["other_entry_correct_target_wrong"].append(key)
        if d["correct"] and a["status"] in ("invalid_format","wrong_length"):
            flags["only_with_format_recovered"].append(key)
        if a["correct"] and d["status"] in ("invalid_format","wrong_length"):
            flags["only_without_format_lost"].append(key)
        for row in (a,d):
            if row["finish"]=="length":
                flags["truncated_"+row["arm"]].append(key)
    subsets={}
    for label in ("previous","additions"):
        subset=[r for r in rows if (r["skill"] in TOOLS)==(label=="additions")]
        subsets[label]={f"{b}-{a}":paired(subset,a,b,False) for a,b in (
            ("none","target"),("none","auto52"),("auto45","auto52"))}
    return {"outcomes":outcomes,"flags":flags,"subsets":subsets}


def group_by_case(rows):
    groups={}
    for row in rows:
        conditions=groups.setdefault(row["case"],{})
        if row["arm"] in conditions:
            raise ValueError("Duplicate condition for the same case")
        conditions[row["arm"]]=row
    return groups


def table(rows):
    arms=EXTRA if any(r["arm"]=="bundle" for r in rows) else MAIN
    groups={}
    for row in rows:
        groups.setdefault(row["skill"],{})[row["case"],row["arm"]]=row
    for key,group in sorted(groups.items()):
        cases=sorted({case for case,_ in group})
        result={"skill":key,"track":next(iter(group.values()))["track"],"n":len(cases)}
        for arm in arms:
            result[arm]=sum(group[case,arm]["correct"] for case in cases)
        for arm in arms[1:]:
            result[arm+"_minus_none"]=result[arm]-result["none"]
            for label,old,new in (("gains",False,True),("losses",True,False)):
                result[arm+"_"+label]=" ".join(case for case in cases if
                    (group[case,"none"]["correct"],group[case,arm]["correct"])==(old,new))
        yield {k:str(v) for k,v in result.items()}


def save_table(rows,path):
    records=list(table(rows))
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(records[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def verify(plan_dir, location):
    plan=read_plan(plan_dir)
    for name in ("primary","programs"):
        data=load_json(location/(name+".json"))
        actual=validate(name,data,plan)
        if actual!=load_json(location/(name+"-summary.json")):
            raise ValueError(f"Summary mismatch for {name}")
        with (location/(name+"-skills.csv")).open(encoding="utf-8",newline="") as stream:
            if list(csv.DictReader(stream))!=list(table(data["rows"])):
                raise ValueError(f"Method comparison mismatch for {name}")
        print(name,len(data["rows"]),"rows verified",digest(data))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Export or verify public score records without model text")
    parser.add_argument("action",choices=("export","verify"))
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--run",type=Path)
    parser.add_argument("--program-summary",type=Path)
    args=parser.parse_args()
    if args.action=="export":
        if not args.run or not args.program_summary:
            parser.error("Supply --run and --program-summary")
        export(args.plan,args.run,args.program_summary,args.out)
    verify(args.plan,args.out)
