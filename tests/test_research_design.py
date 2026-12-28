import unittest

from vmbench.guided_runtime import design, pairs
from vmbench.research_judge import RUBRIC
from vmbench.research_oracles import PROJECTS
from vmbench.research_runtime import ARMS, schedule, structure
from vmbench.suite import digest


class ResearchProtocols(unittest.TestCase):
    def test_matched_implementation(self):
        fixed=structure()
        guided=design()
        self.assertEqual(digest(fixed),"e7cde911785c0725dc5be0c715c6a5010584e9dee38c2ba4d88f784b16a6f344")
        self.assertEqual({k for k in set(fixed)|set(guided) if fixed.get(k)!=guided.get(k)},
                         {"protocol","schedule","prompt","repeats","variant_request","seed","notebook"})
        self.assertEqual(guided["variant_request"],"low")
        self.assertEqual(guided["repeats"],1)
        self.assertEqual(fixed["repeats"],2)
        self.assertEqual(fixed["arms"],list(ARMS))
        self.assertEqual(set(RUBRIC["proof_targets"]),set(PROJECTS))

    def test_matched_projects(self):
        jobs=list(pairs())
        self.assertEqual(len(jobs),8)
        self.assertEqual(len(list(schedule(PROJECTS))),16)
        self.assertEqual({entry for pair in jobs for entry in pair},
                         {(key,1,arm) for key in PROJECTS for arm in ARMS})
        self.assertEqual(sum(pair[0][2]=="skills" for pair in jobs),4)
        for left,right in jobs:
            self.assertEqual(left[:2],right[:2])
            self.assertNotEqual(left[2],right[2])
