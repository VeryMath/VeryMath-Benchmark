import math
from decimal import Decimal
import unittest

import networkx as nx

from vmbench.suite import read_suite


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=read_suite()

    def check(self,key,expected):
        self.assertEqual(self.cases[key].expected,expected)

    def test_dependencies(self):
        graph=nx.DiGraph([("A","B"),("B","D"),("C","D")])
        self.check("math-paper-reading.apply",[graph.in_degree("D"),
                   len(nx.ancestors(graph,"D")-set(graph.predecessors("D"))),len(nx.descendants(graph,"A"))])
        graph=nx.DiGraph([("B","A"),("A","B"),("B","C")])
        graph.add_node("D")
        cycle,=nx.simple_cycles(graph)
        self.check("math-paper-reading.transfer",[nx.is_directed_acyclic_graph(graph),len(cycle),
                   len(nx.descendants(graph,"A")-set(cycle))])
        graph=nx.DiGraph([("B","A"),("C","B"),("A","C"),("A","D"),("E","D")])
        cycle,=nx.simple_cycles(graph)
        self.check("proof-blueprint-review.boundary",[len(cycle),len(nx.descendants(graph,"A")|{"A"}),
                   nx.is_directed_acyclic_graph(graph.subgraph(nx.ancestors(graph,"D")|{"D"}))])

    def test_review_and_budget(self):
        original=set(range(1,9))
        a,b={1,2,4,6},{1,3,4,5,6,7}
        self.check("skill-evolution.apply",[len(b-a),len(a-b),100*(len(b)-len(a))/len(original)])
        correct=18-3
        self.check("skill-evolution.boundary",[correct,100*(correct-16)/20,18-correct])
        self.check("research-evaluation.boundary",[9/12*100,12-9,9/12==0.9])
        self.check("research-evaluation.transfer",[26-20,24-20,40-(24+26-20),24<=20])
        self.check("experiment-design.apply",[12*3*4,12])
        self.check("experiment-design.transfer",[4-9-10+12,False])
        self.check("experiment-design.boundary",[12+48<=60,9+48+5<=60,60-9-5])
        candidates={i:v for i,v in enumerate([12,9,None,11,8,10,7][:6],1) if v is not None and i!=5}
        best=min(candidates,key=candidates.get)
        self.check("openevolve-experiment-workflow.apply",[best,candidates[best],len(candidates)])
        self.check("openevolve-experiment-workflow.boundary",[8+32<=40,12+30<=40,12+30-40])

    def test_precision_and_coverage(self):
        values=[(0.08,0.11),(0.10,0.09),(0.09,0.09)]
        passed=[i for i,row in enumerate(values,10) if max(row)<0.1]
        self.check("scientific-computing-reproduction.apply",[min(passed),len(passed),11 in passed])
        tolerance=Decimal("0.01")+Decimal("0.002")*20
        error=abs(Decimal("20.06")-20)
        self.check("scientific-computing-reproduction.boundary",[float(tolerance),float(error),error<=tolerance])
        allowed=Decimal("0.01")+Decimal("0.02")*5
        self.check("research-compendium.transfer",[float(allowed),abs(Decimal("-4.89")+5)<=allowed,
                   Decimal("0.011")<=Decimal("0.01")])
        ranges=[set(range(a,b+1)) for a,b in ((1,800),(790,1500),(1502,2400))]
        union=set.union(*ranges)
        missing,=set(range(1,2401))-union
        self.check("after-ocr.transfer",[sum(map(len,ranges))-len(union),missing,len(union)])
        self.check("after-ocr.apply",[0,sum(k*k for k in range(1,5)),1])

    def test_writing(self):
        self.check("paper-writing.apply",[100*17/25,25-17,17/25>=0.8])
        self.check("paper-writing.transfer",[math.sqrt(16)**2,4==math.sqrt(16)**2])
        slides=(18-2-4)*60//90
        self.check("math-beamer.apply",[slides,slides-3])
        width=(900-30*2-15*2)/3
        self.check("research-poster.apply",[width,width*2+15])
        self.check("research-poster.transfer",[3+2+4-(2+2+3),False])
        self.check("research-compendium.apply",[sum(math.comb(7-i,i) for i in range(4)),
                   sum(math.comb(8-i,i) for i in range(5)),False])
        required,seen=set("ABCD"),set("ABBD")
        missing,=required-seen
        self.check("rebuttal-writing.transfer",[len(seen),missing,len((required-seen)|{"D"})])
