from collections import Counter
from fractions import Fraction as F
from itertools import permutations
from math import isqrt
import os
from pathlib import Path
import unittest

import networkx as nx

from vmbench.actions import TOOLS, run_tool, working_copies
from vmbench.grading import equal
from vmbench.programs import cases, schedule, select_prompt
from vmbench.suite import digest


class DesignTests(unittest.TestCase):
    def test_frozen_actions(self):
        self.assertEqual(digest(cases()),"22afdc0a8e88fb85c53e98d1540f1ffbfec68c8ba11f8552678da91a2a7ac2d2")
        self.assertEqual(Counter(a for _,a in schedule()), {"none":21,"target":21,"tool":21,"bundle":21})
        for row in cases():
            question = select_prompt(row,"")[1]["content"]
            self.assertIn(row["task"],question)
            for verb in TOOLS[row["skill"]]:
                self.assertIn(verb + " =",question)


@unittest.skipUnless(os.environ.get("VERYMATH_REPOS"), "check out the locked repositories first")
class ProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = working_copies(Path(os.environ["VERYMATH_REPOS"]))
        packages,_ = cls.enterClassContext(cls.source)
        cls.given = {item["id"]:item for item in cases()}
        cls.evidence = {}
        for key, item in cls.given.items():
            name = item["skill"]
            executions = {action:run_tool(name,action,item["data"],packages[name]) for action in TOOLS[name]}
            cls.evidence[key] = executions[item["action"]]
        cls.checked = set()

    def compare(self,key,answers):
        self.checked.add(key)
        expected = self.given[key]["expected"]
        self.assertEqual(len(answers),len(expected))
        for v,w in zip(answers,expected):
            self.assertTrue(equal(v,w), f"{key}: got {v}, expected {w}")

    @classmethod
    def tearDownClass(cls):
        if cls.checked!=cls.given.keys():
            raise ValueError("Reference check missing: " + str(cls.given.keys()-cls.checked))

    def test_powers(self):
        a,b,c=(self.evidence[k] for k in ("P1","P2","P3"))
        self.compare("P1",[a["first_strict_N_on_closed_subinterval"],a["strict_bound_at_n"]])
        self.compare("P2",[b["strict_bound_at_n"],b["first_strict_N_on_closed_subinterval"]])
        self.assertEqual(c["status"],"search_limit")
        self.compare("P3",[8*9999**10000<10000**10000,8*9999**21000<10000**21000])

    def test_segments(self):
        for name in ("R1","R2","R3"):
            row=self.evidence[name]
            seg=self.given[name]["data"]
            energy=sum(F(t)*F(v)**2 for t,v in seg)
            time=sum(F(t) for t,_ in seg)
            distance=abs(sum(F(t)*F(v) for t,v in seg))
            self.assertEqual(F(row["integral_L2_squared"]),energy)
            self.assertEqual(F(row["distance"]),distance)
            self.assertEqual(F(row["corrected_bound_squared"]),time*energy)
        a,b,c=(self.evidence[n] for n in ("R1","R2","R3"))
        self.compare("R1",[a["distance"],a["integral_L2_squared"],a["corrected_bound_squared"]])
        self.compare("R2",[b["distance"],b["RMS_squared"],b["corrected_bound_squared"]])
        self.compare("R3",[c["distance"],c["integral_L2_squared"],not c["violates_unit_factor_integral"]])

    def test_graphs(self):
        for key in ("G1","G2","G3"):
            graph=nx.from_graph6_bytes(self.given[key]["data"].encode())
            count=0
            for seq in permutations(range(1,len(graph))):
                if seq[0]<seq[-1] and all(graph.has_edge(x,y) for x,y in zip((0,*seq),(*seq,0))):
                    count+=1
            self.assertEqual(count,self.evidence[key]["hamilton_cycles"])
        a,b,c=(self.evidence[n] for n in ("G1","G2","G3"))
        self.compare("G1",[a["m"],len(a["cut_vertices"]),a["hamilton_cycles"]])
        self.compare("G2",[b["n"],b["m"],b["hamilton_cycles"]])
        self.compare("G3",[c["m"],c["hamilton_cycles"],bool(c["cut_vertices"])])

    def test_design(self):
        a,b,c=(self.evidence[n] for n in ("M1","M2","M3"))
        self.compare("M1",[*a["a_b"],a["absolute_error_bounds_a_b"][1]])
        self.compare("M2",[b["rank"]==2,b["rank"],len(b["nullspace"])])
        self.compare("M3",[*c["a_b"],*c["absolute_error_bounds_a_b"]])

    def test_units(self):
        a,b,c=(self.evidence[n] for n in ("S1","S2","S3"))
        ref=a["iid_sign_reference"]
        self.compare("S1",[ref["estimate"],ref["two_sided_p_under_half"],ref["n_non_ties"],
                           a["interpretation"]=="conditional_on_declared_iid_design"])
        self.compare("S2",[b["median_difference"],b["mean_difference"],b["wins"]])
        self.compare("S3",[c["wins"],c["losses"],c["iid_sign_reference"]["estimate"]])

    def test_rational_intervals(self):
        for key in ("C1","C2","C3"):
            value,digits=self.given[key]["data"]
            row=self.evidence[key]
            left,right=[F(t)*10**digits for t in row["interval"]]
            self.assertEqual(left,isqrt(value*10**(2*digits)))
            self.assertEqual(right,left+1)
            if key=="C1":
                self.compare(key,[str(left),str(right),row["absolute_error_at_most"]])
            elif key=="C2":
                self.compare(key,[str(left),str(right),left**2==value*10**(2*digits)])
            else:
                self.compare(key,[479584**2>value*10**(2*digits),str(left),str(right)])

    def test_replay(self):
        a,b,c=(self.evidence[n] for n in ("T1","T2","T3"))
        self.assertEqual(a["audit"]["status"],"supplied_results_match")
        self.compare("T1",[a["result"][k] for k in ("first_index","value","factor")])
        self.compare("T2",[b["status"]=="restricted",b["missing_files"],b["status"]=="supplied_results_match"])
        self.assertEqual(c["audit"]["status"],"outside_tolerance")
        self.compare("T3",[c["original"]["primes_before"],c["submission"]["primes_before"],
                           c["audit"]["status"]=="supplied_results_match"])
