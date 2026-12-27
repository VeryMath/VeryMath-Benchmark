from collections import Counter
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from vmbench.grading import equal, numeric
from vmbench.protocol import messages, prepare, read_plan
from vmbench.runner import order
from vmbench.sources import load_guides
from vmbench.suite import ROOT, digest, digest_bytes, load_json, read_suite, suite_id


class ProtocolTests(unittest.TestCase):
    def test_public_suite(self):
        cases = read_suite()
        self.assertEqual(len(cases), 156)
        self.assertEqual(len({c.skill for c in cases.values()}), 52)
        self.assertEqual(set(Counter(c.skill for c in cases.values()).values()), {3})
        self.assertEqual(Counter(c.track for c in cases.values()), {"math":72,"workflow":33,"evidence":51})
        self.assertEqual(sum(len(case.expected) for case in cases.values()),468)
        self.assertEqual(suite_id(cases), "2f68a855e3fdfbf99591ed520d055cb8f027f77668ed3c576fd6fbca1143783a")

    def test_question_contains_only_public_prompt(self):
        for item in read_suite().values():
            with self.subTest(item=item.key):
                system, question = messages(item)
                self.assertEqual(system["role"], "system")
                self.assertEqual(question["content"], "Question\n"+item.task+"\n\nRequested answer fields\n"+item.fields)
                self.assertNotIn(item.basis, question["content"])
                self.assertNotIn(item.key, question["content"])

    def test_declared_fractions_numbers_and_boolean_semantics(self):
        cases = read_suite()
        for case in cases.values():
            for value in case.expected:
                self.assertTrue(equal(value,value))
                if isinstance(value,bool):
                    self.assertFalse(equal(int(value),value))
                elif numeric(value) is not None:
                    self.assertFalse(equal(bool(value),value))
                    self.assertTrue(equal(float(numeric(value)),value))
        total = cases["math-formula-converter.apply"].expected[-1]
        self.assertTrue(equal(1.000001,total))
        self.assertFalse(equal(1.000002,total))
        self.assertFalse(equal("1/0",total))

@unittest.skipUnless(os.environ.get("VERYMATH_REPOS"), "set VERYMATH_REPOS to the pinned repositories")
class SourceIntegration(unittest.TestCase):
    def test_admm_input_matches_committed_measurements(self):
        import csv
        from statistics import mean, median
        from vmbench.sources import git
        from vmbench.suite import source_lock
        repo="AI4Math-Computational-Mathematics"
        root=Path(os.environ["VERYMATH_REPOS"])/repo
        ref=source_lock()["sources"][repo][1]
        raw=git(root,"show",ref+":skills/statistical-inference/examples/admm.csv")
        pairs=list(csv.DictReader(raw.decode().splitlines()))
        case=read_suite()["statistical-inference.apply"]
        for column in ("baseline","candidate"):
            self.assertIn(",".join(row[column] for row in pairs),case.task)
        changes=[int(row["candidate"])-int(row["baseline"]) for row in pairs]
        self.assertEqual(case.expected[:3],[median(changes),sum(v!=0 for v in changes),mean(changes[:-1])])

    def test_pinned_inputs_and_comparison_order(self):
        root = Path(os.environ["VERYMATH_REPOS"]).resolve(strict=True)
        old, new = (load_guides(root, version) for version in (0,1))
        self.assertEqual((len(old),len(new)),(45,52))
        self.assertTrue(old.keys() < new.keys())
        staging = ROOT / ".work"
        staging.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=staging) as scratch:
            out = Path(scratch)
            prepare(root, out, 20261227)
            plan = read_plan(out)
            self.assertEqual(digest(plan),"31389a859be0eaaa12272374013e322ec34bb26160803eb516f3bee382755a3f")
            arms = ["none","target","auto45","auto52"]
            requests = list(order(plan,arms,104729))
            self.assertEqual(len(requests),624)
            self.assertEqual(len({(k,a) for k,a,_ in requests}),624)
            cases = read_suite()
            for key,arm,row in requests:
                data = load_json(out / "prompts" / (row["input"]+".json"))
                self.assertEqual(row["input"],digest(data))
                reference = row["reference"]
                if arm == "none":
                    self.assertIsNone(reference)
                if arm == "target":
                    self.assertEqual(row["selected"],cases[key].skill)
                if reference:
                    origin = old if arm == "auto45" else new
                    raw = origin[row["selected"]].text
                    self.assertEqual(digest_bytes(raw.encode()),reference["sha256"])
                    self.assertEqual(data, messages(cases[key], raw))
                else:
                    self.assertEqual(data,messages(cases[key]))

    def test_operational_references(self):
        guides=load_guides(Path(os.environ["VERYMATH_REPOS"]),1)
        cases=read_suite()
        for key in ("archon-helper.apply","archon-helper.transfer","danus-helper.apply",
                    "danus-helper-dsh.apply","danus-helper-dsh.transfer","rethlas-helper.apply",
                    "rethlas-helper.transfer","agent-laboratory-workflow.transfer"):
            case=cases[key]
            for value in case.expected:
                if not isinstance(value,bool):
                    with self.subTest(case=key, field=value):
                        self.assertIn(str(value),guides[case.skill].text)
