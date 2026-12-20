import argparse
import io
import json
import os
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, event
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import engine, gemini, samples, source

db = create_engine(
    "sqlite:///" + os.getenv("REV_DB", "revguard.db"), connect_args={"timeout": 10}
)


@event.listens_for(db, "connect")
def setup(c, _):
    c.execute("pragma foreign_keys=on")
    c.execute("pragma journal_mode=wal")
    c.row_factory = __import__("sqlite3").Row


def migrate():
    with db.begin() as c:
        for sql in [
            "create table if not exists jobs(id text primary key,created real,state text,result text,cloud integer)",
            "create table if not exists docs(job references jobs(id),release text,kind text,bytes blob,primary key(job,release,kind))",
            "create table if not exists audit(job references jobs(id),item integer,actor text,status text,note text,stamp real)",
            "create virtual table if not exists search using fts5(job UNINDEXED,release UNINDEXED,page UNINDEXED,body)",
            "pragma user_version=1",
        ]:
            c.exec_driver_sql(sql)


def get(c, j):
    r = c.exec_driver_sql("select * from jobs where id=?", (j,)).mappings().first()
    if not r:
        raise HTTPException(404, "Unknown run")
    return r


def run(j):
    with db.begin() as c:
        if not c.exec_driver_sql(
            "update jobs set state='running' where id=? and state='queued'", (j,)
        ).rowcount:
            return
        files = {"A": {}, "B": {}}
        for k, t, b in c.exec_driver_sql(
            "select release,kind,bytes from docs where job=?", (j,)
        ):
            files[k][t] = b
        cloud = get(c, j)["cloud"]
    try:
        result = engine.analyze(files, bool(cloud))
        with db.begin() as c:
            for k, d in result["parsed"].items():
                for p in d["pages"]:
                    c.exec_driver_sql(
                        "insert into search values(?,?,?,?)",
                        (j, k, p["page"], p["text"]),
                    )
            c.exec_driver_sql(
                "update jobs set state='ready',result=? where id=?",
                (json.dumps(result), j),
            )
    except Exception as e:
        with db.begin() as c:
            c.exec_driver_sql(
                "update jobs set state='failed',result=? where id=?",
                (
                    json.dumps(
                        {
                            "error": str(e)[:150]
                            if type(e) is ValueError
                            else "Cannot process package. Check PDF and CSV format."
                        }
                    ),
                    j,
                ),
            )


@asynccontextmanager
async def lifespan(app):
    migrate()
    stop = threading.Event()
    with db.begin() as c:
        c.exec_driver_sql(
            "update jobs set state='queued',cloud=0 where state='running'"
        )

    def work():
        while not stop.wait(0.25):
            with db.connect() as c:
                j = c.exec_driver_sql(
                    "select id from jobs where state='queued' order by created limit 1"
                ).scalar()
            if j:
                run(j)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    yield
    stop.set()
    t.join(3)
    db.dispose()


