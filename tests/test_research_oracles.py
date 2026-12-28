from fractions import Fraction
from itertools import combinations, product
import math
import unittest

import networkx as nx
import numpy as np

from vmbench.research_oracles import CHECKS, PROJECTS, matches, oracle, reference_answers
from vmbench.research_runtime import ARMS, INDEX, REPEATS, schedule, structure
from vmbench.suite import ROOT, load_json


class IndependentResearchChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.answers=reference_answers()

    def test_design(self):
        books=load_json(INDEX)["papers"]
        self.assertEqual(list(books),load_json(ROOT/"research/arxiv.json"))
        self.assertEqual((len(books),sum(v["pages"] for v in books.values())),(36,799))
        self.assertEqual(len({v["pdf_sha256"] for v in books.values()}),36)
        jobs=list(schedule(PROJECTS))
        self.assertEqual(len(jobs),16)
        self.assertEqual({j for g in jobs for j in g},set(product(PROJECTS,range(1,REPEATS+1),ARMS)))
        for one,two in jobs:
            self.assertEqual(one[:2],two[:2])
            self.assertNotEqual(one[2],two[2])
        for key in PROJECTS:
            self.assertEqual(set(ARMS),{g[0][2] for g in jobs if g[0][0]==key})
        self.assertEqual(structure()["steps"],40)

    def test_seats(self):
        for w in CHECKS["seats"]:
            n=sum(w)
            moves=[]
            for t in range(n+1):
                quota=[Fraction(t*a,n) for a in w]
                allocation=list(map(int,quota))
                for _ in range(t-sum(allocation)):
                    i=max(range(3),key=lambda j:quota[j]-allocation[j])
                    allocation[i]+=1
                moves.append(allocation)
            losses=[(t,i) for t in range(n) for i in range(3) if moves[t][i]>moves[t+1][i]]
            self.assertEqual(oracle("seats",w),[sum(k==i for t,k in losses) for i in range(3)]+
                             [min((t for t,i in losses),default=-1)])

    def test_momentum(self):
        for x in CHECKS["momentum"]:
            m,a,b,h,v=x
            rates=[]
            for indices in combinations(range(2*m),m):
                t,u,w,y=1.,0.,0.,1.
                for i in range(2*m):
                    z=1+v-h*(a if i in indices else b)
                    t,u,w,y=z*t-v*w,z*u-v*y,t,u
                trace=abs(t+y)
                d=v**(2*m)
                rates.append(math.sqrt(d) if trace**2<=4*d else (trace+math.sqrt(trace**2-4*d))/2)
            ans=[min(rates),max(rates),sum(r>1+1e-8 for r in rates)]
            self.assertTrue(matches("momentum",ans,oracle("momentum",x)))

    def test_shuffle(self):
        for x in CHECKS["reshuffle"]:
            r,s,a,b,h=x
            n=r+s
            star=s*b/(r*a+s*b)
            # 直接在一阶、二阶矩上应用仿射转移。
            def step(slope,offset):
                return np.array([[1,0,0],[offset,slope,0],[offset**2,2*offset*slope,slope**2]])
            m=[step(1-h*a,0),step(1-h*b,h*b)]
            def error(M):
                u,v=np.linalg.solve(np.eye(2)-M[1:,1:],M[1:,0])
                return v-2*star*u+star**2
            def average(words):
                matrices=[np.linalg.multi_dot([m[int(i)] for i in word]) for word in words]
                return error(np.mean(matrices,axis=0))
            rot=[0]*r+[1]*s
            compare=[average([[j in loc for j in range(n)] for loc in combinations(range(n),s)]),
                     error((r*m[0]+s*m[1])/n),average([rot[k:]+rot[:k] for k in range(n)])]
            np.testing.assert_allclose(oracle("reshuffle",x),compare,atol=1e-11)

    def test_ladders(self):
        for x in CHECKS["rungs"]:
            n,k=x
            def cover(period):
                def valid(a,b,c,i):
                    flip=(b>>1)|((b&1)<<1) if not period or i%period else 0
                    return a|flip|c==3
                best=2*n
                masks=range(4)
                for x0,x1 in product(masks,repeat=2):
                    dp={(x0,x1):x0.bit_count()+x1.bit_count()}
                    for j in range(2,n):
                        nxt={}
                        for (a,b),cost in dp.items():
                            for c in masks:
                                if valid(a,b,c,j-1):
                                    nxt[b,c]=min(nxt.get((b,c),2*n),cost+c.bit_count())
                        dp=nxt
                    for (a,b),cost in dp.items():
                        if valid(a,b,x0,n-1) and valid(b,x0,x1,0):
                            best=min(best,cost)
                return best
            self.assertEqual(oracle("rungs",x),[cover(k),cover(0)])
            if n<=6:
                for period,goal in zip([k,0],oracle("rungs",x)):
                    graph=nx.disjoint_union(nx.cycle_graph(n),nx.cycle_graph(n))
                    graph.add_edges_from((i,i+n) for i in range(n) if not period or i%period)
                    best=next(t for t in range(2*n+1) if any(
                        all(set(graph[v]).intersection(chosen) for v in graph) for chosen in combinations(graph,t)))
                    self.assertEqual(best,goal)

    def test_resistances(self):
        for x in CHECKS["resistance"]:
            n,k=x
            def by_eigenvalues(locations):
                graph=nx.cycle_graph(n)
                graph.add_edges_from((v,n+t) for t,v in enumerate(locations))
                ev=np.linalg.eigvalsh(nx.laplacian_matrix(graph).toarray())
                return (n+k)*sum(1/ev[1:])
            lo,hi,c,d=oracle("resistance",x)
            self.assertAlmostEqual(by_eigenvalues(range(k)),lo,places=7)
            self.assertAlmostEqual(by_eigenvalues([i*n//k for i in range(k)]),hi,places=7)
            if n<=9:
                values=[by_eigenvalues(loc) for loc in combinations(range(n),k)]
                self.assertAlmostEqual(min(values),lo)
                self.assertAlmostEqual(max(values),hi)
                self.assertEqual(sum(abs(v-lo)<1e-7 for v in values),c)
                self.assertEqual(sum(abs(v-hi)<1e-7 for v in values),d)

    def test_patterns(self):
        for x in CHECKS["patterns"]:
            w,p=x
            end=[w,w[::-1]]
            states=sorted({"0","1",""}|{t[:i] for t in end for i in range(len(t))},key=len)
            M=np.eye(len(states))
            rhs=np.zeros((len(states),2))
            rhs[:,1]=1
            for i,s in enumerate(states):
                for bit in "01":
                    weight=.5 if not s else p if bit!=s[-1] else 1-p
                    seq=s+bit
                    if seq==w:
                        rhs[i,0]+=weight
                    elif seq!=w[::-1]:
                        M[i,states.index(max((z for z in states if seq.endswith(z)),key=len))]-=weight
            np.testing.assert_allclose(oracle("patterns",x),np.linalg.solve(M,rhs)[0],rtol=1e-8,atol=1e-10)

    def test_heat(self):
        for x in CHECKS["heat"]:
            n,j,s,theta=x
            t,i=oracle("heat",x)
            eye=np.eye(n)
            A=2*eye-np.eye(n,k=1)-np.eye(n,k=-1)
            A[j-1,j-1]+=s
            B=lambda u:np.linalg.solve(eye+theta*u*A,eye-(1-theta)*u*A)
            self.assertGreaterEqual(B(.999*t).min(),-1e-10)
            self.assertLess(B(1.001*t).min(),-1e-6)
            self.assertLess(abs(B(t)[i-1,i-1]),1e-10)
            self.assertEqual(i,1+np.flatnonzero(np.abs(np.diag(B(t)))<=1e-8)[0])

    def test_quadrature(self):
        grid=(np.arange(100000)+.5)/100000
        for x in CHECKS["quadrature"]:
            a,c=x
            w,best,third=oracle("quadrature",x)
            def approx(v):
                err=(1-grid)**2/2
                for point,weight in ((a,v),(.5,1-2*v),(1-a,v)):
                    err-=weight*np.maximum(0,point-grid)
                return np.mean(abs(err)*(1+c*abs(2*grid-1)))
            self.assertAlmostEqual(best,approx(w),places=8)
            self.assertAlmostEqual(third,approx(1/3),places=8)
            for other in (max(0,w-.0002),min(.5,w+.0002)):
                self.assertLessEqual(approx(w),approx(other)+1e-10)
