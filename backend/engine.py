import csv
import io
import math
import os
import re
from collections import defaultdict
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pypdf import PdfReader

from . import gemini
from .source import evidence, parse, register, transform

RULES = {
    "version": "1.0",
    "width_mm": float(os.getenv("REV_WIDTH_TOL_MM", "0")),
    "move_pt": float(os.getenv("REV_MOVE_PT", "6")),
    "size_pt": float(os.getenv("REV_SIZE_PT", "1")),
}
if any(not 0 <= v <= 100 for v in list(RULES.values())[1:]):
    raise ValueError("Rule tolerances must be in [0,100]")


class State(TypedDict, total=False):
    files: dict
    issues: list
    parsed: dict
    sheets: list
    edges: list
    ai: dict
    cloud: bool


def ingest(s):
    return {"parsed": {k: parse(v, k) for k, v in s["files"].items()}}


def groups(items):
    d = defaultdict(list)
    for i in items:
        d[i["id"]].append(i)
    return d


def compare(s):
    old, new = s["parsed"].values()
    left, right = [groups(x["pages"]) for x in (old, new)]
    rows = groups(new["rows"])
    issues = []
    sheets = []
    edges = []

    def add(rule, target, msg, *ev):
        issues.append(
            dict(
                id=len(issues) + 1,
                rule=rule,
                target=target,
                message=msg,
                evidence=[e for e in ev if e],
                status="pending",
            )
        )

    def header(p):
        return p["ev"] or evidence(
            p["doc"],
            p["release"],
            p["id"],
            p["rev"],
            p["page"],
            "Page requires manual identification",
        )

    for name in list(left):
        p = left[name][0]
        matches = [
            k
            for k in right
            if k not in left
            and len(right[k]) == 1
            and right[k][0]["title"] == p["title"]
            and p["role"] == right[k][0]["role"]
        ]
        if (
            name not in right
            and p["title"]
            and len(matches) == len(left[name]) == 1
            and sum(q["title"] == p["title"] for q in old["pages"]) == 1
        ):
            left[matches[0]] = left.pop(name)
            add(
                "renumber",
                name,
                "Possible new identifier " + matches[0],
                header(p),
                header(right[matches[0]][0]),
            )
    for name in sorted(left.keys() | right.keys()):
        aa, bb = left[name], right[name]
        a, b = (v[0] if v else None for v in (aa, bb))
        sheet = dict(
            id=name, before=a and a["page"], after=b and b["page"], state="ambiguous"
        )
        sheets.append(sheet)
        if (
            max(len(aa), len(bb)) > 1
            or any(p["warnings"] for p in aa + bb)
            or (a and b and a["role"] != b["role"])
        ):
            add(
                "ambiguous",
                name,
                " / ".join(w for p in aa + bb for w in p["warnings"])
                or "Duplicate sheet or conflicting roles",
                *[header(p) for p in aa + bb],
            )
            continue
        if not a or not b:
            sheet["state"] = "inserted" if b else "removed"
            add("sheet", name, sheet["state"], header(a or b))
        if not b:
            continue
        start = len(issues)
        for ref in b["refs"]:
            dest = ref["id"]
            edges.append([name, "references", dest])
            if dest not in right and not (dest == "A-601" and new["scope"]):
                add(
                    "reference",
                    dest,
                    "Reference absent from supplied B package",
                    ref["ev"],
                    *[header(p) for p in new["pages"]],
                )
        notes = groups(b["notes"])
        prior = groups(a["notes"] if a else [])
        for key in sorted(notes.keys() | prior.keys()):
            pair = prior[key] + notes[key]
            if len(prior[key]) > 1 or len(notes[key]) > 1:
                add("ambiguous", key, "Duplicate clause", *[n["ev"] for n in pair])
                continue
            if len(pair) == 1 or pair[0]["ev"]["quote"] != pair[-1]["ev"]["quote"]:
                add(
                    "clause",
                    key,
                    "Revised text"
                    if len(pair) > 1
                    else ("Added text" if notes[key] else "Removed text"),
                    *[n["ev"] for n in pair],
                )
            if notes[key]:
                n = notes[key][0]
                m = re.search(r"(D\d+) FIRE (\d+) min", n["ev"]["quote"])
                if m and len(rows[m[1]]) == 1:
                    r = rows[m[1]][0]
                    edges.append([name, "requires", m[1]])
                    if int(m[2]) != r["fire"]:
                        add(
                            "fire",
                            m[1],
                            f"Requirement {m[2]} min · schedule {r['fire']} min",
                            n["ev"],
                            r["ev"],
                        )
        if b["role"] == "PLAN":
            reg = register(a, b) if a else None
            sheet["registration"] = reg
            if reg and not reg["ok"]:
                add("alignment", name, reg["reason"], header(a), header(b))
            if not b["factor"] or (a and not a["factor"]):
                add(
                    "scale",
                    name,
                    "Physical measurements withheld",
                    *[header(p) for p in aa + bb],
                )
            before, after = groups(a["entities"] if a else []), groups(b["entities"])
            for key in sorted(before.keys() | after.keys()):
                x, y = before[key], after[key]
                if max(len(x), len(y)) > 1:
                    add("ambiguous", key, "Duplicate symbol", *[i["ev"] for i in x + y])
                    continue
                if y and key.startswith("D"):
                    r = rows[key]
                    ev = y[0]["ev"]
                    edges.append([name, "contains", key])
                    edges.append([key, "scheduled in", "A-601"])
                    if not new["scope"]:
                        add("coverage", key, "No schedule supplied", ev)
                    elif not r:
                        add("missing", key, "Absent from B schedule", ev, new["scope"])
                    elif len(r) > 1 or r[0]["mm"] is None:
                        add(
                            "ambiguous",
                            key,
                            "Duplicate row or unsupported unit",
                            ev,
                            *[i["ev"] for i in r],
                        )
                    elif abs(y[0]["mm"] - r[0]["mm"]) > RULES["width_mm"]:
                        add(
                            "mismatch",
                            key,
                            f"{y[0]['mm']} mm on plan · {r[0]['mm']:g} mm scheduled",
                            ev,
                            r[0]["ev"],
                        )
                if not a or not reg["ok"]:
                    continue
                if not x or not y:
                    add(
                        "added" if y else "deleted",
                        key,
                        "Symbol on " + name,
                        header(a) if y else x[0]["ev"],
                        y[0]["ev"] if y else header(b),
                    )
                    continue
                u, v = x[0], y[0]
                ev = [u["ev"], v["ev"]]
                if u["mm"] != v["mm"]:
                    add("width", key, f"{u['mm']} → {v['mm']} mm", *ev)
                if u["tag"] != v["tag"]:
                    add("type", key, f"{u['tag']} → {v['tag']}", *ev)
                if (
                    max(abs(i - j * reg["scale"]) for i, j in zip(u["size"], v["size"]))
                    > RULES["size_pt"]
                    and u["mm"] == v["mm"]
                ):
                    add("resize", key, "Symbol dimensions changed", *ev)
                if (
                    math.dist(u["xy"], transform(v["xy"], reg["matrix"]))
                    > RULES["move_pt"]
                ):
                    add("move", key, "Position changed after registration", *ev)
        if a:
            changed = any(
                i["rule"] not in ("missing", "mismatch", "reference", "coverage")
                for i in issues[start:]
            )
            sheet["state"] = (
                "changed"
                if changed
                else ("reissued" if a["rev"] != b["rev"] else "unchanged")
            )
            if changed and a["rev"] == b["rev"]:
                add(
                    "revision",
                    name,
                    "Possible change under same revision",
                    header(a),
                    header(b),
                )
    prev = groups(old["rows"])
    if old["scope"] and new["scope"]:
        for k in sorted(prev.keys() | rows.keys()):
            pair = prev[k] + rows[k]
            if [r["ev"]["quote"] for r in prev[k]] != [
                r["ev"]["quote"] for r in rows[k]
            ]:
                add("schedule", k, "Schedule row changed", *[r["ev"] for r in pair])
    return dict(issues=issues, sheets=sheets, edges=edges)


