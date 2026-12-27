from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import json
import re
import unicodedata

from markdown_it import MarkdownIt
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Answer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    answer: list[int | bool | float | str] = Field(min_length=1)
    reason: str = Field(min_length=1)


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("Duplicate JSON key")
        result[k] = v
    return result


def read_answer(text):
    value = text.strip()
    if value.startswith(("```", "~~~")):
        tokens = MarkdownIt().parse(value)
        if len(tokens) != 1 or tokens[0].type != "fence" or tokens[0].info.strip().lower() not in ("json", ""):
            raise ValueError("Expected one JSON block")
        value = tokens[0].content
    record = Answer.model_validate(json.loads(value, object_pairs_hook=unique))
    if not record.reason.strip():
        raise ValueError("Empty certificate")
    return record


def numeric(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip().replace("−", "-")
        if len(text) > 96 or not re.fullmatch(
                r"[+-]?(?:[0-9]+/[1-9][0-9]*|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?)", text):
            return None
        return Fraction(text)
    return Fraction(Decimal(str(value)))


def equal(answer, reference):
    if type(reference) is bool:
        return type(answer) is bool and answer == reference
    expected = numeric(reference)
    if expected is None:
        return isinstance(answer, str) and unicodedata.normalize("NFC", answer.strip()) == reference
    value = numeric(answer)
    return value is not None and abs(value-expected) <= Fraction(1, 10**6)


def grade(text, case):
    # 只捕获不符合输出协议的回答，运行器和参考答案错误直接抛出。
    try:
        entry = read_answer(text)
    except (ValueError, ValidationError, RecursionError):
        return {"status":"invalid_format", "correct":False, "field_hits":0, "answer":None}
    if len(entry.answer) != len(case.expected):
        return {"status":"wrong_length", "correct":False, "field_hits":0, "answer":entry.answer}
    hits = sum(equal(a, e) for a, e in zip(entry.answer, case.expected, strict=True))
    correct = hits == len(case.expected)
    return {"status":"correct" if correct else "wrong", "correct":correct, "field_hits":hits,
            "answer":entry.answer}
