"""Read only the visible drafting grammar. All page coordinates are top-left points."""

import csv
import hashlib
import io
import math
import re
import threading
from decimal import Decimal

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
from pypdf import PdfReader

LOCK = threading.Lock()
MAX = 4_000_000
VERSION = "1.0.0"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def check(data):
    if not data.startswith(b"%PDF-") or len(data) > MAX or b"%%EOF" not in data[-1024:]:
        raise ValueError("Expected a complete PDF under 4 MB.")
    if re.search(
        rb"/(?:JavaScript|JS|OpenAction|Launch|EmbeddedFile|RichMedia|XFA)\b", data
    ):
        raise ValueError("Active or embedded PDF content is unsupported.")
    reader = PdfReader(io.BytesIO(data), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 12:
        raise ValueError("Use 1–12 unencrypted pages.")
    for p in reader.pages:
        if (
            p.rotation
            or list(p.cropbox) != list(p.mediabox)
            or list(p.mediabox)[:2] != [0, 0]
        ):
            raise ValueError("Flatten page rotation and crop boxes before import.")
        if not all(
            100 <= float(d) <= 2000 for d in [p.mediabox.width, p.mediabox.height]
        ):
            raise ValueError("Unsupported page bounds.")
        if p.get("/Annots"):
            raise ValueError("Export a flattened drawing without annotations.")
        if p.get("/Contents") and len(p.get_contents().get_data()) > 2_000_000:
            raise ValueError("Page content too large.")
    return reader


def render(data, page, scale=1.6):
    with LOCK, pdfium.PdfDocument(data) as doc:
        if page < 1 or page > len(doc):
            raise ValueError("Unknown page.")
        p = doc[page - 1]
        try:
            if p.get_width() * p.get_height() * scale**2 > 12e6:
                raise ValueError("Preview too large.")
            return p.render(scale=scale).to_pil().convert("RGB")
        finally:
            p.close()


def png(image):
    f = io.BytesIO()
    image.save(f, "PNG")
    return f.getvalue()


def box(words):
    return [
        round(fn(w[k] for w in words), 2)
        for fn, k in [(min, "x0"), (min, "top"), (max, "x1"), (max, "bottom")]
    ]


def evidence(doc, release, sheet, rev, page, quote, region=None, row=None):
    record = dict(
        doc=doc,
        release=release,
        sheet=sheet,
        rev=rev,
        page=page,
        quote=quote,
        box=region,
        row=row,
        pipeline=VERSION,
        method="CSV" if not page else "PDF words + paths",
    )
    record["id"] = digest(str(record).encode())[:16]
    return record


def schedule(blob, release):
    if not blob:
        return [], None
    if len(blob) > 64000:
        raise ValueError("CSV exceeds 64 KB.")
    raw = blob.decode("utf-8-sig").splitlines()
    if not raw or raw[0] != "id,width,unit,fire_min" or not 2 <= len(raw) <= 501:
        raise ValueError("Expected header id,width,unit,fire_min and 1–500 rows.")
    rows = []
    key = digest(blob)
    for n, fields in enumerate(csv.reader(raw[1:], strict=True), 2):
        if (
            len(fields) != 4
            or not re.fullmatch(r"D\d{2,5}", fields[0])
            or not re.fullmatch(r"\d{1,5}(?:\.\d{1,3})?", fields[1])
            or not re.fullmatch(r"\d{1,3}", fields[3])
            or fields[2] not in ("mm", "cm", "m", "ft", "in")
        ):
            raise ValueError("Invalid schedule row " + str(n))
        factor = {"mm": 1, "cm": 10, "m": 1000}.get(fields[2])
        rows.append(
            dict(
                id=fields[0],
                mm=float(Decimal(fields[1]) * factor) if factor else None,
                fire=int(fields[3]),
                ev=evidence(key, release, "A-601", release, 0, raw[n - 1], row=n),
            )
        )
    return rows, evidence(
        key,
        release,
        "A-601",
        release,
        0,
        "Rows 2–" + str(len(raw)) + ": " + ", ".join(r["id"] for r in rows),
    )


def quad(r):
    if r["object_type"] == "rect":
        return (
            r["width"],
            r["height"],
            (r["x0"] + r["x1"]) / 2,
            (r["top"] + r["bottom"]) / 2,
        )
    pts = r["pts"]
    if len(pts) != 5 or math.dist(pts[0], pts[-1]) > 0.05:
        return None
    if r["object_type"] == "curve" and any(k[0] == "c" for k in r["path"]):
        return None
    sides = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    return (
        sides[0],
        sides[1],
        sum(p[0] for p in pts[:4]) / 4,
        sum(p[1] for p in pts[:4]) / 4,
    )


def parse_page(p, key, release):
    if (
        len(p.objects.get("char", [])) > 12000
        or sum(map(len, p.objects.values())) > 30000
    ):
        raise ValueError("Drawing is too dense for this prototype.")
    words = p.extract_words()
    tokens = [w["text"] for w in words]
    raw = " ".join(tokens)

    def read(pattern, default):
        m = re.search(pattern, raw)
        return m[1] if m else default

    name = read(r"\bSHEET ([A-Z]{1,4}-\d{2,4})\b", f"?{p.page_number}")
    rev = read(r"\bREV ([\w.-]+)", "?")
    role = read(r"DOCUMENT / (PLAN|DETAIL|SPEC|ADDENDUM)\b", "UNKNOWN")
    title = " ".join(
        w["text"]
        for w in words
        if w["x0"] < p.width * 0.4 and w["top"] > p.height * 0.9
    )

    def ev(ww):
        return evidence(
            key,
            release,
            name,
            rev,
            p.page_number,
            " ".join(w["text"] for w in ww),
            box(ww),
        )

    header = next(
        (ev(words[i : i + 2]) for i, t in enumerate(tokens) if t == "SHEET"), None
    )
    rects = [(q, r) for r in p.rects + p.curves if (q := quad(r))]
    anchors = [
        (x, y) for (w, h, x, y), r in rects if 7 < w < 9 and 7 < h < 9 and r["fill"]
    ]
    bars = [
        math.hypot(line["width"], line["height"])
        for line in p.lines
        if 74 < math.hypot(line["width"], line["height"]) < 86
        and line["top"] > p.height * 0.7
        and 1.8 <= line["linewidth"] <= 2.2
    ]
    cal = re.findall(r"CAL (\d{1,6}) mm", raw)
    factor = (
        int(cal[0]) / bars[0]
        if len(cal) == len(bars) == 1 and int(cal[0]) > 0
        else None
    )
    page = dict(
        id=name,
        rev=rev,
        role=role,
        title=title,
        w=p.width,
        h=p.height,
        page=p.page_number,
        release=release,
        doc=key,
        anchors=anchors,
        factor=factor,
        entities=[],
        notes=[],
        refs=[],
        ev=header,
        warnings=[],
        text=raw,
    )
    if role == "UNKNOWN" or name.startswith("?") or rev == "?" or not header:
        page["warnings"].append(
            "Unsupported title block or scan. Native visible IDs required."
        )
        return page
    for i, t in enumerate(tokens):
        if t == "REF" and i + 1 < len(tokens):
            page["refs"].append(dict(id=tokens[i + 1], ev=ev(words[i : i + 2])))
        if t in ("CLAUSE", "AMEND", "NOTE") and i + 2 < len(tokens):
            row = [w for w in words[i : i + 80] if abs(w["top"] - words[i]["top"]) < 3]
            page["notes"].append(dict(id=tokens[i + 1], kind=t, ev=ev(row)))
        if role != "PLAN" or not re.fullmatch("[DC][0-9]{2,5}", t):
            continue
        door = t[0] == "D"
        label = words[i]
        choices = [
            (q, r)
            for q, r in rects
            if (
                (door and not r["fill"] and 20 < q[0] < 68 and abs(q[0] - q[1]) < 1)
                or (not door and r["fill"] and 10 < min(q[0:2]) and max(q[0:2]) < 32)
            )
            and abs(r["x0"] - label["x0"]) < 17
            and abs((r["bottom"] if door else r["top"]) - label["top"]) < 28
        ]
        part = words[i : i + 4] if door else [label]
        mark = ev(part)
        m = re.fullmatch(r"D\d+ (\d{2,4}) mm (T\d+)", mark["quote"])
        if len(choices) != 1 or (door and not m):
            page["warnings"].append("Unresolved symbol or label " + t)
            continue
        (w, h, x, y), r = choices[0]
        mark["symbol"] = box([r])
        page["entities"].append(
            dict(
                id=t,
                xy=[x, y],
                size=[w, h],
                mm=int(m[1]) if m else None,
                tag=m[2] if m else None,
                ev=mark,
            )
        )
    if role == "PLAN" and not page["entities"]:
        page["warnings"].append("No supported door or column symbols.")
    return page


def parse(src, release):
    data = src["pdf"]
    check(data)
    key = digest(data)
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        pages = [parse_page(p, key, release) for p in pdf.pages]
    rows, scope = schedule(src.get("csv"), release)
    return dict(pages=pages, rows=rows, scope=scope, release=release)


def register(a, b):
    def ordered(p):
        pts = sorted(p["anchors"])
        return np.array(
            sorted(pts[:2], key=lambda v: v[1]) + sorted(pts[2:], key=lambda v: v[1])
        )

    if len(a["anchors"]) != 4 or len(b["anchors"]) != 4:
        return dict(ok=False, reason="Four unique control marks required.")
    left, right = ordered(a), ordered(b)
    for pts, p in [(left, a), (right, b)]:
        if np.any(np.ptp(pts, axis=0) < [p["w"] * 0.55, p["h"] * 0.55]):
            return dict(ok=False, reason="Insufficient control coverage.")
    # Fit B → A as a complex similarity, with no reflection or shear.
    z, t = [pts[:, 0] + 1j * pts[:, 1] for pts in (right, left)]
    k = np.vdot(z - z.mean(), t - t.mean()) / np.vdot(z - z.mean(), z - z.mean())
    d = t.mean() - k * z.mean()
    residual = float(max(abs(k * z + d - t)))
    if (
        residual > 1.2
        or not 0.9 < abs(k) < 1.1
        or abs(np.angle(k)) > 0.15
        or abs(d) > 100
    ):
        return dict(
            ok=False,
            reason="Control marks disagree or transform exceeds limits.",
            residual=residual,
        )
    return dict(
        ok=True,
        matrix=list(map(float, [k.real, k.imag, -k.imag, k.real, d.real, d.imag])),
        residual=residual,
        scale=float(abs(k)),
        method="Four-point similarity",
    )


def transform(xy, m):
    a, b, c, d, e, f = m
    x, y = xy
    return [a * x + c * y + e, b * x + d * y + f]
