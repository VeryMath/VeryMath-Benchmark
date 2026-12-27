from itertools import product
import json
import unittest

from vmbench.publication import MAIN, EXTRA
from vmbench.suite import ROOT, load_json, read_suite


PUBLIC=ROOT/"results/qwen3-4b-v1"


class ReleaseTests(unittest.TestCase):
    def test_all_conditions_present(self):
        for group,arms,keys in (
            ("primary",MAIN,read_suite().keys()),
            ("programs",EXTRA,[r["id"] for r in load_json(ROOT/"extensions/programs.json")]),
        ):
            records=load_json(PUBLIC/(group+".json"))["rows"]
            self.assertCountEqual([(r["case"],r["arm"]) for r in records],list(product(keys,arms)))
            self.assertEqual(len(records),len({r["receipt"] for r in records}))
            self.assertTrue(all(0<r["input_tokens"] and 0<r["output_tokens"]<=384 for r in records))
            self.assertTrue(all(0<=r["field_hits"]<=r["fields"] for r in records))

    def test_original_and_secondary_pair_counts_from_sets(self):
        for group in ("primary","programs"):
            data=load_json(PUBLIC/(group+".json"))["rows"]
            revised={v["receipt"] for v in load_json(PUBLIC/(group+"-quoted-booleans.json"))}
            self.assertTrue(revised<={r["receipt"] for r in data if not r["correct"]})
            n=len({r["case"] for r in data})
            for suffix in ("-summary","-sensitivity"):
                report=load_json(PUBLIC/(group+suffix+".json"))
                corrected=suffix=="-sensitivity"
                comparisons=report["all"]["paired"] if corrected else report["comparisons"]
                def passes(arm):
                    return {row["case"] for row in data if row["arm"]==arm and (
                        row["status"]=="correct" or (corrected and row["receipt"] in revised))}
                for result in comparisons.values():
                    a,b=passes(result["old"]),passes(result["new"])
                    self.assertEqual(result["n"],n)
                    self.assertEqual(result["old_correct"],len(a))
                    self.assertEqual(result["new_correct"],len(b))
                    self.assertEqual(result["gain"],len(b-a))
                    self.assertEqual(result["loss"],len(a-b))
                    self.assertEqual(result["both"],len(a&b))
                    self.assertEqual(result["neither"],n-len(a|b))
                    self.assertEqual(result["delta_pp"],round((len(b)-len(a))*100/n,3))

    def test_no_raw_text_or_paths_in_score_records(self):
        forbidden={"reason","text","messages","response","answer","provider_key","api_key",
                   "endpoint_id","workspace","runner_home"}
        for name in ("primary","programs"):
            content=load_json(PUBLIC/(name+".json"))
            self.assertTrue(all(not forbidden.intersection(row) for row in content["rows"]))
            self.assertNotIn("http",json.dumps(content))
            self.assertIn(content["rows"][0]["arm"],MAIN+EXTRA)

    def test_paired_totals(self):
        strict=load_json(PUBLIC/"primary-summary.json")
        for key in MAIN:
            totals=strict["totals"][key]
            groups=[track["totals"][key] for track in strict["track"].values()]
            for label in ("n","correct","invalid","field_hits","input_tokens","output_tokens","length_stops"):
                self.assertEqual(totals[label],sum(part[label] for part in groups))
            self.assertEqual(totals["total_fields"],468)
        for row in strict["diagnosis"]["subsets"].values():
            self.assertEqual(row["target-none"]["n"],row["auto52-none"]["n"])
        self.assertEqual(sum(len(bits) for bits in strict["diagnosis"]["outcomes"].values()),156)
