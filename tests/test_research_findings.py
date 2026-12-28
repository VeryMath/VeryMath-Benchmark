from fractions import Fraction as F
from itertools import combinations
import unittest

import networkx as nx
import numpy as np

from vmbench.research_oracles import oracle


class ReviewCounterexamples(unittest.TestCase):
    def test_double_root_is_not_strict(self):
        a,b,eta,beta=F(1,2),F(3,2),F(1),F(1,2)
        def M(h):
            return np.array([[1+beta-eta*h,-beta],[F(1),F(0)]])
        A,B=M(a),M(b)
        t1,t2=(A@A@B@B).trace(),(A@B@A@B).trace()
        self.assertEqual((t1,t2),(0,F(1,2)))
        self.assertEqual(t2,2*beta**2)
        self.assertTrue(t1+t2>0)
        self.assertLess(t1**2,4*beta**4)
        # 两个共轭根或两个重合实根的模均为行列式的平方根。
        self.assertEqual(beta**2,F(1,4))
        np.testing.assert_allclose(oracle("momentum",[2,.5,1.5,1,.5]),[.25,.25,0],atol=1e-8)

    def test_reshuffled_mean(self):
        def zero(x):
            return x/2
        def one(x):
            return x-(x-1)
        for start in (F(-1),F(0),F(1),F(3)):
            mean=(zero(one(start))+one(zero(start)))/2
            self.assertEqual(mean,F(3,4))
            self.assertEqual(mean-F(2,3),F(1,12))
        rr,iid,rot=oracle("reshuffle",[1,6,7.5,.5,.26])
        self.assertAlmostEqual(rr,rot)
        self.assertLess(rr,iid)

    def test_closed_and_open_neighbourhoods(self):
        n=8
        graph=nx.disjoint_union(nx.cycle_graph(n),nx.cycle_graph(n))
        graph.add_edges_from((i,i+n) for i in range(n))
        def count(size):
            sets=[set(graph[v]) for v in graph]
            return sum(all(adj.intersection(S) for adj in sets) for S in combinations(graph,size))
        self.assertEqual([count(k) for k in (4,5,6)],[0,0,64])
        graph.remove_edges_from((i,i+n) for i in range(0,n,2))
        self.assertEqual([count(k) for k in (6,7,8)],[0,0,289])
        self.assertEqual(oracle("rungs",[8,2]),[8,6])

    def test_same_gaps_different_order(self):
        def circuit(n,S):
            graph=nx.cycle_graph(n)
            graph.add_edges_from((v,n+i) for i,v in enumerate(S))
            lap=nx.laplacian_matrix(graph).toarray()
            return len(graph)*sum(1/np.linalg.eigvalsh(lap)[1:])
        first=[0,2,4,7]
        second=[0,2,5,7]
        self.assertEqual(sorted(np.diff(first+[10])),sorted(np.diff(second+[10])))
        self.assertAlmostEqual(circuit(10,first),212.8)
        self.assertAlmostEqual(circuit(10,second),212.9)
        self.assertLess(circuit(6,[0,2,3,4]),circuit(6,[0,1,3,4]))

    def test_markov_window_and_stopping_time(self):
        self.assertAlmostEqual(oracle("patterns",["01",.2])[1],6.)
        self.assertAlmostEqual(oracle("patterns",["0011",.5])[0],.5)
        self.assertAlmostEqual(oracle("patterns",["00011",.5])[0],9/22)
        a,b,c,d=(oracle("patterns",["00111",p])[0] for p in (.3,.4,.5,.75))
        self.assertTrue(a>c>d)
        self.assertTrue(a<b and b>c)

    def test_heat_right_control(self):
        left=oracle("heat",[8,2,.05,.5])
        right=oracle("heat",[8,7,.05,.5])
        self.assertAlmostEqual(left[0],right[0])
        self.assertEqual((left[1],right[1]),(1,8))
        self.assertEqual(oracle("heat",[8,7,2,.5])[1],7)
        I=np.eye(8)
        A=2*I-np.eye(8,k=1)-np.eye(8,k=-1)
        A[6,6]+=.05
        B=np.linalg.solve(I+2*A,I-2*A)
        self.assertLess(np.linalg.norm(B,2),1)
        self.assertLess(B.min(),0)

    def test_quadrature_range(self):
        base=oracle("quadrature",[0,0])
        self.assertAlmostEqual(base[0],2**.5/8)
        self.assertAlmostEqual(oracle("quadrature",[.38,5])[0],.5)
        self.assertLess(oracle("quadrature",[.1,8])[0],oracle("quadrature",[.1,0])[0])
        self.assertGreater(oracle("quadrature",[.2,8])[0],oracle("quadrature",[.2,0])[0])

    def test_weight_order_and_counts(self):
        self.assertEqual(oracle("seats",[1,4,4]),[1,0,0,3])
        self.assertEqual(oracle("seats",[4,1,4]),[0,0,0,-1])
        self.assertEqual(oracle("seats",[4,4,1]),[0,0,1,5])
        self.assertEqual(oracle("seats",[5,913,329]),[81,0,0,92])
        self.assertEqual(oracle("seats",[1,6,6]),[2,0,0,5])
