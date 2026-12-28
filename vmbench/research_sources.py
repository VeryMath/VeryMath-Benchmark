import argparse
from pathlib import Path
import re
import sqlite3
import subprocess
import time
import unicodedata

from bs4 import BeautifulSoup
import pymupdf

from .opencode_engine import file_hash
from .protocol import write_once
from .suite import ROOT, digest, load_json


SOURCES=ROOT/"research/arxiv.json"
INDEX=ROOT/"research/library.json"
ID=re.compile(r"[0-9]{4}\.[0-9]{4,5}")


def download(part,key,dest):
    if part not in ("abs","pdf") or not re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?",key):
        raise ValueError("Invalid arXiv resource")
    if dest.exists():
        return
    draft=dest.with_suffix(".part")
    if dest.is_symlink() or draft.is_symlink():
        raise ValueError("Unsafe download path")
    # 只读公开的 arXiv 页面，串行访问并保留本机缓存。
    time.sleep(3.1)
    subprocess.run(["curl","-q","--proto","=https","--retry","3","--retry-all-errors",
                    "--connect-timeout","12","--max-time","70","--fail","--silent","--show-error",
                    f"https://arxiv.org/{part}/{key}","--output",str(draft)],check=True)
    if not 500<draft.stat().st_size<45_000_000:
        raise ValueError(f"Unexpected size for {key}")
    draft.replace(dest)


def normalize(txt):
    return " ".join(unicodedata.normalize("NFKC",txt).split())


def read_paper(folder,key,known):
    version=key if not known else known["revision"]
    page=folder/(key+".html")
    pdf=folder/(key+".pdf")
    if not known:
        download("abs",key,page)
    download("pdf",version,pdf)
    if known and file_hash(pdf)!=known["pdf_sha256"]:
        raise ValueError(f"Wrong source revision for {key}")
    with pymupdf.open(pdf) as doc:
        pages=[normalize(p.get_text(sort=True)) for p in doc]
    if len(pages)<2 or len("".join(pages))<1500:
        raise ValueError(f"No usable text in {key}")
    if known:
        info={k:known[k] for k in ("id","revision","title","authors")}
    else:
        html=BeautifulSoup(page.read_bytes(),"html.parser")
        title=normalize(html.select_one("meta[name=citation_title]")["content"])
        authors=[normalize(a["content"]) for a in html.select("meta[name=citation_author]")]
        history=html.select_one("div.submission-history").get_text(" ",strip=True)
        versions=re.findall(r"\[(v[0-9]+)\]",history)
        stamp=re.search(re.escape(key)+r"(v[0-9]+)\b",pages[0])
        if not title or not authors or not versions or (stamp and stamp[1] not in versions):
            raise ValueError(f"Invalid citation metadata for {key}")
        info={"id":key,"revision":key+(stamp[1] if stamp else versions[-1]),
              "title":title,"authors":authors}
    record={**info,"pages":len(pages),"pdf_sha256":file_hash(pdf),"text_sha256":digest(pages)}
    if known and record!=known:
        raise ValueError(f"Extraction drift for {key}, require PyMuPDF {pymupdf.VersionBind}")
    return record,pages


def build(folder):
    keys=load_json(SOURCES)
    if len(set(keys))!=len(keys) or any(not ID.fullmatch(k) for k in keys):
        raise ValueError("Invalid paper list")
    locked=load_json(INDEX) if INDEX.exists() else None
    if locked and (locked["pymupdf"]!=pymupdf.VersionBind or list(locked["papers"])!=keys):
        raise ValueError("Paper list or extractor is different from the lock")
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/"pages.sqlite"
    library={}
    with sqlite3.connect(dest) as db:
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(id UNINDEXED, p UNINDEXED, title, body, tokenize='porter unicode61')")
        db.execute("CREATE TABLE IF NOT EXISTS manifest (sha TEXT NOT NULL)")
        db.execute("DELETE FROM manifest")
        db.execute("DELETE FROM pages")
        for i,key in enumerate(keys,1):
            item,pages=read_paper(folder,key,locked["papers"][key] if locked else None)
            library[key]=item
            db.executemany("INSERT INTO pages(id,p,title,body) VALUES (?,?,?,?)",
                ((key,n,item["title"] if n==1 else "",page) for n,page in enumerate(pages,1)))
            print(i,item["revision"],item["pages"],item["title"][:85],flush=True)
        result={"pymupdf":pymupdf.VersionBind,"papers":library}
        write_once(INDEX,result)
        db.execute("INSERT INTO manifest VALUES (?)",(digest(result),))
    db.close()
    print("Indexed",len(keys),"papers",sum(item["pages"] for item in library.values()),digest(result))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--folder",type=Path,default=ROOT/".work/research-papers")
    build(parser.parse_args().folder)
