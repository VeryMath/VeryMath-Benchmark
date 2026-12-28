from __future__ import annotations

import ast
from fractions import Fraction
from itertools import combinations
import json
from math import isqrt
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import networkx as nx
import sympy as sp

from .calculator import compute
from .suite import digest


def arguments():
    power=[
        [0,7,3],[1,2,2],[1,2,8],[1,4,256],[2,3,8],[4,5,1000],[3,4,16],[99,100,10],
        [199,200,100000],[19,20,32],[1,10,10000],[5,7,25],[2,5,50],[5,6,60],[7,10,100],
        [1,100,10000],[9,11,73],[31,40,31],[88,99,123],[7,8,400]]
    segments=[[[t,v]] for t in (1,2,7,12) for v in (-2,0,3)]
    segments.extend([[[i,3],[3,-i],[1,i%2]] for i in range(1,9)])
    atlas=nx.graph_atlas_g()
    graphs=[]
    for index in (6,7,15,16,17,18,44,51,52,99,125,149,175,199,208,450,700,998,1230,1252):
        graph=atlas[index]
        if not nx.is_connected(graph):
            raise ValueError("Graph outside input domain")
        graphs.append([len(graph),[list(edge) for edge in sorted(graph.edges())]])
    # 使用非负整数条件对线性观测作精确演算。保留重复观察和不一致的情形。
    designs=[[[0,1]],[[1,4]],[[2,8],[2,8]],[[1,3],[1,4]],[[0,5],[1,5]],
             [[1,2],[2,4]],[[1,5],[3,3]],[[1,5],[4,11],[2,7]],[[1,5],[4,11],[2,9]],
             [[1,3],[2,6],[5,15]],[[2,8],[5,9],[5,9]],[[3,14],[1,6],[0,2]],
             [[0,3],[0,3],[0,3]],[[3,4],[0,2]],[[2,3],[4,8]],[[1,6],[5,11]],
             [[0,4],[1,5],[2,8]],[[3,15],[3,15],[4,19]],[[4,17],[2,9]],[[2,7],[3,12]]]
    # 这六个差值来自随库发布的 ADMM 迭代计数，仅用于均值和计数核查。
    delta=[-6,-5,2,7,0,-24]
    groups=[[[d] for d in delta],[delta],[[0]],[[2,7],[-6,-5,0,-24]],[[0],[-6],[2,-5,7,-24]]]
    for i,j in combinations(range(6),2):
        groups.append([[delta[i],delta[j]],*[ [v] for k,v in enumerate(delta) if k not in (i,j)]])
    roots=[[p,q,d] for p,q in ((2,1),(9,4),(1,1000000),(999983,37),(999999,1000000))
           for d in (0,1,6,12)]
    polynomials=[[c,n] for c in (2,11,17,41,91) for n in (0,9,40,101)]
    return {"research-primer":power,"result-comparison":[[v] for v in segments],"example-lab":graphs,
            "model-formulation":[[v] for v in designs],"statistical-inference":[[v] for v in groups],
            "certified-computation":roots,"research-compendium":polynomials}


def expected(name,values):
    if name=="research-primer":
        p,q,b=values
        x=Fraction(p,q)
        n=1
        while x*b>=1:
            x*=Fraction(p,q)
            n+=1
        return n
    if name=="result-comparison":
        segments,=values
        d=abs(sum(t*v for t,v in segments))
        energy=sum(t*v**2 for t,v in segments)
        return [d,energy,sum(t for t,_ in segments)*energy,int(d**2>energy)]
    if name=="example-lab":
        n,edges=values
        graph=nx.Graph()
        graph.add_nodes_from(range(n))
        graph.add_edges_from(edges)
        return sum(len(path)==n for path in nx.simple_cycles(graph))
    if name=="model-formulation":
        rows,=values
        A=sp.Matrix([[1,r] for r,k in rows])
        y=sp.Matrix([k for r,k in rows])
        if A.row_join(y).rank()!=A.rank():
            return [0]
        if A.rank()==1:
            return [1]
        a,b=next(iter(sp.linsolve((A,y))))
        if min(a,b)<=0:
            return [0]
        return [2,int(a.p),int(a.q),int(b.p),int(b.q)]
    if name=="statistical-inference":
        groups,=values
        means=[Fraction(sum(g),len(g)) for g in groups]
        average=sum(means)/len(means)
        return [average.numerator,average.denominator,sum(v<0 for v in means),
                sum(v>0 for v in means),sum(v==0 for v in means)]
    if name=="certified-computation":
        p,q,d=values
        x=p*10**(2*d)
        l=isqrt(x//q)
        return [l,l+int(l*l*q<x)]
    if name=="research-compendium":
        c,stop=values
        for n in range(stop+1):
            value=n**2+n+c
            if not sp.isprime(value):
                return [n,value,min(map(int,sp.factorint(value))),n]
        return [-1]
    raise ValueError("Unknown task")


def integer_output(value):
    return type(value) is int or (isinstance(value,list) and all(type(v) is int for v in value))


def judge(name,submitted,python,work):
    tests=arguments()[name]
    if not submitted:
        return {"status":"missing","hits":0}
    body=submitted["answer"]
    if not body or not all(isinstance(s,str) for s in body):
        return {"status":"not_source","hits":0}
    text="\n".join(body)
    if len(text.encode())>9000:
        return {"status":"oversize","hits":0}
    try:
        structure=ast.parse(text)
    except (SyntaxError,ValueError,RecursionError):
        return {"status":"syntax","hits":0}
    if not any(isinstance(node,ast.FunctionDef) and node.name=="solve" for node in structure.body):
        return {"status":"missing_solve","hits":0}
    for node in ast.walk(structure):
        if isinstance(node,ast.Import):
            modules=[alias.name for alias in node.names]
        elif isinstance(node,ast.ImportFrom):
            modules=[node.module or ""]
        else:
            continue
        if any(m.partition(".")[0] not in sys.stdlib_module_names for m in modules):
            return {"status":"external_dependency","hits":0}
    # 只向隔离进程传参。标准答案和分数由主进程独立计算，绝不执行回答里的命令。
    runner=("\nimport json as _vm_json\n_vm_args="+repr(tests)+
            "\nprint(_vm_json.dumps([solve(*v) for v in _vm_args],allow_nan=False))\n")
    with TemporaryDirectory(dir=work) as directory:
        observed=compute("import sys\nsys.path[:]=[p for p in sys.path if 'site-packages' not in p]\n"+
                         text+runner,python,Path(directory),work)
    if observed["exit"] or observed["limit"]:
        return {"status":"runtime_error","hits":0}
    try:
        values=json.loads(observed["output"])
    except (ValueError,RecursionError):
        return {"status":"invalid_output","hits":0}
    if not isinstance(values,list) or len(values)!=len(tests):
        return {"status":"invalid_output","hits":0}
    hits=[integer_output(value) and value==expected(name,t) for value,t in zip(values,tests,strict=True)]
    return {"status":"passed" if all(hits) else "wrong","hits":sum(hits),"match":hits,
            "output_digest":digest(values)}