def verify(s):
    # Separate PDF decoder and direct CSV read, independent of pdfplumber objects.
    pages = {
        k: [
            " ".join(p.extract_text().split())
            for p in PdfReader(io.BytesIO(v["pdf"])).pages
        ]
        for k, v in s["files"].items()
    }
    records = list(
        csv.DictReader(io.StringIO(s["files"]["B"].get("csv", b"").decode("utf-8-sig")))
    )
    for i in s["issues"]:
        e = i["evidence"]
        rule = i["rule"]
        key = i["target"]
        ok = all(
            v["quote"] in pages[v["release"]][v["page"] - 1] for v in e if v["page"]
        )
        matches = [r for r in records if r["id"] == key]
        found = re.findall(rf"\b{re.escape(key)} (\d+) mm T\d+\b", " ".join(pages["B"]))
        check = False
        if rule == "missing":
            check = bool(records) and not matches and len(found) == 1
        if rule == "mismatch" and len(matches) == len(found) == 1:
            r = matches[0]
            check = float(r["width"]) * {"mm": 1, "cm": 10, "m": 1000}[
                r["unit"]
            ] != int(found[0])
        if rule == "fire" and len(matches) == 1:
            check = f"FIRE {int(matches[0]['fire_min'])} min" not in e[0]["quote"]
        if rule in ("width", "type"):
            values = [
                re.findall(rf"\b{key} (\d+) mm (T\d+)\b", " ".join(pp))
                for pp in pages.values()
            ]
            check = (
                all(len(v) == 1 for v in values)
                and values[0][0][rule == "type"] != values[1][0][rule == "type"]
            )
        if rule in ("added", "deleted"):
            counts = [
                len(re.findall(rf"\b{key}\b", pp[v["page"] - 1]))
                for pp, v in zip(pages.values(), e)
            ]
            check = counts == ([0, 1] if rule == "added" else [1, 0])
        if rule == "clause" and len(e) == 2:
            check = all(
                v["quote"] not in " ".join(pages["B" if v["release"] == "A" else "A"])
                for v in e
            )
        if rule == "reference":
            check = not any("SHEET " + key in p for p in pages["B"]) and key != "A-601"
        i["verification"] = "corroborated" if ok and check else "manual check"
        i["check"] = (
            "pypdf text and direct schedule lookup"
            if ok and check
            else (
                "Alternate text disagrees"
                if not ok
                else "Independent evidence insufficient"
            )
        )
    return {"issues": s["issues"]}


def advise(s):
    if not s.get("cloud"):
        return {"ai": {"state": "offline", "calls": 0}}
    for i in s["issues"]:
        if i["rule"] == "clause":
            return {"ai": gemini.propose({v["id"]: v["quote"] for v in i["evidence"]})}
    return {"ai": {"state": "no excerpt", "calls": 0}}


graph = StateGraph(State)
graph.add_sequence([ingest, compare, verify, advise])
graph.add_edge(START, "ingest")
graph.add_edge("advise", END)
pipeline = graph.compile()


def analyze(files, cloud=False):
    result = pipeline.invoke(dict(files=files, cloud=cloud))
    result.pop("files")
    result["rules"] = RULES
    return result
