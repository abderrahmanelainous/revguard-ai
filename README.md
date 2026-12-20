# RevGuard AI

**Compare engineering drawings and trace each discrepancy back to the source.**

[![Offline checks](https://github.com/abderrahmanelainous/revguard-ai/actions/workflows/check.yml/badge.svg)](https://github.com/abderrahmanelainous/revguard-ai/actions/workflows/check.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-0E685F)
![React 19](https://img.shields.io/badge/React-19-20282F)
![Offline first](https://img.shields.io/badge/Analysis-offline_first-0E685F)

[Quick start](#quick-start) · [Sample drawings](samples/) · [Benchmark data](results.json) · [Mobile preview](docs/mobile.png)

![The Revision Desk comparing two floor plans with linked findings](docs/revision-desk.png)

## What changed on sheet A-101?

Door **D02** grew from 900 to 1050 mm, but the schedule still says 900 mm. The revised plan also shows **D03**, which has no schedule row. RevGuard flags both conflicts and lets a reviewer inspect the drawing, read the CSV evidence and record a decision.

| Stage | What the reviewer sees |
| --- | --- |
| Compare | Paired drawings, registered overlays and numbered source markers |
| Verify | Independent text checks, schedule rows, references and unresolved ambiguities |
| Report | Reviewer decisions, corrections, draft RFI questions and a gated JSON export |

The demo uses fictional vector PDFs and CSVs. The core comparison runs locally without a model download or API key. Gemini is optional for interpreting a sample clause.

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

## Evaluation at a glance

| Method | Correct case classifications | Rule categories recovered |
| --- | ---: | ---: |
| First-page pixel difference | 57 / 66 | — |
| All candidates | 66 / 66 | 102 / 102 |
| Independently corroborated only | 36 / 66 | 51 / 102 |

The 66 synthetic cases share a drawing template. Scores count rule categories per pair. They do not measure localization accuracy or performance on real projects. Uncorroborated findings remain available for manual review.

> **Scope** · Single-user portfolio prototype for trusted files. It does not certify engineering safety or compliance. Keep the server on loopback and use a private tunnel for remote development.

## Three-minute demo

1. **0–60 s** Open the sample or upload samples/A.pdf and B.pdf with the matching CSVs. In Compare inspect A-101. Toggle Overlay to factor out rotation, scale and translation. A-201 is a control with no detected entity delta.
2. **60–120 s** Click the D02 width row. Follow 900 → 1050 mm to the B schedule, which still declares 900 mm. Select D03 to see the actual searched row scope. Inspect the A-801 duplicate and the S-100 fire clause. In Verify search D02.
3. **120–180 s** Enter a reviewer and reason. Correct a finding and review it again. Open Report for the audit trail and draft RFI JSON. Reviewed JSON requires a nonempty set with each finding approved or rejected. Corrections and reopening block new reviewed exports. Existing downloads cannot be revoked.

## Input contract

Use trusted, native, flattened PDF exports only. Maximum 4,000,000 bytes and 12 pages per release. Visible title tokens include SHEET A-101, REV A, DOCUMENT / PLAN, SPEC, DETAIL or ADDENDUM. Use the samples as the drafting convention. Four filled 8 pt corner marks support similarity registration, with residual at most 1.2 pt. Door labels such as D02 900 mm T1 must sit by square outlines. Column tags match small filled rectangles. Calibration uses a CAL n mm label and a scale line. Missing scale suppresses physical measurements. Text comparison uses numbered CLAUSE, AMEND and NOTE lines. Explicit REF tokens create links. Optional UTF-8 A-601 CSV has header id,width,unit,fire_min with up to 500 rows and 64 KB. Metric units convert to mm. Imperial dimensions trigger manual handling. The width, movement and size settings REV_WIDTH_TOL_MM, REV_MOVE_PT and REV_SIZE_PT default to 0, 6 and 1 and are recorded in runs.

## Components and boundaries

- backend/source.py validates PDFs, extracts pdfplumber words and paths, fits registration with NumPy, hashes source bytes and renders inert PDFium previews. Coordinates are top-left page points. backend/samples.py generates the original fictional files.
- backend/engine.py runs LangGraph ingestion, comparison, verification and optional advice. Only supported checks with alternate pypdf readings or a fresh CSV lookup get corroborated. Shapes, sheet ambiguity and weak evidence stay manual. Dependency edges record plan, reference, schedule and requirement relationships.
- backend/server.py provides FastAPI, SQLAlchemy with SQLite WAL, an initial idempotent schema migration, a single worker, restart recovery without cloud retries, FTS5 search, checks on review versions, audit and export. One job is the isolation boundary. Identical bytes and settings reuse a job. Use one process. Thirty jobs per DB. REV_DB selects another local file. Stop the server before archiving a database with its WAL and SHM files. Protect them like the originals. For generated-only cleanup after tests stop the test server and remove only its disposable fixtures directory. Keep real DB files.
- desk.tsx and desk.css provide the React, TanStack Query and Tailwind workspace. SVG coordinates use the original viewBox and registered matrix. The inspector collapses to a modal on small screens. Keyboard users can select findings through the rail.
- backend/gemini.py implements opt-in Gemini SDK calls with schema validation and exact citation checks. Provide GEMINI_API_KEY via a private process secret, then use ./run.ps1 -Smoke for a synthetic sentence or -Cloud to enable the sample-only clause button. On Linux set GEMINI_ENABLED and ALLOW_EXTERNAL_AI to true as well. GEMINI_MODEL is configurable. One attempt per enabled demo, no automatic retries. No upload egress to Gemini. Keep third-party tracing disabled. No live usage, model access, billing or quota verified. If a key was disclosed rotate it and keep the replacement out of chat.

## Measured results and limits

Run python -m pytest -q (12 passed), python -m ruff check backend test_desk.py benchmark.py, python -m ruff format --check backend test_desk.py benchmark.py, npm test (2 passed), npm run build (strict tsc and Vite passed) and python benchmark.py. Browser smoke uses node smoke.mjs with Chrome and a fresh disposable REV_DB on port 8766. Copy the four sample files into fixtures first. This test writes a synthetic review. It passed upload, split/overlay, correction, search and draft download. It checked page overflow and inspector opening at 1440×900, 1280×800, 1024×768 and 390×844. Screenshots are in docs/. CI configuration is present. Hosted CI and clean-environment installation were not exercised.

results.json includes all 66 comparisons, 22 mutations across seeds 811, 1409 and 2833 disjoint from development. The inference graph sees only PDF and CSV bytes. The scorer counts rule categories per pair, collapsing repeated hits. It does not measure location accuracy, entity counts or recall on unseen drafting conventions. All layouts share a template. The full candidate set yielded 102 true positives, zero false positives and zero misses. Keeping only corroborated categories yielded 51 true positives and 51 misses. For example a column resize has a vector delta without independent text evidence. It stays visible for review. Binary presence of any expected category was correct for 66/66 candidate sets, 36/66 corroborated-only sets and 57/66 simple first-page pixel comparisons. The baseline reacts to harmless translation. These figures do not establish industrial accuracy.

Remaining work includes three-release lineage, OCR, arbitrary CAD conventions, robust general sheet matching, richer graph inference, independent geometric confirmation, isolated parser resource limits, multiuser auth, Alembic history, multimodal workflow evaluation, a full evaluation UI and PDF reports. Search returns extracts, not generated answers. Use only trusted files on a private workstation. Review decisions are local assertions with a typed name. No external action is taken.

## Interview prompts

- Why separate candidate generation and corroboration? Unsupported verification remains visible, preserving recall and showing which claims need a human.
- Why similarity registration? Four controls remove mild drafting transforms without allowing unconstrained deformation to conceal a change.
- Where can the system fail? Repeated IDs, scans and unfamiliar symbols can defeat matching. Expand with independently annotated layouts and per-entity localization metrics before field trials.

## Dependencies

Consult package-lock.json and dependencies.lock. Installed metadata identifies FastAPI, SQLAlchemy and LangGraph as MIT, google-genai as Apache-2.0, pypdf as BSD-3-Clause and ReportLab as BSD. PDFium and its wrapper have separate third-party notices. Review all bundled notices and upstream licenses before distribution. This is a private development package, with no licensing or production certification.
