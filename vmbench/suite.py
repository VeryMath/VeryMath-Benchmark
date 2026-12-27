from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "locks" / "sources.json"
ARMS = ("none", "target", "auto45", "auto52", "tool")
KINDS = ("apply", "boundary", "transfer")


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest(value) -> str:
    return digest_bytes(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                                   separators=(",", ":")).encode())


def load_json(path: Path):
    return json.loads(path.read_bytes())


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    skill: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    track: Literal["math", "evidence", "workflow"]
    kind: Literal["apply", "boundary", "transfer"]
    task: str = Field(min_length=15)
    fields: str = Field(min_length=3)
    expected: list[bool | str | int | float] = Field(min_length=1)
    basis: str = Field(min_length=8)

    @property
    def key(self):
        return self.skill + "." + self.kind

    @property
    def language(self):
        return "zh" if re.search(r"[\u3400-\u9fff]", self.task) else "en"


def read_suite(root=ROOT):
    cases = {}
    skills = {}
    for path in sorted((root / "tasks").glob("*.json")):
        for group in load_json(path):
            if set(group) != {"skill", "track", "cases"} or len(group["cases"]) != len(KINDS):
                raise ValueError(f"Invalid skill block in {path}")
            name = group["skill"]
            if name in skills:
                raise ValueError(f"Duplicate skill {name}")
            skills[name] = path.stem
            for kind, row in zip(KINDS, group["cases"], strict=True):
                if not isinstance(row, list) or len(row) != 4:
                    raise ValueError(f"Invalid task {name}.{kind}")
                task, fields, expected, basis = row
                case = Case(skill=name, track=group["track"], kind=kind, task=task,
                            fields=fields, expected=expected, basis=basis)
                if any(isinstance(v, str) and not v.strip() for v in case.expected):
                    raise ValueError(f"Empty field in {case.key}")
                cases[case.key] = case
    if len(skills) != 52 or len({case.task for case in cases.values()}) != len(cases):
        raise ValueError("Expected 52 distinct Skills and distinct prompts")
    return cases


def suite_id(cases):
    return digest({k: case.model_dump() for k, case in cases.items()})


def source_lock():
    data = load_json(LOCK)
    if data["organization"] != "VeryMath" or len(data["sources"]) != 10:
        raise ValueError("Wrong source registry")
    for repo, refs in data["sources"].items():
        if (not re.fullmatch(r"AI4Math-[A-Za-z0-9-]+|co-mathematician", repo)
                or len(refs) != 2 or not all(re.fullmatch("[0-9a-f]{40}", ref) for ref in refs)):
            raise ValueError(f"Invalid source or commit for {repo}")
    return data
