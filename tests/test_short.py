from fractions import Fraction as F
from itertools import combinations
from math import comb, factorial, isqrt
import os
from pathlib import Path
import unittest

import networkx as nx
import sympy as sp

from vmbench.grading import equal
from vmbench.short import ARMS, config, inputs, remove_version_section
from vmbench.sources import load_guides
from vmbench.suite import ROOT, digest, load_json, read_suite


class ShortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items=load_json(ROOT/"extensions/short.json")
        cls.expected={v[0]:v[3] for v in cls.items}

    def test_separate_questions(self):
        self.assertEqual(digest(self.items),"36c9378d8f48f03172cab96cb5e60bf106c144a19e61cde94b328a230d51adb4")
        self.assertEqual({v.skill for v in read_suite().values()},self.expected.keys())
        self.assertFalse({v.task for v in read_suite().values()} & {q[1] for q in self.items})
        self.assertFalse(any(type(v) is bool for row in self.expected.values() for v in row))

    def check(self,key,*values):
        for value,ref in zip(values,self.expected[key],strict=True):
            self.assertTrue(equal(str(value),ref), f"{key} {value} vs {ref}")

    def test_counts(self):
        self.check("research-primer",next(k for k in range(1,30) if F(3,4)**k<F(1,16)))
        self.check("convergence-analysis",next(k for k in range(20) if 256*F(1,4)**k<F(1,16)))
        graph=nx.cycle_graph(9)
        selected=set().union(*(set(graph[i])|{i} for i in [0,3,5]))
        self.check("graph-theory-paper-reading",len(selected),len(graph)-len(selected))
        self.check("example-lab",factorial(5)//2,comb(6,3))
        graph=nx.complete_bipartite_graph(4,5)
        graph.remove_edge(0,4)
        self.check("graph-theory-researcher",graph.size(),len(nx.max_weight_matching(graph)),
                   sum(len(c)==4 for c in nx.simple_cycles(graph,length_bound=4)))
        g=nx.disjoint_union(nx.complete_graph(5),nx.empty_graph(1))
        self.check("invariant-computation",nx.number_connected_components(g),len(nx.cycle_basis(g)),len(g)-g.size())
        self.check("sagemath-skill",sp.partition(8),sum(comb(7,i) for i in range(8)))
        lo=isqrt(3*1000**2)
        self.check("certified-computation",lo,lo+1,(lo+1)**2-3000000)
        self.check("skill-evolution",41+10-4,F(10-4,60)*100)
        self.check("scientific-computing-reproduction",8,F(8,12),12-10)
        self.check("research-evaluation",34-29,31-29,50-(31+34-29))

    def test_models(self):
        cost,profit=[2,4,3,5],[6,10,8,13]
        optimum,pair=max((sum(profit[i] for i in selection),selection) for k in range(3)
                         for selection in combinations(range(4),k) if sum(cost[i] for i in selection)<=7)
        self.check("optskills",optimum,*(j+1 for j in pair))
        obj,x,y=max((5*a+4*b,a,b) for a in range(4) for b in range(4) if 2*a+3*b<=10)
        self.check("mip-solver",x,y,obj)
        x,y,l=sp.symbols("x y l",real=True)
        L=x**2+y**2+l*(x+2*y-10)
        sol=sp.solve([sp.diff(L,q) for q in [x,y,l]],[x,y,l])
        self.check("optimization-derivation",sol[x],sol[y],sol[l])
        t2=x*x+4*((25-3*x)/8)**2
        v,=sp.solve(sp.diff(t2,x),x)
        self.check("socp-solver",v,(25-3*v)/8,sp.sqrt(t2.subs(x,v)))
        qp=2*x**2+y**2-8*x-6*y
        unbounded=sp.solve([sp.diff(qp,a) for a in (x,y)],(x,y))
        a,b=min(unbounded[x],1),min(unbounded[y],4)
        self.check("osqp-solver",a,b,qp.subs({x:a,y:b}))
        self.check("math-formula-converter",*sp.Poly((3*x-2)*(x+4),x).all_coeffs())
        f=(2-x)**2+(1-2*x)**2+(4-3*x)**2
        b,=sp.solve(sp.diff(f,x),x)
        self.check("least-squares",b,f.subs(x,b))
        v=sp.Matrix([[2,-1],[2,0]])**3*sp.Matrix([2,1])
        self.check("algorithm-to-code",*v)
        A=sp.diag(1,3)
        normal=A.T*A+sp.eye(2)
        self.check("numerical-linear-algebra",*(normal.inv()*A.T*sp.Matrix([4,10])),normal.condition_number())
        rates=sp.Matrix([[1,2],[1,5]]).inv()*sp.Matrix([9,18])
        self.check("model-formulation",*rates,2*F(3,100)/3)

    @unittest.skipUnless(os.environ.get("VERYMATH_REPOS"),"set VERYMATH_REPOS")
    def test_fixed_revisions_and_document_sections(self):
        root=Path(os.environ["VERYMATH_REPOS"])
        docs=load_guides(root,1)
        for key,guide in docs.items():
            with self.subTest(skill=key):
                remainder=remove_version_section(guide.text)
                self.assertNotIn("## Skill Version Check",remainder)
                self.assertLess(len(remainder),len(guide.text))
                self.assertIn("description:",remainder)
        for key in ("agent-laboratory-workflow","rethlas-helper","archon-helper","danus-helper",
                    "danus-helper-dsh","solver-setup","lean-setup","matlab-runner"):
            for word in self.expected[key]:
                if type(word) is str:
                    self.assertIn(word,docs[key].text)
        requests=inputs(root)
        self.assertEqual(config(requests,{})["plan"],"f384c9540888550ea072398c0055a188b31cc07d76747b97ffe706f5fa14a52a")
        self.assertEqual(len(requests),52*len(ARMS))
