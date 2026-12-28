from fractions import Fraction
from itertools import product
import math
import unittest

import numpy as np

from vmbench.research_oracles import CHECKS, oracle


class IndependentProofExamples(unittest.TestCase):
    def test_grouped_and_alternating_miss_an_unstable_word(self):
        b=Fraction(7,10)
        factors={"A":Fraction(27,20),"B":Fraction(3,10)}
        for word,numerator in [("AAABBB",7463261),("AABABB",9963731),("ABABAB",3820601)]:
            v=np.eye(2,dtype=int)
            for ch in word:
                v=np.array([[factors[ch],-b],[1,0]])@v
            self.assertEqual(v.trace(),Fraction(numerator,8000000))
            self.assertEqual(abs(v.trace())>1+b**6,word=="AABABB")

    def test_period_two_momentum(self):
        for h,v in product([.05,.25,.5,1,1.4],[.1,.5,.9]):
            u,w=1+v-h,1+v-3*h
            grouped=u*u*w*w-v*(u+w)**2+2*v*v
            alternating=(u*w-2*v)**2-2*v*v
            self.assertAlmostEqual(alternating-grouped,v*(u-w)**2)
            def radius(s):
                return v*v if abs(s)<=2*v*v else (abs(s)+math.sqrt(s*s-4*v**4))/2
            r,t=radius(grouped),radius(alternating)
            self.assertTrue(np.allclose(oracle("momentum",[2,1,3,h,v]),
                [min(r,t),max(r,t),4*(r>1+1e-8)+2*(t>1+1e-8)]))

    def test_shuffle_reversal(self):
        for h in [.05,.6,1,1.3,1.95]:
            q=1-h
            rr,iid,shift=oracle("reshuffle",[1,1,1,1,h])
            self.assertAlmostEqual(rr,shift)
            self.assertAlmostEqual(rr/iid,(1-q)**2/(1+q*q))

    def test_ladder_infinite_family(self):
        for n in range(6,61,6):
            self.assertEqual(oracle("rungs",[n,2]),[n,2*n//3])

    def test_resistance_equality_counts(self):
        for n in range(3,19):
            for k in range(2,n):
                a,b,lo,hi=oracle("resistance",[n,k])
                self.assertEqual(lo,n)
                self.assertEqual(hi,n//math.gcd(n,k))
                self.assertEqual(a==b,k==n-1)

    def test_first_arrivals(self):
        for r,s,p in product(range(1,5),range(1,5),[.2,.5,.8]):
            w="0"*r+"1"*s
            x,y=(1-p)**(r-1),(1-p)**(s-1)
            prob,mean=oracle("patterns",[w,p])
            self.assertAlmostEqual(prob,.5+(x-y)/(2*(2-x-y+x*y)),places=8)
            self.assertAlmostEqual(prob+oracle("patterns",[w[::-1],p])[0],1.,places=8)
            self.assertGreaterEqual(mean,len(w))

    def test_heat_location(self):
        for n,theta,sigma in product((5,9,18),(.5,.7,.9),(0,.1,.5,2,6)):
            for j in range(1,n+1):
                t,i=oracle("heat",[n,j,sigma,theta])
                self.assertGreater(t,0)
                self.assertIn(i,(1,j,n))
                if sigma>=2:
                    self.assertEqual(i,j)

    def test_quadrature_saturation(self):
        self.assertAlmostEqual(oracle("quadrature",[0,0])[0],1/(4*math.sqrt(2)))
        for a,c in CHECKS["quadrature"]:
            if a>=.25:
                self.assertEqual(oracle("quadrature",[a,c])[0],.5)

    def test_exact_ties(self):
        for m in range(1,180):
            self.assertEqual(oracle("seats",[1,m,m])[:3],[m//3,0,0])
        for x,y in [([1,4,4],[1,0,0,3]),([4,1,4],[0,0,0,-1]),([4,4,1],[0,0,1,5])]:
            self.assertEqual(oracle("seats",x),y)
