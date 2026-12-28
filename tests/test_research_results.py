import unittest
from collections import Counter
from itertools import product

from vmbench.research_report import check, summary, OUTPUT_FIELDS
from vmbench.research_comparison import verify
from vmbench.research_oracles import PROJECTS, oracle
from vmbench.sequence_runtime import SEQUENCE, trials
from vmbench.suite import ROOT, load_json


PRIMARY=ROOT/"results/opencode-research-v1"
GUIDED=ROOT/"results/opencode-guided-v1"


def paired_check(test,source):
    data=load_json(source/"sessions.json")
    stats=summary(data)
    groups=data["configuration"]["structure"]["arms"]
    rows=data["rows"]
    repeats=data["configuration"]["structure"]["repeats"]
    test.assertEqual(Counter(x["arm"] for x in rows),{k:8*repeats for k in groups})
    test.assertEqual(stats,load_json(source/"summary.json"))
    for arm in groups:
        subset=[r for r in rows if r["arm"]==arm]
        tally=stats["by_arm"][arm]
        test.assertEqual(tally["totals"]["points"],sum(sum(r["judgement"].values()) for r in subset))
        test.assertEqual(tally["totals"]["complete"],sum(r["status"]=="paper" and r["points"]==6 for r in subset))
        test.assertEqual(tally["observations"]["holdout_correct"],sum(sum(r["correct"]) for r in subset))
    for name,a,b in (("contrasts","control","skills"),("sequence_vs_control","control","sequence"),
                     ("sequence_vs_skills","skills","sequence")):
        if b not in groups:
            continue
        for metric,item in stats[name].items():
            total=stats["by_arm"][b]["totals"][metric]-stats["by_arm"][a]["totals"][metric]
            test.assertAlmostEqual(total/(8*repeats),item["difference"])
            test.assertEqual(item["pairs_up"]+item["pairs_down"]+item["ties"],8*repeats)
            changes=list(item["project_changes"].values())
            outcomes=[abs(sum(s*v for s,v in zip(signs,changes)))>=abs(sum(changes))
                      for signs in product((-1,1),repeat=len(changes))]
            test.assertEqual(sum(outcomes)/len(outcomes),item["two_sided"])
    check(source)


class ResearchResults(unittest.TestCase):
    def test_research_results(self):
        paired_check(self,PRIMARY)
        data=load_json(PRIMARY/"sessions.json")
        rows=data["rows"]
        self.assertEqual(sum(r["paper_saved"] for r in rows),10)
        self.assertEqual(sum(bool(r["correct"]) for r in rows),11)
        self.assertEqual(sum(r["solver"] for r in rows),4)
        self.assertEqual(sum(bool(r["accounting"]) for r in rows),15)
        self.assertEqual(sum(r["accounting_update"] is not None for r in rows),30)
        self.assertEqual(sum(r["observations"]["python"] for r in rows),663)
        self.assertEqual(Counter(s for r in rows for s in r["loaded"]),
                         {"counterexample-search":15,"example-lab":1})
        self.assertTrue(all(not set(r)&{"session_id","program","code","provider","trace","input","text"} for r in rows))
        for key,t in PROJECTS.items():
            self.assertEqual(len(OUTPUT_FIELDS[key]),len(oracle(key,t["examples"][0])))

    def test_three_condition_design(self):
        registered=list(trials())
        self.assertEqual(len(registered),8)
        self.assertEqual({job for group in registered for job in group},
                         set(product(PROJECTS,[1],["control","skills","sequence"])))
        self.assertEqual(len(set(SEQUENCE.values())),6)
        for group in registered:
            self.assertEqual(len({item[0] for item in group}),1)
            self.assertEqual(len(group),3)

    def test_guided_results(self):
        paired_check(self,GUIDED)
        rows=load_json(GUIDED/"sessions.json")["rows"]
        self.assertEqual(sum(set(SEQUENCE.values())<=set(r["loaded"]) for r in rows),7)
        self.assertEqual(sum(bool(r["correct"]) for r in rows),19)
        self.assertEqual(sum(r["paper_saved"] for r in rows),15)
        self.assertEqual(sum(r["solver"] for r in rows),8)
        self.assertEqual(sum(r["status"]=="time_limit" for r in rows),6)
        self.assertEqual(sum(r["arm"]=="skills" and r["loaded"]==["counterexample-search"] for r in rows),8)

    def test_combined_results_and_fraction_sensitivity(self):
        facts,table=verify()
        self.assertEqual(facts["distinct_sessions"],56)
        self.assertEqual(facts["evaluated_inputs"],360)
        self.assertEqual(facts["submitted_materials"],24)
        self.assertEqual(facts["complete"],0)
        self.assertEqual(facts["time_limits"],21)
        self.assertEqual(facts["adjusted_cases"],{"G13":12})
        self.assertEqual([r["程序全部输入通过"] for r in table],[1,3,3,3,2])
        self.assertEqual([r["允许分数六字段后程序全部通过"] for r in table],[1,3,3,3,3])
        self.assertEqual([r["平均通过项数"] for r in table],[25/16,27/16,20/8,20/8,21/8])
