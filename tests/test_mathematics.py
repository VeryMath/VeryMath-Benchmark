from fractions import Fraction as Q
from itertools import combinations, permutations, product
from math import comb, factorial
from statistics import mean, median, pvariance
import unittest

import networkx as nx
import numpy as np
from scipy.stats import binomtest
import sympy as sp

from vmbench.grading import equal
from vmbench.suite import read_suite


def cycles(graph):
    first = min(graph)
    count = 0
    for path in permutations(set(graph) - {first}):
        if path[0] > path[-1]:
            continue
        circuit = (first, *path, first)
        count += all(graph.has_edge(a, b) for a, b in zip(circuit, circuit[1:]))
    return count


def orbit(start, advance):
    states = [start]
    for _ in range(20):
        nxt = advance(*states[-1])
        if nxt == start:
            return states
        states.append(nxt)
    raise ArithmeticError("No first return in the bounded check")


class Mathematics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {key:v for key,v in read_suite().items() if v.track == "math"}
        cls.seen = set()

    @classmethod
    def tearDownClass(cls):
        if cls.seen != cls.cases.keys():
            raise ValueError(f"Unchecked mathematics: {cls.cases.keys()-cls.seen}")

    def check(self, skill, apply, boundary, transfer):
        for part, values in zip(("apply","boundary","transfer"), (apply, boundary, transfer)):
            key = skill+"."+part
            self.seen.add(key)
            expected = self.cases[key].expected
            with self.subTest(case=key):
                self.assertEqual(len(values), len(expected))
                for actual, ref in zip(values, expected):
                    actual = actual if isinstance(actual, bool) else str(actual)
                    self.assertTrue(equal(actual, ref), f"{key}: computed {actual}, marked {ref}")

    def test_graphs(self):
        graphs = [nx.complete_bipartite_graph(3,4),
                  nx.compose(nx.complete_graph(4), nx.complete_graph([0,4,5,6])),
                  nx.hypercube_graph(3)]
        def features(g):
            return [len(g), g.number_of_edges(), len(list(nx.articulation_points(g))), cycles(g)]
        complete, joined = [features(g) for g in graphs[:2]]
        cube = graphs[2]
        self.check("example-lab", complete, [*joined[:3], joined[3] > 0],
                   [cube.number_of_edges(), nx.girth(cube), cycles(cube)])
        path = nx.path_graph(range(1,6))
        subset = {2,4}
        size = min(k for k in range(1,6) if any(
            nx.is_dominating_set(path, p) and not path.subgraph(p).size()
            for p in combinations(path,k)))
        triangle = nx.complete_graph(3)
        self.check("graph-theory-paper-reading", [not path.subgraph(subset).size(),
                   nx.is_dominating_set(path,subset),size],
                   [len(triangle[0]),len(triangle[0])+1,0 in triangle[0]], [10,triangle.size(),cycles(triangle)])
        g = nx.complete_bipartite_graph(4,5)
        initial = [g.size(),sum(nx.triangles(g).values())//3]
        g.add_edge(0,1)
        disjoint = nx.disjoint_union(triangle, triangle)
        path = nx.path_graph(range(1,8))
        covering = {2,4,6}
        cover = all({a,b} & covering for a,b in path.edges)
        self.check("graph-theory-researcher", [*initial,sum(nx.triangles(g).values())//3],
                   [all(d==2 for _,d in disjoint.degree),bool(cycles(disjoint)),nx.is_connected(disjoint)],
                   [len(covering),len(nx.max_weight_matching(path,maxcardinality=True)),cover])
        graph = nx.cycle_graph(4)
        graph.add_edge(0,2)
        ring = nx.cycle_graph(6)
        self.check("invariant-computation", [len(graph)-graph.size(),nx.number_connected_components(graph),
                   len(nx.cycle_basis(graph))], [4-6+4,4-6+4-1,1==0],
                   [nx.degree_histogram(ring)==nx.degree_histogram(disjoint),nx.number_connected_components(ring),
                    nx.number_connected_components(disjoint),nx.is_isomorphic(ring,disjoint)])

    def test_discovery(self):
        witnesses = [(len(g),g.size()) for g in nx.graph_atlas_g()
                     if 3<=len(g)<=4 and g.size()>=len(g) and nx.is_connected(g) and cycles(g)==0]
        paw = nx.complete_graph(3)
        paw.add_edge(2,3)
        n,p = next((k,k*k+k+11) for k in range(2,11) if not sp.isprime(k*k+k+11))
        t = sp.Symbol("t",positive=True, integer=True)
        harmonic = sp.Sum(1/t,(t,1,sp.oo))
        self.check("discover-math-problems", [*min(witnesses),cycles(paw)==0 and paw.size()>=len(paw)],
                   [n,p,min(sp.factorint(p))], [sp.limit(1/t,t,sp.oo),bool(harmonic.is_convergent()),
                   not bool(harmonic.is_convergent()),bool(sp.Sum(1/t**2,(t,1,sp.oo)).is_convergent())])
        a = sp.Matrix([[2,3],[3,2]])
        v = sp.Matrix([1,-1])
        q = v.dot(a*v)
        path = nx.path_graph(4)
        states = orbit((1,1),lambda x,y:(-y,x-y))
        self.check("counterexample-search", [a.det(),q,bool(a.is_symmetric() and q < 0)],
                   [nx.is_connected(path),path.size()>=4,path.size()>=4 and not cycles(path)],
                   [*states[1],len(states),len(states)>1])

    def test_model_and_inference(self):
        a = sp.Matrix([[1,1],[1,4]])
        b = sp.Matrix([[1,2],[1,2]])
        inverse = sp.Matrix([[1,1],[1,sp.Rational(101,100)]]).inv()
        bounds = [sum(abs(v) for v in inverse.row(i))/50 for i in range(2)]
        self.check("model-formulation", [a.rank(),*a.inv()*sp.Matrix([5,11])],
                   [b.rank(), b.rank()==2, b.col_join(sp.Matrix([[1,0]])).rank()==2], bounds)
        differences = [y-x for x,y in zip([20,27,45,28,24,54],[14,22,47,35,24,30])]
        p = binomtest(5,5).pvalue
        variance = pvariance(list(map(Q,range(1,7))))
        self.check("statistical-inference", [median(differences),sum(d!=0 for d in differences),
                   mean(differences[:-1]),False], [5,p,bool(p<0.05)],[3,variance/3,sp.sqrt(12//3)])
        f = lambda x:x**3-x-2
        l,r = Q(3,2),Q(8,5)
        roots = [-sp.sqrt(5),sp.sqrt(5)]
        x = sp.Symbol("x")
        cubic = (x-1)**3
        mult = sp.roots(cubic,x)
        self.check("certified-computation", [f(l),f(r),3*l*l-1,(r-l)/2],
                   [((-3)**2-5)*((-2)**2-5)<0,-2>=2,sum(1 for v in roots if 2<=v<=3)],
                   [sp.diff(cubic,x).subs(x,1),False,len(mult),mult[1]])

    def test_numerical(self):
        x,y=6,2
        trajectory=[]
        for _ in range(2):
            x=Q(x+y,2)
            y-=x
            trajectory.append((x,y))
        def stop(strict):
            v=8
            for j in range(1,20):
                v/=2
                if v<1 or (not strict and v==1):
                    return j,v
        threshold=Q(2,4)
        prox=lambda v:max(v-Q(1,4)*(v-5)-threshold,0)
        self.check("algorithm-to-code", [trajectory[0][1],*trajectory[1]],
                   [*stop(True),stop(True)[1]==stop(False)[1]],[threshold,prox(1),prox(prox(1))])
        A=np.diag([1,0.0001])
        v=np.array([1,0.0002])
        sol=np.linalg.solve(A,v)
        s=np.array([5,0.05,0.005,0])
        M=np.array([[1,2],[2,4]])
        self.check("numerical-linear-algebra", [np.linalg.cond(A),sol[1],np.linalg.norm(A@sol-v)],
                   [s[0]*0.01,sum(s>s[0]*0.01),np.count_nonzero(s)],
                   [*np.linalg.pinv(M)@np.array([3,6]),np.linalg.matrix_rank(M)])
        difference=sp.Matrix([[2,-1,0],[-1,2,-1],[0,-1,2]])
        u=difference.inv()*sp.Matrix([sp.Rational(2,16)]*3)
        err=max(abs(u[i-1]-sp.Rational(i*(4-i),16)) for i in range(1,4))
        e1,e2=[4*h*h+h for h in (Q(1,4),Q(1,8))]
        amp=1-4*(2*Q(1,200)/Q(1,10)**2)
        self.check("pde-solver", [u[0],u[1],err],[e1,e2,e1/e2,False],[Q(1,10)**2/4,amp,abs(amp)<=1])
        X=sp.Matrix([[1,0],[1,1],[1,2]])
        Y=sp.Matrix([1,2,6])
        coefficients=(X.T*X).inv()*X.T*Y
        residual=X*coefficients-Y
        rank=sp.Matrix([[1,2],[1,2]]).rank()
        beta=Q(1+3*5,4)
        cap=min(3,beta)
        self.check("least-squares", [*coefficients,residual.dot(residual)],[rank,mean([3,7]),rank==2],
                   [beta,cap,(1-cap)**2+3*(5-cap)**2])

    def test_optimization(self):
        costs=[[6,2,9],[3,7,5],[4,8,1]]
        best,perm=min((sum(costs[i][j] for i,j in enumerate(p)),p) for p in permutations(range(3)))
        sets=[{1,2,4},{2,3,5},{4,5}]
        covered,bits=max((len(set().union(*(s for s,b in zip(sets,v) if b))),v)
                         for v in product([False,True],repeat=3) if sum(a*b for a,b in zip([3,4,2],v))<=5)
        self.check("optskills",[*(v+1 for v in perm),best],[5<=4,5-4,False],[*bits,covered])
        x,y,t=sp.symbols("x y t",real=True)
        cost=((x-3)**2+(y-1)**2)/2
        lag=cost+t*(x+y-2)
        solution=sp.solve([sp.diff(lag,v) for v in [x,y,t]],[x,y,t])
        prox=lambda v:sp.sign(v)*max(abs(v)-Q(3,2),0)
        self.check("optimization-derivation", [solution[x],solution[y],solution[t],cost.subs(solution)],
                   [0,False,bool(sp.solve((1+2*t*x).subs(x,0),t))],[prox(v) for v in (-4,1,Q(3,2))])
        h=sp.solve(1-2*t+1-10*t,t)[0]
        states=orbit((2,1),lambda a,b:(b,-a))
        self.check("convergence-analysis",[Q(2,6),abs(1-6*Q(2,6))<1,abs(1-6*Q(1,8))],
                   [len(states),len({a*a+b*b for a,b in states})>1,len(states)==1],
                   [h,abs(1-2*h),abs(1-10*Q(1,5))<1])
        best,v=max((8*a+7*b+6*c,(a,b,c)) for a,b,c in product([0,1],repeat=3) if 5*a+4*b+3*c<=7)
        opt=max(a+b for a,b in product([0,1],repeat=2) if 2*a+2*b<=3)
        self.check("mip-solver", [*v,best],[2+2*0.5<=3,0.5 in (0,1),opt],[83-79,Q(83-79,83),83==79])
        norm=sp.sqrt(3**2+4**2)
        minimizer=sp.solve(sp.diff(x*x+(6-x)**2,x),x)[0]
        self.check("socp-solver",[max(norm,2),norm-4],[3**2+4**2<=25,bool(norm<=-5),norm+5],
                   [minimizer,6-minimizer,minimizer**2+(6-minimizer)**2])
        QP=x*x+2*y*y-6*x-4*y
        free=sp.solve([sp.diff(QP,a) for a in (x,y)],[x,y])
        u,v=min(2,free[x]),min(3,free[y])
        self.check("osqp-solver",[u,v,QP.subs({x:u,y:v})],[1-1,1-3,1-3<0],
                   [abs(2-4+2),abs(2*(1-1)),1-4])
        A=sp.Matrix([[1,1],[0,0],[0,0]])
        unit=sp.Matrix([sp.Rational(3,5),sp.Rational(4,5)])
        grad=sp.Matrix([5,0])
        P=sp.eye(2)-unit*unit.T
        self.check("cdopt-solver", [sp.diag(1,0).multiply(sp.Matrix([0,8])).norm(),4<=1,1],
                   [all(A.col(i).norm()==1 for i in range(2)),A.T*A==sp.eye(2),(A.T*A-sp.eye(2)).norm()**2],
                   [unit.dot(grad),*P*grad])

    def test_analysis_and_symbolics(self):
        x=sp.Symbol("x",real=True)
        n=next(n for n in range(1,25) if Q(2,3)**n<Q(1,8))
        self.check("research-primer",[n,False],[1,False,False],[Q(1,2),0,False])
        self.check("result-comparison",[Q(9,3),sp.sqrt(9*sp.Rational(1,9)),sp.sqrt(9)],
                   [2*3-3*2,2*9+3*4,False],[sp.sqrt(sp.Rational(1,4)),Q(1,4),Q(6,4)])
        f=(2*x-3)**2
        self.check("math-formula-converter", [*sp.Poly(f,x).all_coeffs(),f.subs(x,2)],
                   [sp.solve(x-3,x)[0],sp.cancel((x**2-9)/(x-3))==x+3,False],[-3**2+2*3,(-3)**2+2*3,False])
        q,r=sp.div(x**3-8,x-2)
        poly=sp.Poly((1+x+x*x)**4,x)
        self.check("sagemath-skill", [sp.partition(6),sum(comb(5,i) for i in range(6)),6//2],
                   [sp.degree(q,x),r,False],[poly.nth(3),poly.nth(4),poly.eval(1)])
