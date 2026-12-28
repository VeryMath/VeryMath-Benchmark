import csv
from collections import Counter
from pathlib import Path
import unittest

from vmbench.agent_report import ARMS, per_skill, summarize, task_table
from vmbench.suite import ROOT, load_json, read_suite


REPORT=ROOT/"results/opencode-glm-5.3-flash"


class AgentReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load_json(REPORT/"sessions.json")
        cls.summary=load_json(REPORT/"summary.json")
        cls.rows=cls.data["rows"]

    def test_complete_and_disjoint(self):
        grouped=Counter((row["case"],row["arm"]) for row in self.rows)
        self.assertEqual(grouped,Counter((key,arm) for key in read_suite() for arm in ARMS))
        self.assertEqual(self.data["configuration"]["agent"]["model_id"],"glm-5.3-flash")
        self.assertEqual(len({row["receipt"] for row in self.rows}),468)
        self.assertFalse(any(row["loaded"] or row["package_access"] for row in self.rows if row["arm"]=="none"))
        self.assertTrue(all(row["saves"] for row in self.rows if row["correct"]))
        allowed={"arm","case","skill","track","kind","receipt","state","grade","correct","fields","hits",
                 "boolean_equivalent","loaded","intended","steps","elapsed","tokens","tool_calls","tool_errors",
                 "python_runs","python_successes","recovered","package_access","materials","readbacks","saves"}
        for row in self.rows:
            self.assertEqual(set(row),allowed)

    def test_pair_sets(self):
        for section in [self.summary,*self.summary["tracks"].values()]:
            for key,pair in section["differences"].items():
                newer,old=key.split("-")
                def solve(arm):
                    return {r["case"] for r in self.rows if r["arm"]==arm and r["correct"]
                            and (section is self.summary or self.summary["tracks"][r["track"]] is section)}
                a,b=solve(old),solve(newer)
                self.assertEqual(len(b-a),pair["gain"])
                self.assertEqual(len(a-b),pair["loss"])
                self.assertEqual(len(a&b),pair["both"])
                self.assertEqual(len(a|b)+pair["neither"],pair["n"])
                self.assertEqual(round((len(b)-len(a))*100/pair["n"],3),pair["delta_pp"])

    def test_summary_and_exports(self):
        self.assertEqual(summarize(self.data),self.summary)
        with (REPORT/"skills.csv").open(encoding="utf-8",newline="") as stream:
            actual=list(csv.DictReader(stream))
        self.assertEqual(52,len(actual))
        self.assertEqual(list(per_skill(self.rows)),actual)
        with (REPORT/"tasks.zh-CN.csv").open(encoding="utf-8-sig",newline="") as stream:
            self.assertEqual(list(task_table(self.rows)),list(csv.DictReader(stream)))
        for arm in ARMS:
            row=self.summary["arms"][arm]
            self.assertEqual(row["n"],row["submitted"]+row["no_submission"]+row["timeouts"])
            self.assertEqual(row["fields"],468)
            self.assertEqual(row["correct"],sum(int(r[arm]) for r in actual))
            self.assertEqual(row["python_runs"],sum(r["python_runs"] for r in self.rows if r["arm"]==arm))
            self.assertEqual(row["token_usage"]["input"],sum(int(r[arm+"_tokens_in"]) for r in actual))

    def test_actions_and_evidence(self):
        for label in ("native","named"):
            observations=self.summary["activity"][label]["observational_subsets"]
            by_arm=self.summary["arms"][label]
            self.assertEqual(sum(bucket["n"] for bucket in observations.values()),156)
            self.assertEqual(sum(bucket["condition_correct"] for bucket in observations.values()),by_arm["correct"])
            self.assertEqual(observations["intended"]["n"],by_arm["intended"])
            self.assertEqual(observations["no_load"]["n"],156-by_arm["loaded_any"])
            self.assertEqual(sum(bucket["control_correct"] for bucket in observations.values()),
                             self.summary["arms"]["none"]["correct"])
