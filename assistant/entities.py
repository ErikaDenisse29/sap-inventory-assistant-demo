"""Entity extraction: brand, product line, branch, item code and time window.

Entities come from a gazetteer built from the database itself (brands, product lines,
item codes) plus the warehouse aliases in the ontology, so only values that exist in the
ERP can ever reach a query.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .queries import connect_readonly
from .text import contains_phrase, normalize

_NUM_WORDS = {"una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "quince": 15, "treinta": 30}


@dataclass
class Gazetteer:
    brands: list[str]
    lines: list[str]
    items: set[str]
    warehouses: dict[str, list[str]]   # code -> aliases

    @classmethod
    def from_db(cls, db_path, warehouse_aliases: dict[str, list[str]]) -> "Gazetteer":
        with connect_readonly(db_path) as con:
            brands = [r[0] for r in con.execute("SELECT FirmName FROM OMRC")]
            lines = [r[0] for r in con.execute("SELECT ItmsGrpNam FROM OITB")]
            items = {r[0] for r in con.execute("SELECT ItemCode FROM OITM")}
            whs = {r[0]: [r[1]] for r in con.execute("SELECT WhsCode, WhsName FROM OWHS")}
        for code, aliases in warehouse_aliases.items():
            whs.setdefault(code, []).extend(aliases)
        return cls(brands, lines, items, whs)


def mask(question: str, gaz: Gazetteer) -> str:
    """Replace entity mentions with placeholders before intent classification.

    The intent depends on what is asked ("faltantes", "por caducar"), not on which brand or
    branch is mentioned. Masking keeps the classifier from matching on entity names.
    """
    q = normalize(question)
    names = [(b, "marca") for b in gaz.brands] + [(ln, "linea") for ln in gaz.lines]
    names += [(a, "sucursal") for aliases in gaz.warehouses.values() for a in aliases]
    for name, tag in sorted(names, key=lambda x: len(x[0]), reverse=True):
        q = re.sub(rf"\b{re.escape(normalize(name))}s?\b", f"_{tag}_", q)
    return re.sub(r"\b[a-z]{2}\d{4}\b", "_codigo_", q)


def _days(q: str, default: int) -> int:
    n = r"(\d+|" + "|".join(_NUM_WORDS) + ")"
    if m := re.search(rf"{n} dias?", q):
        return int(_NUM_WORDS.get(m.group(1), m.group(1)))
    if m := re.search(rf"{n} semanas?", q):
        return 7 * int(_NUM_WORDS.get(m.group(1), m.group(1)))
    if m := re.search(rf"{n} mes(es)?", q):
        return 30 * int(_NUM_WORDS.get(m.group(1), m.group(1)))
    if re.search(r"\b(semana|semanal)\b", q):
        return 7
    if re.search(r"\b(mes|mensual)\b", q):
        return 30
    return default


def extract(question: str, gaz: Gazetteer, defaults: dict) -> dict:
    q = normalize(question)
    params: dict = {"brand": None, "line": None, "item": None, "whs": None}

    # Longest names first so "Sol del Norte" wins over a shorter overlapping name.
    for brand in sorted(gaz.brands, key=len, reverse=True):
        if contains_phrase(q, brand):
            params["brand"] = brand
            break
    for line in gaz.lines:
        stem = normalize(line)
        if contains_phrase(q, line) or contains_phrase(q, stem.rstrip("s")):
            params["line"] = line
            break
    for token in re.findall(r"\b[a-z]{2}\d{4}\b", q):
        if token.upper() in gaz.items:
            params["item"] = token.upper()
            break
    for code, aliases in gaz.warehouses.items():
        if any(contains_phrase(q, a) for a in aliases):
            params["whs"] = code
            break

    params["days"] = _days(q, int(defaults.get("days", 30)))
    if m := re.search(r"\btop (\d+)\b", q):
        params["top_n"] = int(m.group(1))
    else:
        params["top_n"] = int(defaults.get("top_n", 10))
    return params
