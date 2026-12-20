"""Scorer only. The graph receives documents, never case names."""

import json
from pathlib import Path

from PIL import ImageChops

from backend.engine import analyze
from backend.samples import package
from backend.source import render

truth = {
    "identical": "",
    "transform": "",
    "translate": "",
    "annotation": "",
    "add": "added missing",
    "delete": "deleted",
    "width": "width mismatch",
    "same_rev": "width mismatch revision",
    "units": "width ambiguous schedule",
    "consistent": "width schedule",
    "duplicate": "ambiguous",
    "duplicate_sheet": "ambiguous",
    "bad": "alignment",
    "scale": "scale",
    "renumber": "renumber",
    "column": "resize",
    "move": "move",
    "tag": "type",
    "insert_sheet": "sheet",
    "remove_sheet": "sheet",
    "addendum": "sheet clause",
    "demo": "added width mismatch missing ambiguous sheet clause fire reference",
}


def score():
    results = []
    for seed in [811, 1409, 2833]:
        for case, expected in truth.items():
            files = package(seed, case)
            r = analyze(dict(zip("AB", files)))
            all_rules = {i["rule"] for i in r["issues"]}
            checked = {
                i["rule"] for i in r["issues"] if i["verification"] == "corroborated"
            }
            baseline = bool(
                ImageChops.difference(
                    *[render(v["pdf"], 1, 0.5) for v in files]
                ).getbbox()
            )
            results.append(
                dict(
                    seed=seed,
                    case=case,
                    expected=expected.split(),
                    actual=sorted(all_rules),
                    verified=sorted(checked),
                    pixel=baseline,
                )
            )
    summary = {}
    for mode in ["actual", "verified"]:
        tp = fp = fn = 0
        for row in results:
            a, b = set(row["expected"]), set(row[mode])
            tp += len(a & b)
            fp += len(b - a)
            fn += len(a - b)
        summary[mode] = dict(
            tp=tp, fp=fp, fn=fn, precision=tp / (tp + fp), recall=tp / (tp + fn)
        )
    for mode in ["pixel", "actual", "verified"]:
        summary[mode + "_binary"] = [
            sum(bool(r[mode]) == bool(r["expected"]) for r in results),
            len(results),
        ]
    print(summary)
    Path("results.json").write_text(
        json.dumps(dict(summary=summary, runs=results), indent=2)
    )


if __name__ == "__main__":
    score()
