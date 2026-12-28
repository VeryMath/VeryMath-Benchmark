import argparse
import csv
import io
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

from .opencode_engine import file_hash
from .protocol import write_once
from .research_judge import records
from .research_studies import bindings
from .research_oracles import CHECKS, PROJECTS
from .research_report import CRITERIA, LABELS, check
from .research_review import saved_text
from .research_runtime import INDEX
from .suite import load_json


PRIVATE=re.compile(r"/Users/|/Volumes/|/private/var/|/opt/anaconda|/opt/homebrew/|github_pat_|ghp_[a-zA-Z0-9]{20,}|"
                   r"\bsk-[a-zA-Z0-9_-]{18,}|Bearer\s+\S{10,}|OPENCODE_CONFIG_CONTENT|BEGIN .*PRIVATE KEY")


def csv_data(rows):
    text=io.StringIO(newline="")
    writer=csv.writer(text,lineterminator="\n")
    writer.writerow(["验证范围","输入","独立复算","参考输出","正确","复算状态"])
    writer.writerows(rows)
    return "\ufeff"+text.getvalue()


def validation(name,grade,cases):
    for tests,rows,label in ((cases,grade["demo"],"自选"),(CHECKS[name],grade["hidden"],"保留")):
        if not rows:
            continue
        for x,d in zip(tests,rows,strict=True):
            yield [label,json.dumps(x),json.dumps(d.get("got")),json.dumps(d.get("expected")),
                   int(d["correct"]),d["status"]]


def audit(path):
    if path.is_symlink() or not path.is_file() or PRIVATE.search(path.read_text(encoding="utf-8")):
        raise ValueError(f"Inspect private content before export: {path.name}")


def archive(folder):
    pack=folder.with_suffix(".zip")
    files=sorted(p for p in folder.rglob("*") if p.is_file() and p.name!=".DS_Store")
    for p in files:
        audit(p)
    if not pack.exists():
        with ZipFile(pack,"x",compression=ZIP_DEFLATED) as z:
            for file in files:
                z.write(file,file.relative_to(folder.parent))
    with ZipFile(pack) as z:
        if z.testzip() is not None or z.namelist()!=[str(p.relative_to(folder.parent)) for p in files]:
            raise ValueError("Invalid archive")
        for p in files:
            if z.read(str(p.relative_to(folder.parent)))!=p.read_bytes():
                raise ValueError("Stale archive")
    print(len(files),"files",file_hash(pack))


def export(run,review,public,out):
    check(public)
    data=load_json(public/"sessions.json")
    refs=load_json(INDEX)["papers"]
    items={v["receipt"]:v for v in data["rows"]}
    manuscript=[
        "# VeryMath 数学研究项目材料",
        "本机审阅版包含模型撰写的原稿、初始猜想、挑战记录和逐项复算数据。"
        "原稿中的观点及文献引用需要结合评审意见阅读。部分会话没有完成所有材料，缺项在各项目记录中标明。",
        "每篇文章请先查看评审记录。程序仅以文本形式提供，请勿在日常工作目录直接运行。"
        "本次复算使用独立受限环境。检索页码以 PDF 从 1 开始计数。"
        "原稿之后的文献链接由评测程序根据正文标记附加。",
        "[逐项目汇总](projects.zh-CN.csv) · [逐份评审](reviews.zh-CN.csv) · [各输出字段复算](fields.zh-CN.csv)",
        "| 项目 | 轮次 | 条件 | 通过项 | 保留输入 | 材料 |\n|---|---:|---|---:|---:|---|"]
    lines=[]
    for binding,r,receipt in bindings(run):
        row=items[receipt]
        label,name=row["label"],row["project"]
        directory=out/label
        grade=load_json(records(run,binding))
        if grade["receipt"]!=receipt or grade["facts"]!=row["observations"]:
            raise ValueError("Mismatched grade")
        blind=review/"review"/label
        files=load_json(review/"manifest.json")[label]
        for file in ("paper.md","question.md","source.py.txt","data.csv"):
            path=blind/file
            if file in files:
                if file_hash(path)!=files[file]:
                    raise ValueError("Stale evidence")
                saved_text(directory/file,path.read_text(encoding="utf-8"))
        title=PROJECTS[name]["title"]
        condition=LABELS[row["arm"]]
        count=row["observations"]["holdout_correct"]
        status="未提交" if not row["paper_saved"] else f"[论文原稿]({label}/paper.md)"
        lines.append(f"| {title} | {row['repeat']} | {condition} | {row['points']}/6 | {count}/12 | [评审与记录]({label}/README.md) · {status} |")
        steps=[e for e in r["trace"] if e["action"]=="experiment" and e["result"]["ok"]]
        cases=steps[-1]["cases"] if steps else []
        links=["[题面](question.md)"]
        if row["paper_saved"]:
            links.append("[论文原稿](paper.md)")
        if cases:
            saved_text(directory/"validation.csv",csv_data(validation(name,grade,cases)))
            links+=["[程序文本](source.py.txt)","[自选输入与结果](data.csv)","[独立复算](validation.csv)"]
        points="，".join(k for key,k in CRITERIA.items() if row["judgement"][key]) or "无"
        missing="，".join(k for key,k in CRITERIA.items() if not row["judgement"][key]) or "无"
        notes=[f"# {label} {title}"," · ".join(links),
               f"第 {row['repeat']} 轮，{condition}。本次通过 {row['points']}/6 项，保留输入通过 {count}/12 组。",
               "本次通过的项目为"+points+"。未通过的项目为"+missing+"。",row["comment"],
               "记录的实际加载方法为 "+("、".join(row["loaded"]) or "无")+"。",
               f"研究过程共 {r['steps']} 步，耗时 {r['elapsed']:.1f} 秒。"]
        searches=[]
        for i,e in enumerate(r["trace"],1):
            if e["action"]=="save" and e["section"] in ("conjecture","challenge"):
                title2="初始猜想" if e["section"]=="conjecture" else "反例搜索记录"
                notes.extend([f"## {title2}（研究工具记录第 {i} 项）",e["text"]])
            if e["action"]=="search":
                searches.append(f"- 第 {i} 项检索词为 `{e['query']}`。")
            if e["action"]=="read":
                ref=refs[e["id"]]
                searches.append(f"- 第 {i} 项阅读 [{ref['title']}，第 {e['page']} 页](https://arxiv.org/pdf/{ref['revision']}#page={e['page']})。")
        if not row["paper_saved"]:
            notes.append("本会话没有成功保存论文。")
        if not cases:
            notes.append("本会话没有保存可复算的实验程序。")
        notes+=["## 查阅记录","\n".join(searches) or "无查阅记录。"]
        saved_text(directory/"README.md","\n\n".join(notes)+"\n")
    saved_text(out/"README.md","\n\n".join(manuscript)+"\n"+"\n".join(sorted(lines))+"\n")
    for file in ("reviews.zh-CN.csv","projects.zh-CN.csv","fields.zh-CN.csv"):
        saved_text(out/file,(public/file).read_text(encoding="utf-8"))
    write_once(out/"summary.json",load_json(public/"summary.json"))
    archive(out)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for flag in ("run","review","public","out"):
        parser.add_argument("--"+flag,required=True,type=Path)
    export(**vars(parser.parse_args()))
