from fractions import Fraction
from itertools import permutations
from pathlib import Path
import os
import tempfile
import unittest

import sympy

from vmbench.agent_files import build_library
from vmbench.opencode_engine import native_paths
from vmbench.reference_targets import REFERENCE
from vmbench.agent_programs import plan
from vmbench.agentic import schedule
from vmbench.program_judge import arguments, expected
from vmbench.suite import ROOT, digest, read_suite


class AgentDesign(unittest.TestCase):
    def test_schedule(self):
        questions=read_suite()
        rows=list(schedule(questions))
        self.assertEqual(len(set(rows)),468)
        self.assertEqual(digest(rows),"485abbb8736c9068c1a06cb780937ea9d273c977bf905515e53c02c610acfa46")
        self.assertEqual(set(rows),{(k,mode) for k in questions for mode in ("none","native","named")})
        for offset in range(0,468,3):
            self.assertEqual(len({k for k,mode in rows[offset:offset+3]}),1)

    @unittest.skipUnless(os.environ.get("VERYMATH_REPOS"),"set VERYMATH_REPOS")
    def test_catalog(self):
        work=ROOT/".work"
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work) as folder:
            lib=build_library(Path(os.environ["VERYMATH_REPOS"]),Path(folder))
            self.assertEqual(len(list(lib.native.glob("*/SKILL.md"))),52)
            self.assertEqual(len(list(lib.native.rglob("SKILL.md"))),52)
            for key,ref in lib.registry.items():
                self.assertEqual((lib.native/key/"SKILL.md").read_bytes(),
                                 (lib.packages/ref["repo"]/ref["path"]).read_bytes())
            mounts=native_paths(Path(folder).resolve(),lib.registry,"packages")
            self.assertEqual({Path(p).name for p in mounts},set(lib.registry))
            for key,(script,_) in REFERENCE.items():
                package,=[Path(p) for p in mounts if Path(p).name==key]
                self.assertTrue((package/script).is_file())
                self.assertEqual((package/"SKILL.md").read_bytes(),(lib.native/key/"SKILL.md").read_bytes())

    def test_program_inputs(self):
        prompts,jobs,settings=plan()
        self.assertEqual(len(prompts),7)
        self.assertEqual(len(set(jobs)),21)
        self.assertEqual(settings["tasks"],"66c395b2abe60aeb7cf28aea7cb7fa98fb1be98f98c0d25d220b1109def165f0")
        self.assertEqual(settings["checks"],"8202e07afb101e73dda71eca7b32345ce95d881a9e88d3c8ed5a57640cdfce17")
        self.assertEqual(settings["expected"],"d57b5d42c8eabf7205087cce8f6558657684304c690301df8c6d7300011798e3")

    def test_numeric_and_graph_oracles(self):
        values=arguments()
        for p,q,b in values["research-primer"]:
            n=expected("research-primer",[p,q,b])
            self.assertLess(b*p**n,q**n)
            self.assertGreaterEqual(b*p**(n-1),q**(n-1))
        for p,q,d in values["certified-computation"]:
            l,u=expected("certified-computation",[p,q,d])
            self.assertLessEqual(l*l*q,p*10**(2*d))
            self.assertGreaterEqual(u*u*q,p*10**(2*d))
            self.assertEqual(u-l,int(l*l*q!=p*10**(2*d)))
        for n,edges in values["example-lab"]:
            pairs={frozenset(pair) for pair in edges}
            count=0
            for ordering in permutations(range(1,n)):
                if ordering[0]<ordering[-1]:
                    cycle=(0,*ordering,0)
                    if all(frozenset((i,j)) in pairs for i,j in zip(cycle,cycle[1:])):
                        count+=1
            self.assertEqual(expected("example-lab",[n,edges]),count)
        for c,u in values["research-compendium"]:
            answer=expected("research-compendium",[c,u])
            polynomial=lambda n:n*n+n+c
            composites=[n for n in range(u+1) if any(polynomial(n)%k==0
                        for k in range(2, int(polynomial(n)**0.5)+1))]
            if composites:
                n=composites[0]
                d=next(k for k in range(2,polynomial(n)) if polynomial(n)%k==0)
                self.assertEqual(answer,[n,polynomial(n),d,n])
            else:
                self.assertEqual(answer,[-1])

    def test_remaining_oracles(self):
        for rows, in arguments()["statistical-inference"]:
            summary=expected("statistical-inference",[rows])
            averages=[sympy.Rational(sum(g),len(g)) for g in rows]
            self.assertEqual(sympy.Rational(*summary[:2]),sum(averages)/len(averages))
            self.assertEqual(summary[2:],[sum(sympy.sign(t)==v for t in averages) for v in (-1,1,0)])
        for items, in arguments()["result-comparison"]:
            samples=[v for h,v in items for _ in range(h)]
            d,e,b,v=expected("result-comparison",[items])
            self.assertEqual((d,e),(abs(sum(samples)),sum(x*x for x in samples)))
            self.assertEqual(b,len(samples)*e)
            self.assertEqual(v,int(d*d>e))
        for rows, in arguments()["model-formulation"]:
            actual=expected("model-formulation",[rows])
            left=min(rows)
            right=max(rows)
            if left[0]==right[0]:
                self.assertEqual(actual,[int(left==right)])
            else:
                b=Fraction(right[1]-left[1],right[0]-left[0])
                a=left[1]-b*left[0]
                if a>0 and b>0 and all(a+b*x==y for x,y in rows):
                    self.assertEqual(actual,[2,a.numerator,a.denominator,b.numerator,b.denominator])
                else:
                    self.assertEqual(actual,[0])
