from collections import Counter
import unittest

from vmbench.guided_runtime import design as previous_design
from vmbench.max_runtime import (ARMS, BUDGET, COMMON, MODEL, OUTPUT, PREVIOUS, SECONDS,
                                 SEQUENCE, STEPS, VARIANT, blocks, design, prompts)
from vmbench.research_oracles import PROJECTS
from vmbench.suite import ROOT, digest, load_json


class MaxDesign(unittest.TestCase):
    def test_fresh_three_way_schedule(self):
        order=blocks()
        self.assertEqual(len(order),8)
        actual=[job for group in order for job in group]
        self.assertEqual(len(actual),24)
        self.assertEqual(set(actual),{(key,1,arm) for key in PROJECTS for arm in ARMS})
        for group in order:
            self.assertEqual(len({job[0] for job in group}),1)
        for slot in range(3):
            self.assertEqual(sorted(Counter(group[slot][2] for group in order).values()),[2,3,3])
        self.assertEqual(digest(order),design()["schedule"])

    def test_equivalent_material(self):
        plan=design()
        earlier=previous_design()
        for key in ("questions","projects","documents","sources","entry"):
            self.assertEqual(plan[key],earlier[key])
        self.assertEqual((MODEL,VARIANT,STEPS,SECONDS,OUTPUT),("glm-5.3-flash","max",120,5400,32000))
        self.assertGreater(STEPS,earlier["steps"])
        self.assertGreater(SECONDS,earlier["seconds"])
        self.assertNotIn(PREVIOUS,COMMON)
        self.assertIn(BUDGET,COMMON)
        self.assertEqual(prompts("control"),prompts("skills"))
        self.assertTrue(all(s in prompts("sequence") for s in SEQUENCE.values()))
        self.assertEqual(SEQUENCE,load_json(ROOT/"research/sequence.json"))
        self.assertEqual(len(set(SEQUENCE.values())),6)