app = FastAPI(title="RevGuard", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def guard(req: Request, next):
    if req.method == "POST":
        if req.headers.get("x-revguard") != "desk":
            return Response(status_code=403)
        if (
            not req.headers.get("content-length", "").isdigit()
            or int(req.headers["content-length"]) > 8200000
        ):
            return Response(status_code=413)
    r = await next(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Frame-Options"] = "DENY"
    return r


@app.get("/api/health")
def health():
    return gemini.status()


@app.get("/api/jobs")
def history():
    with db.connect() as c:
        return [
            dict(r)
            for r in c.exec_driver_sql(
                "select id,state,created from jobs order by created desc"
            ).mappings()
        ]


def submit(files, cloud=False):
    j = source.digest(
        json.dumps(
            [
                source.VERSION,
                engine.RULES,
                cloud,
                [
                    (k, t, source.digest(v))
                    for k, d in files.items()
                    for t, v in sorted(d.items())
                ],
            ]
        ).encode()
    )[:24]
    with db.begin() as c:
        c.exec_driver_sql("begin immediate")
        if not c.exec_driver_sql("select 1 from jobs where id=?", (j,)).scalar():
            if c.exec_driver_sql("select count(*) from jobs").scalar() >= 30:
                raise HTTPException(409, "Local run limit reached")
            c.exec_driver_sql(
                "insert into jobs values(?,?, 'queued',null,?)", (j, time.time(), cloud)
            )
            for k, d in files.items():
                for t, v in d.items():
                    c.exec_driver_sql("insert into docs values(?,?,?,?)", (j, k, t, v))
    return {"id": j}


@app.post("/api/demo")
def demo(cloud: bool = False):
    return submit(
        dict(zip("AB", samples.package())), cloud and gemini.status()["enabled"]
    )


@app.get("/api/samples")
def sample():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, d in zip("AB", samples.package()):
            for t, v in d.items():
                z.writestr(k + "." + t, v)
    return Response(
        b.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=Harbour.zip"},
    )


@app.post("/api/upload")
def upload(
    A: UploadFile,
    B: UploadFile,
    rowsA: UploadFile | None = None,
    rowsB: UploadFile | None = None,
):
    files = {}
    for k, p, r in zip("AB", [A, B], [rowsA, rowsB]):
        if p.size > source.MAX or (r and r.size > 64000):
            raise HTTPException(413, "File too large")
        files[k] = {"pdf": p.file.read()}
        if r:
            files[k]["csv"] = r.file.read()
    return submit(files)


@app.get("/api/jobs/{j}")
def detail(j: str):
    with db.connect() as c:
        r = dict(get(c, j))
        r.update(json.loads(r.pop("result") or "{}"))
        r["audit"] = [
            dict(row)
            for row in c.exec_driver_sql(
                "select * from audit where job=? order by rowid", (j,)
            ).mappings()
        ]
        return r


@app.get("/api/jobs/{j}/page/{k}/{page}")
def preview(j: str, k: str, page: int):
    with db.connect() as c:
        r = get(c, j)
        if (
            r["state"] != "ready"
            or k not in ("A", "B")
            or not 1 <= page <= len(json.loads(r["result"])["parsed"][k]["pages"])
        ):
            raise HTTPException(404)
        b = c.exec_driver_sql(
            "select bytes from docs where job=? and release=? and kind='pdf'", (j, k)
        ).scalar()
    return Response(source.png(source.render(b, page)), media_type="image/png")


@app.get("/api/jobs/{j}/search")
def search(j: str, q: str):
    import re

    words = re.findall(r"\w+", q[:120])
    if not words:
        return []
    with db.connect() as c:
        get(c, j)
        return [
            dict(r)
            for r in c.exec_driver_sql(
                "select release,page,snippet(search,3,'[',']','…',20) as excerpt from search where job=? and search match ? order by rank limit 10",
                (j, " AND ".join('"' + w + '"' for w in words)),
            ).mappings()
        ]


class Review(BaseModel):
    actor: str = Field(min_length=1, max_length=60)
    note: str = Field(min_length=1, max_length=500)
    status: Literal["approved", "rejected", "corrected", "pending"]
    version: int


@app.post("/api/jobs/{j}/review/{item}")
def review(j: str, item: int, r: Review):
    if not r.actor.strip() or not r.note.strip():
        raise HTTPException(422, "Reviewer and reason required")
    with db.begin() as c:
        c.exec_driver_sql("begin immediate")
        data = json.loads(get(c, j)["result"] or "{}")
        if not 1 <= item <= len(data.get("issues", [])):
            raise HTTPException(404)
        i = data["issues"][item - 1]
        if i.get("version", 0) != r.version:
            raise HTTPException(409, "Refresh stale decision")
        i.update(version=r.version + 1, status=r.status)
        if r.status == "corrected":
            i["correction"] = r.note
        c.exec_driver_sql(
            "insert into audit values(?,?,?,?,?,?)",
            (j, item, r.actor, r.status, r.note, time.time()),
        )
        c.exec_driver_sql("update jobs set result=? where id=?", (json.dumps(data), j))
    return {"status": r.status}


@app.get("/api/jobs/{j}/export")
def export(j: str, reviewed: bool = False):
    d = detail(j)
    if d["state"] != "ready" or (
        reviewed
        and (
            not d["issues"]
            or any(i["status"] not in ("approved", "rejected") for i in d["issues"])
        )
    ):
        raise HTTPException(409, "Resolve all issues first")
    label = "REVIEWED" if reviewed else "DRAFT - unresolved findings possible"
    for i in d["issues"]:
        if i["status"] != "rejected":
            i["draft_rfi"] = (
                f"Please clarify {i['target']} in issue B. {i.get('correction', i['message'])}. Which document should be revised?"
            )
    return Response(
        json.dumps(
            {
                "label": label,
                "scope": "Decision support only. No engineering approval.",
                **d,
            },
            indent=2,
        ),
        media_type="application/json",
        headers={
            "Content-Disposition": f"attachment; filename=RevGuard-{label.split()[0]}-{j}.json"
        },
    )


if Path("dist").exists():
    app.mount("/", StaticFiles(directory="dist", html=True))
if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8766)
    uvicorn.run(app, host="127.0.0.1", port=parser.parse_args().port)
