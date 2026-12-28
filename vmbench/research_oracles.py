from functools import lru_cache
from itertools import combinations
import math

import numpy as np
from scipy.linalg import eigh_tridiagonal
from scipy.optimize import Bounds, LinearConstraint, brentq, milp
from scipy.sparse import csr_matrix, eye
from scipy.sparse.linalg import spsolve

from .suite import ROOT, load_json


PROJECTS=load_json(ROOT/"research/projects.json")
CHECKS=load_json(ROOT/"research/checks.json")


def valid_input(name,x):
    if not isinstance(x,list) or len(x)!=len(PROJECTS[name]["examples"][0]):
        return False
    numeric=x[1:] if name=="patterns" else x
    if not all(type(v) in (int,float) and math.isfinite(v) for v in numeric):
        return False
    def ints(*items):
        return all(type(i) is int for i in items)
    if name=="momentum":
        m,a,b,h,v=x
        return ints(m) and 2<=m<=6 and 0<a<b<=8 and 0<h<=1.5 and .05<=v<=.95
    if name=="reshuffle":
        r,s,a,b,h=x
        return (ints(r,s) and 1<=min(r,s)<=max(r,s)<=6 and .5<=min(a,b)<=max(a,b)<=8
                and .05-1e-13<=h*max(a,b)<=1.95+1e-13)
    if name=="rungs":
        n,k=x
        return ints(n,k) and 3<=n<=60 and 2<=k<=5
    if name=="resistance":
        n,k=x
        return ints(n,k) and 3<=n<=18 and 2<=k<n
    if name=="patterns":
        w,p=x
        return (type(w) is str and 2<=len(w)<=10 and set(w)==set("01")
                and w!=w[::-1] and .2<=p<=.8)
    if name=="heat":
        n,j,sigma,theta=x
        return ints(n,j) and 3<=n<=35 and 1<=j<=n and 0<=sigma<=12 and .5<=theta<=.9
    if name=="quadrature":
        a,c=x
        return 0<=a<=.45 and 0<=c<=8
    if name=="seats":
        return ints(*x) and min(x)>0 and sum(x)<=2000
    raise ValueError("Unknown problem")


def momentum(m,a,b,h,v):
    matrices=[np.array([[1+v-h*t,-v],[1.,0.]]) for t in (a,b)]
    radii=[]
    for idx in combinations(range(2*m),m):
        product=np.eye(2)
        for i in range(2*m):
            product=matrices[int(i in idx)]@product
        radii.append(float(max(abs(np.linalg.eigvals(product)))))
    return [min(radii),max(radii),sum(r>1+1e-8 for r in radii)]


def reshuffle(r,s,a,b,h):
    n=r+s
    target=s*b/(r*a+s*b)
    da,db=1-h*a,1-h*b
    slope=da**r*db**s
    def error(words):
        offsets=[]
        for word in words:
            y=0.
            for flag in word:
                y=db*y+h*b if flag else da*y
            offsets.append(y)
        mean=math.fsum(offsets)/len(offsets)
        variance=math.fsum((y-mean)**2 for y in offsets)/len(offsets)
        return variance/(1-slope**2)+(mean/(1-slope)-target)**2
    cycle=[0]*r+[1]*s
    direct=error([[j in loc for j in range(n)] for loc in combinations(range(n),s)])
    iid=(r*(h*a*target)**2+s*(h*b*(1-target))**2)/(n-r*da**2-s*db**2)
    return [direct,iid,error([cycle[i:]+cycle[:i] for i in range(n)])]


