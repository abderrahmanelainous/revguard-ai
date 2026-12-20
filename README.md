# RevGuard AI

Find changes in engineering drawings and check whether the schedules and specifications agree with the latest revision.

[![Offline checks](https://github.com/abderrahmanelainous/revguard-ai/actions/workflows/check.yml/badge.svg)](https://github.com/abderrahmanelainous/revguard-ai/actions/workflows/check.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-0E685F)
![React 19](https://img.shields.io/badge/React-19-20282F)

[Run locally](#quick-start) · [Sample files](samples/) · [Benchmark results](results.json) · [Mobile view](docs/mobile.png)

![Two revisions of a floor plan with changes marked on the drawings and linked to a list of findings](docs/revision-desk.png)

## From a drawing change to a review decision

A door gets wider on the floor plan. The door schedule still lists the old width. A visual comparison shows where the drawing changed, but the discrepancy only becomes clear when you check the schedule.

RevGuard puts the drawing region, the schedule row and the relevant clause in one review workflow. Each finding retains its source references so another reviewer can trace the decision back to the documents.

### Example from the Harbour sample

Compare [plan A](samples/A.pdf) with [plan B](samples/B.pdf) and the [issue B schedule](samples/B.csv).

| Item | What the documents show | What to review |
| --- | --- | --- |
| D02 width | The plan changes from 900 to 1050 mm. The schedule still says 900 mm. | Which width should the schedule carry? |
| D03 opening | The new plan shows an 850 mm door. The supplied schedule has no D03 row. | Does the schedule need a new entry? |
| D02 fire rating | Clause 08.1 changes from 30 to 60 minutes. The schedule still lists 30. | Which requirement applies to this opening? |
| A-801 | Two pages carry the same sheet number. | Identify the correct sheet before comparing revisions. |

## Review a revision

1. **Load two releases.** Upload a PDF for each issue and its optional CSV schedule, or select **Open sample comparison**.
2. **Inspect the drawings.** Switch between split view and overlay. RevGuard uses four control marks to account for small shifts, rotations and scale changes. If the marks disagree, it disables overlay.
3. **Check the evidence.** Select a finding in the Change Rail to see the source region and text. A second PDF reader and a separate CSV lookup corroborate supported claims. Findings without enough independent evidence stay visible for manual review.
4. **Record a decision.** Approve, reject or correct a finding with a reviewer name and reason. Export a draft JSON register with suggested RFI questions at any time. A reviewed export requires a decision on every finding. Corrections reopen review.

## Quick start

Use Python 3.12 with SQLite FTS5 and Node.js 22. Run these commands from the repository root.

~~~bash
git clone https://github.com/abderrahmanelainous/revguard-ai.git
cd revguard-ai
python -m venv .venv
~~~

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

~~~bash
python -m pip install -r requirements.txt
npm ci
npm run build
python -m backend.server
~~~

Open [the Revision Desk](http://127.0.0.1:8766) and choose **Open sample comparison**. The [API explorer](http://127.0.0.1:8766/docs) is available on the same server.

## Supported documents

RevGuard currently recognizes the drawing conventions in the [sample package](samples/). Start with those files to check whether your exports follow the same conventions.

| Input | Supported format |
| --- | --- |
| Drawings | Two flattened, unencrypted vector PDFs with selectable text. Each file can contain up to 12 pages and 4 MB. Scans require manual review. |
| Sheet identity | Visible labels such as `SHEET A-101`, `REV A` and `DOCUMENT / PLAN`. Other recognized roles are `DETAIL`, `SPEC` and `ADDENDUM`. |
| Symbols | Door labels such as `D02 900 mm T1` beside square outlines, and column tags beside filled rectangles. |
| Written requirements | Numbered `CLAUSE`, `AMEND` and `NOTE` lines. Explicit `REF` labels link related sheets. |
| Door schedule | UTF-8 CSV with header `id,width,unit,fire_min`. Up to 500 rows and 64 KB per release. Metric widths convert to millimetres. Imperial units require review. |

A missing schedule produces a coverage warning. RevGuard only reports an absent row when it has a schedule to search. A missing calibration mark prevents physical measurements.

## How analysis works

| Component | Responsibility |
| --- | --- |
| [Document processing](backend/source.py) | Extract text and paths with pdfplumber, align pages with NumPy and render previews with PDFium. |
| [Comparison and verification](backend/engine.py) | Run the LangGraph workflow, compare entities and clauses, check references and verify claims using pypdf and direct CSV reads. |
| [Local API](backend/server.py) | Store source bytes, findings and decisions in SQLite. Serve page previews, full-text search and review exports through FastAPI. |
| [Revision Desk](desk.tsx) | Display registered drawings, source markers and review history in React and TypeScript. |

### Local data and optional Gemini access

Core analysis runs locally without an API key or model download. The desktop server stores uploaded files and review history in `revguard.db`. Use trusted files, keep the server on loopback and protect the database like the source documents. This single-user application does not provide multiuser authentication or engineering approval.

The optional [Gemini integration](backend/gemini.py) can send a sample clause for interpretation. It checks returned citations against the supplied text. To enable the sample action, set `GEMINI_API_KEY` privately and set both `GEMINI_ENABLED` and `ALLOW_EXTERNAL_AI` to `true` before starting the server. The upload workflow keeps user drawings local.

## What the benchmark measures

The [benchmark](benchmark.py) runs 22 scenarios on each of three generated layouts. Scenarios include a shifted drawing, a moved annotation, a changed opening and a duplicate identifier.

| Method | Cases correctly classified as having or lacking a reportable finding | Expected rule categories recovered |
| --- | ---: | ---: |
| First-page pixel comparison | 57 / 66 | — |
| All candidate findings | 66 / 66 | 102 / 102 |
| Independently corroborated findings only | 36 / 66 | 51 / 102 |

A column can change size without any change to its text label. The geometry check detects that difference, while the second text reader cannot confirm it. This is why the desk keeps uncorroborated findings available for review.

The [full results](results.json) count each rule category once per document pair. All layouts share a template. These scores do not measure individual symbol accuracy, marker placement or performance on unfamiliar drawings.

### Reproduce the checks

~~~bash
python -m pytest -q
python -m ruff check backend test_desk.py benchmark.py
npm test
npm run build
python benchmark.py
~~~
