import json
from pathlib import Path
import sys


def main(directory):
    sys.path.insert(0, str(directory))
    from harness.co_math.skills import parse_skill, suggest_skills

    request = json.load(sys.stdin)
    entries = []
    for key, item in request["sources"].items():
        meta, title = parse_skill(item["text"])
        entries.append({"name":key, "title":title or key, "description":meta.get("description",""),
                        "catalog":item["catalog"], "path":item["path"]})
    workspace = directory / "lookup"
    (workspace / "project").mkdir(parents=True)
    record = workspace / "project/skill_registry.json"
    record.write_text(json.dumps({"skills":entries}, ensure_ascii=False), encoding="utf-8")
    matches = {key: [v["name"] for v in suggest_skills(workspace, text, refresh=False, limit=3)]
               for key, text in request["questions"].items()}
    print(json.dumps(matches, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
