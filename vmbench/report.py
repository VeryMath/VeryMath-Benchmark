from __future__ import annotations

from collections import Counter, defaultdict
import csv
from math import isfinite
from pathlib import Path
from statistics import median

import numpy as np
from scipy.stats import binomtest

from .grading import grade
from .protocol import read_plan, write_once
from .runner import order
from .suite import digest, load_json, read_suite


def read_results(plan, run):
    cfg = load_json(run / "run.json")
    if cfg["plan"] != digest(plan) or cfg["count"] != len(plan["units"]) * len(cfg["arms"]):
        raise ValueError("Unexpected run configuration")
    cases = read_suite()
    results = []
    for index, (key, arm, choice) in enumerate(order(plan, cfg["arms"], cfg["order_seed"]), 1):
        path = run / "responses" / key / (arm + ".json")
        if not path.is_file():
            raise ValueError(f"Missing result {key}/{arm}. Resume the original run first.")
        record = load_json(path)
        checksum = record.pop("receipt")
        binding = {"case":key,"arm":arm,"input":choice["input"],"index":index,"run":digest(cfg)}
        if record["binding"] != binding or digest(record) != checksum:
            raise ValueError(f"Changed receipt {key}/{arm}")
        if (not isfinite(record["elapsed"]) or record["elapsed"] < 0 or record["input_tokens"] < 1
                or not 0 <= record["output_tokens"] <= cfg["max_tokens"]):
            raise ValueError(f"Invalid accounting {key}/{arm}")
        case = cases[key]
        judgement = grade(record["text"], case)
        results.append({"case":key,"arm":arm,"skill":case.skill,"track":case.track,
                        "kind":case.kind,"language":case.language,"selected":choice["selected"],
                        "prompt":choice["input"],"fields":len(case.expected),
                        "input_tokens":record["input_tokens"],"output_tokens":record["output_tokens"],
                        "elapsed":record["elapsed"],"finish":record["finish"],"receipt":checksum,
                        **judgement})
    return cfg, results


def bootstrap(changes):
    # 每次整组重抽同一方法下的所有题，保留每一道题的配对。
    if len(changes) < 2:
        return None
    effects = np.array([(sum(v),len(v)) for v in changes.values()])
    rng = np.random.default_rng(1643)
    draws = rng.integers(0, len(effects), size=(20000,len(effects)))
    totals = effects[draws].sum(axis=1)
    return [round(float(x), 3) for x in np.quantile(100*totals[:,0]/totals[:,1], [0.025,0.975])]


def paired(rows, baseline, treatment, interval=True):
    left = {r["case"]: r for r in rows if r["arm"] == baseline}
    right = {r["case"]: r for r in rows if r["arm"] == treatment}
    if not left or left.keys() != right.keys():
        raise ValueError("Missing paired cases")
    counts = Counter()
    changes = defaultdict(list)
    for key in sorted(left):
        a, b = left[key], right[key]
        effect = int(b["correct"])-int(a["correct"])
        changes[a["skill"]].append(effect)
        counts["gain" if effect==1 else "loss" if effect==-1 else
               "both" if a["correct"] else "neither"] += 1
    n = len(left)
    result = {"old":baseline,"new":treatment,"n":n,"methods":len(changes),
              **{k:counts[k] for k in ("gain","loss","both","neither")},
              "old_correct":counts["loss"]+counts["both"],"new_correct":counts["gain"]+counts["both"],
              "delta_pp":round(100*(counts["gain"]-counts["loss"])/n,3)}
    if interval:
        result["cluster_interval_pp"] = bootstrap(changes)
        positive = sum(sum(v)>0 for v in changes.values())
        negative = sum(sum(v)<0 for v in changes.values())
        result.update(improved_methods=positive, regressed_methods=negative,
                      unchanged_methods=len(changes)-positive-negative)
        result["sign_test_by_method"] = (float(binomtest(positive,positive+negative).pvalue)
                                         if positive+negative else None)
    return result


def totals(rows):
    return {"n":len(rows),"correct":sum(r["correct"] for r in rows),
            "pass_percent":round(100*sum(r["correct"] for r in rows)/len(rows),3),
            "field_hits":sum(r["field_hits"] for r in rows),
            "total_fields":sum(r["fields"] for r in rows),
            "invalid":sum(r["status"] in {"invalid_format","wrong_length"} for r in rows),
            "length_stops":sum(r["finish"]=="length" for r in rows),
            "input_tokens":sum(r["input_tokens"] for r in rows),
            "output_tokens":sum(r["output_tokens"] for r in rows),
            "seconds":round(sum(r["elapsed"] for r in rows),3),
            "median_seconds":round(median(r["elapsed"] for r in rows),3)}


def summarize(rows):
    arms = sorted({r["arm"] for r in rows})
    if "none" not in arms or len(arms) < 2:
        raise ValueError("The comparison requires a no-Skill group and at least one other group")
    expected = {(r["case"], r["arm"]) for r in rows}
    if len(expected)!=len(rows) or len({r["case"] for r in rows})*len(arms)!=len(rows):
        raise ValueError("Duplicate or incomplete comparison")
    pairs = [("none",arm) for arm in arms if arm!="none"]
    for a,b in [("auto45","auto52"),("auto52","target"),("tool","target")]:
        if {a,b} <= set(arms):
            pairs.append((a,b))
    group = lambda part, ci: {
        "totals":{a: totals([r for r in part if r["arm"]==a]) for a in arms},
        "comparisons":{b+"-"+a:paired(part,a,b,ci) for a,b in pairs}}
    return {**group(rows, True),
            **{field:{k:group([v for v in rows if v[field]==k], field=="track")
                      for k in sorted({r[field] for r in rows})}
               for field in ("track","kind","language","skill")}}


def score(folder: Path, run: Path, out: Path):
    plan = read_plan(folder)
    cfg, rows = read_results(plan, run)
    summary = summarize(rows)
    out.mkdir(exist_ok=True, parents=True)
    write_once(out / "summary.json", {"run":cfg,"suite":plan["suite"],**summary})
    write_once(out / "items.json", rows)
    with (out / "skills.csv").open("w", newline="", encoding="utf-8") as stream:
        arms = sorted(summary["totals"])
        writer = csv.writer(stream)
        writer.writerow(["skill","n",*arms,*[a+"_minus_none" for a in arms if a!="none"]])
        for key, row in summary["skill"].items():
            numbers = {a:row["totals"][a]["correct"] for a in arms}
            writer.writerow([key,row["totals"]["none"]["n"],*numbers.values(),
                             *[numbers[a]-numbers["none"] for a in arms if a!="none"]])
    for arm, record in summary["totals"].items():
        print(arm, record)
    for pair, record in summary["comparisons"].items():
        print(pair, record)