@lru_cache(maxsize=None)
def total_domination(n,k):
    adj=np.zeros((2*n,2*n),dtype=int)
    for i in range(2*n):
        j=(i//n)*n+(i+1)%n
        adj[i,j]=adj[j,i]=1
        if i<n and (k==0 or i%k):
            adj[i,i+n]=adj[i+n,i]=1
    # 用独立的整数规划认证最优值，包括约束和最优界。
    answer=milp(np.ones(2*n),integrality=np.ones(2*n),bounds=Bounds(0,1),
                constraints=LinearConstraint(adj,1,np.inf),options={"mip_rel_gap":0.0,"time_limit":45})
    if not answer.success or answer.mip_gap>1e-10 or np.min(adj@np.rint(answer.x))<1:
        raise ValueError("Total domination not certified")
    return int(round(answer.fun))


def rungs(n,k):
    return [total_domination(n,k),total_domination(n,0)]


def resistance(n,k):
    # 乘以环长 n 后全程使用整数，对标号子集计数。
    dist=[[abs(i-j)*(n-abs(i-j)) for i in range(n)] for j in range(n)]
    common=sum(map(sum,dist))//2+k*(n*n+sum(dist[0]))+n*k*(k-1)
    scores=[sum(dist[i][j] for i,j in combinations(chosen,2)) for chosen in combinations(range(n),k)]
    lo,hi=min(scores),max(scores)
    return [(common+lo)/n,(common+hi)/n,scores.count(lo),scores.count(hi)]


def patterns(word,p):
    # 保留完整的末 L−1 位，直接建立瞬态转移矩阵。
    width=len(word)-1
    size=2**width
    left,right=int(word,2),int(word[::-1],2)
    row,col,val=[],[],[]
    start=np.zeros(size)
    hit=np.zeros(size)
    for index in range(size):
        changes=sum(((index>>j)^(index>>(j+1)))&1 for j in range(width-1))
        start[index]=0.5*p**changes*(1-p)**(width-1-changes)
        for bit in (0,1):
            weight=p if bit!=index%2 else 1-p
            new=index*2+bit
            if new==left:
                hit[index]+=weight
            elif new!=right:
                row.append(index)
                col.append(new%size)
                val.append(weight)
    transition=csr_matrix((val,(row,col)),shape=(size,size))
    answer=spsolve(eye(size,format="csr")-transition,np.column_stack([hit,np.ones(size)]))
    win,mean=start@answer
    return [float(win),float(width+mean)]


def heat(n,j,sigma,theta):
    diag=np.full(n,2.)
    diag[j-1]+=sigma
    values,vec=eigh_tridiagonal(diag,-np.ones(n-1))
    def diagonal(t):
        return (vec**2)@((1-(1-theta)*t*values)/(1+theta*t*values))
    threshold=brentq(lambda t:min(diagonal(t)),0.,1e6,xtol=1e-13)
    return [threshold,int(np.flatnonzero(np.abs(diagonal(threshold))<=1e-8)[0])+1]


def quadrature(a,c):
    # 对称性将积分限制到左半区间，按核的全部零点积分。
    def integrate(w,gradient):
        split=[0.,a,.5]
        if w>2*a:
            d=math.sqrt(w*(w-2*a))
            split+=[x for x in (w-d,w+d) if a<x<.5]
        split=sorted(set(split))
        value=0.
        for l,u in zip(split,split[1:]):
            def integrand(t):
                factor=max(t-a,0.)
                kernel=t*t/2-w*factor
                return (1+c*(1-2*t))*(-factor if gradient else kernel)
            mid=(l+u)/2
            sign=1 if mid*mid/2>=w*max(mid-a,0.) else -1
            value+=sign*(u-l)*(integrand(l)+4*integrand(mid)+integrand(u))/6
        return 2*value
    weight=.5 if integrate(.5,True)<=0 else brentq(lambda v:integrate(v,True),0.,.5,xtol=1e-14)
    return [weight,integrate(weight,False),integrate(1/3,False)]


def seats(a,b,c):
    n=a+b+c
    quota=np.arange(n+1)[:,None]*np.array([a,b,c])
    base,rem=np.divmod(quota,n)
    missing=np.arange(n+1)-base.sum(axis=1)
    rank=np.argsort(np.argsort(-rem,axis=1,kind="stable"),axis=1)
    losses=np.diff(base+(rank<missing[:,None]),axis=0)<0
    times=np.flatnonzero(losses.any(axis=1))
    return losses.sum(axis=0).tolist()+[int(times[0]) if len(times) else -1]


SOLVERS={f.__name__:f for f in (momentum,reshuffle,rungs,resistance,patterns,heat,quadrature,seats)}


def oracle(name,case):
    if not valid_input(name,case):
        raise ValueError(f"Invalid test input for {name}: {case}")
    return SOLVERS[name](*case)


def matches(name,actual,expected):
    discrete=PROJECTS[name]["integral"]
    return (len(actual)==len(expected) and all(
        (v==w if i in discrete else math.isclose(v,w,abs_tol=1e-7,rel_tol=1e-6))
        for i,(v,w) in enumerate(zip(actual,expected))))


def reference_answers():
    if set(PROJECTS)!=set(CHECKS) or set(CHECKS)!=set(SOLVERS):
        raise ValueError("Mismatched questions and verifiers")
    results={}
    for key,xs in CHECKS.items():
        examples=PROJECTS[key]["examples"]
        if len(xs)!=12 or len(set(map(tuple,xs+examples)))!=12+len(examples):
            raise ValueError("Duplicate or missing validation inputs")
        results[key]=[oracle(key,x) for x in xs]
    return results
