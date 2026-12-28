import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3


def fingerprint(value):
    encoded=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def cite_ids(text):
    return [(key,int(p)) for key,p in re.findall(r"\[\[([0-9]{4}\.[0-9]{4,5}):([1-9][0-9]{0,3})\]\]",text)]


class Corpus:
    def __init__(self,index,path,*,check=False):
        book=json.loads(Path(index).read_bytes())
        self.refs=book["papers"]
        self.db=sqlite3.connect(Path(path).resolve(strict=True).as_uri()+"?mode=ro&immutable=1",uri=True,
                                check_same_thread=False)
        if self.db.execute("SELECT sha FROM manifest").fetchall()!=[(fingerprint(book),)]:
            raise ValueError("Invalid corpus")
        if check:
            if self.db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]!=sum(r["pages"] for r in self.refs.values()):
                raise ValueError("Wrong number of indexed pages")
            for key,ref in self.refs.items():
                pages=self.db.execute("SELECT p,title,body FROM pages WHERE id=? ORDER BY p",(key,)).fetchall()
                if (len(pages)!=ref["pages"] or fingerprint([p[2] for p in pages])!=ref["text_sha256"]
                        or any(p[0]!=i or p[1]!=(ref["title"] if i==1 else "") for i,p in enumerate(pages,1))):
                    raise ValueError(f"Wrong pages for {key}")

    def close(self):
        self.db.close()

    def search(self,query):
        terms=list(dict.fromkeys(re.findall(r"[A-Za-z0-9]{2,}",query.lower())))
        if not terms or len(terms)>16:
            raise ValueError("Use 1 to 16 English keywords")
        phrase=" OR ".join('"'+term+'"' for term in terms)
        rows=self.db.execute("""SELECT id,p,snippet(pages,3,'','', ' ... ',18)
             FROM pages WHERE pages MATCH ? ORDER BY bm25(pages,0,0,6,1),id,p""",(phrase,))
        hits={}
        for key,p,snip in rows:
            if key not in hits and len(hits)>=7:
                continue
            ref=self.refs[key]
            hit=hits.setdefault(key,{"id":key,"title":ref["title"],"authors":ref["authors"][:4],
                "revision":ref["revision"],"length":ref["pages"],"pages":[],"sample":snip[:225]})
            if len(hit["pages"])<4:
                hit["pages"].append(p)
        return list(hits.values())

    def read(self,key,page,start=0):
        if key not in self.refs or not 1<=page<=self.refs[key]["pages"] or start<0:
            raise ValueError("Provide an exact paper ID and an available physical PDF page number")
        ref=self.refs[key]
        body,=self.db.execute("SELECT body FROM pages WHERE id=? AND p=?",(key,page)).fetchone()
        if start>len(body):
            raise ValueError("Offset exceeds page size")
        return {"id":key,"page":page,"title":ref["title"],"authors":ref["authors"],
                "cite":f"[[{key}:{page}]]","text":body[start:start+3600],
                "more_from":start+3600 if start+3600<len(body) else None,"pages":ref["pages"]}


def numeric_vector(value):
    return isinstance(value,list) and 1<=len(value)<=12 and all(
        type(x) in (float,int) and abs(x)<=1e24 and math.isfinite(x) for x in value)


def run_experiment(compute,source,cases,python,inputs,scratch):
    if not 1<=len(source.encode())<=9500 or not 1<=len(cases)<=32:
        raise ValueError("Expected source of at most 9500 bytes and 1 to 32 cases")
    if not all(isinstance(c,list) and 1<=len(c)<=8 and all(
            (type(x) in (int,float) and abs(x)<=1e6 and math.isfinite(x)) or
            (type(x) is str and re.fullmatch("[01]{2,10}",x)) for x in c) for c in cases):
        raise ValueError("Use a list of valid flat input arrays")
    # 受限计算进程只接收输入。参考答案由外部评测进程计算。
    program=source+"\nimport json as _vmjson\nprint(_vmjson.dumps([solve(x) for x in "+repr(cases)+"],allow_nan=False))"
    trial=compute(program,python,inputs,scratch)
    if trial["exit"] or trial["limit"]:
        return {"ok":False,"error":"Execution error","detail":trial}
    try:
        values=json.loads(trial["output"])
    except (ValueError,RecursionError):
        return {"ok":False,"error":"Expected solve outputs without any printing","detail":trial}
    if not isinstance(values,list) or len(values)!=len(cases) or not all(map(numeric_vector,values)):
        return {"ok":False,"error":"Return a list of finite Python numbers per input","detail":trial}
    return {"ok":True,"values":values}
