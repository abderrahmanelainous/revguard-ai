import React, { useState as state, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import { approved, project } from "./mapping";
import "./desk.css";

type Key = "A" | "B";
type Ev = {
  release: Key;
  sheet: string;
  page: number;
  box: number[] | null;
  symbol?: number[];
  quote: string;
  doc: string;
  id: string;
  method: string;
  row?: number;
  rev: string;
};
type Issue = {
  id: number;
  target: string;
  rule: string;
  message: string;
  evidence: Ev[];
  status: string;
  verification: string;
  check: string;
  version?: number;
  correction?: string;
};
type Sheet = {
  id: string;
  before?: number;
  after?: number;
  state: string;
  registration?: { ok: boolean; matrix: number[]; residual: number };
};
type Job = {
  id: string;
  state: string;
  error?: string;
  issues: Issue[];
  sheets: Sheet[];
  edges: string[][];
  ai: { state: string; calls: number; proposal?: { quote: string } };
  parsed: Record<
    Key,
    {
      pages: {
        w: number;
        h: number;
        rev: string;
        title: string;
        factor: number;
      }[];
    }
  >;
  audit: {
    actor: string;
    status: string;
    note: string;
    item: number;
    stamp: number;
  }[];
};
const client = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});
async function api<T>(url: string, body?: FormData | object): Promise<T> {
  const form = body instanceof FormData;
  const r = await fetch(
    "/api/" + url,
    body
      ? {
          method: "POST",
          headers: form
            ? { "X-RevGuard": "desk" }
            : { "Content-Type": "application/json", "X-RevGuard": "desk" },
          body: form ? body : JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok)
    throw Error(
      r.status === 409
        ? "Run limit or stale review. Refresh the desk."
        : "Request failed (" + r.status + "). Check inputs.",
    );
  return r.json();
}
const keys: Key[] = ["A", "B"];
function Desk() {
  const [id, setId] = state(localStorage.run || ""),
    [stage, go] = state(id ? "Compare" : "Documents"),
    [error, err] = state("");
  const [idx, pick] = state(0),
    [selected, select] = state(0),
    [zoom, scale] = state(1),
    [overlay, mix] = state(false),
    [rail, expand] = state(true),
    [filter, choose] = state("All"),
    [side, tab] = state<Key>("B"),
    [sync, link] = state(true);
  const [q, ask] = state(""),
    [actor, name] = state(""),
    [note, write] = state("");
  const base = "jobs/" + id;
  const history = useQuery({
    queryKey: ["history"],
    queryFn: () => api<Job[]>("jobs"),
  });
  const provider = useQuery({
    queryKey: ["health"],
    queryFn: () => api<{ enabled: boolean }>("health"),
  });
  const job = useQuery({
    queryKey: [base],
    enabled: !!id,
    queryFn: () => api<Job>(base),
    refetchInterval: (x) =>
      ["ready", "failed"].includes(x.state.data?.state || "") ? false : 650,
  });
  const search = useQuery({
    queryKey: [base, q],
    enabled: !!id && !!q,
    queryFn: () =>
      api<{ release: Key; page: number; excerpt: string }[]>(
        base + "/search?q=" + encodeURIComponent(q),
      ),
  });
  const d = job.data,
    ready = d?.state === "ready",
    s = d?.sheets?.[idx],
    items = d?.issues || [],
    i = items.find((v) => v.id === selected);
  const panes = useRef<Record<string, HTMLDivElement | null>>({});
  const panel = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (i && stage === "Compare") {
      if (matchMedia("(max-width:1100px)").matches) panel.current?.showModal();
      else panel.current?.show();
    }
  }, [i, stage]);
  function sheet(n: number) {
    pick(n);
    select(0);
    mix(false);
    scale(1);
    write("");
  }
  function open(run: string) {
    setId(run);
    choose("All");
    localStorage.run = run;
    sheet(0);
    go("Compare");
    err("");
    history.refetch();
  }
  async function submit(path: string, data: FormData | object = {}) {
    try {
      open((await api<{ id: string }>(path, data)).id);
    } catch (e) {
      err(String(e));
    }
  }
  function focus(v: Issue) {
    let e = v.evidence.find((e) => e.symbol) || v.evidence.find((e) => e.page);
    sheet(
      Math.max(
        0,
        d!.sheets.findIndex((s) => s.id === e?.sheet),
      ),
    );
    select(v.id);
    tab(v.evidence.some((e) => e.page && e.release === "B") ? "B" : "A");
    go("Compare");
  }
  async function decide(status: string) {
    try {
      await api(base + "/review/" + selected, {
        status,
        actor,
        note,
        version: i?.version || 0,
      });
      await job.refetch();
      write("");
      err("");
      select(0);
    } catch (e) {
      err(String(e));
      job.refetch();
    }
  }
  function region() {
    scale(2.6);
    requestAnimationFrame(() => {
      for (let k of keys) {
        let el = panes.current[k],
          v = i?.evidence.find(
            (e) =>
              e.release === k &&
              e.box &&
              (!["added", "deleted"].includes(i.rule) || e.symbol),
          );
        if (!el || !v?.box) continue;
        let p = d!.parsed[k].pages[v.page - 1];
        el.scrollLeft =
          (el.scrollWidth * v.box[0]) / p.w - el.clientWidth * 0.4;
        el.scrollTop =
          (el.scrollHeight * v.box[1]) / p.h - el.clientHeight * 0.45;
      }
    });
  }
  function pane(k: Key) {
    let page = k === "A" ? s?.before : s?.after,
      p = page && d?.parsed[k].pages[page - 1],
      reg = s?.registration;
    const url = (r: Key, n: number) => "/api/" + base + "/page/" + r + "/" + n;
    return (
      <section
        key={k}
        className={"pane " + (side === k || overlay ? "shown" : "")}
      >
        <h3>
          {overlay
            ? "Registered overlay"
            : k === "A"
              ? "Before · A"
              : "After · B"}{" "}
          <small>
            {p ? "Rev " + p.rev + "  /  p. " + page : "No counterpart"}
          </small>
        </h3>
        <div
          className="scroll"
          ref={(el) => {
            panes.current[k] = el;
          }}
          onScroll={(e) => {
            let a = e.currentTarget,
              b = panes.current[k === "A" ? "B" : "A"];
            if (sync && b && b.clientWidth && a.clientWidth) {
              b.scrollLeft = a.scrollLeft;
              b.scrollTop = a.scrollTop;
            }
          }}
        >
          {p && page ? (
            <svg
              role="img"
              aria-label={k + " drawing page " + page}
              viewBox={"0 0 " + p.w + " " + p.h}
              style={{
                width:
                  "min(" +
                  zoom * 100 +
                  "%, " +
                  (zoom * 100 * p.w) / p.h +
                  "cqh)",
              }}
            >
              <image href={url(k, page)} width={p.w} height={p.h} />
              {overlay && reg?.ok && s?.after && (
                <image
                  href={url("B", s.after)}
                  width={d!.parsed.B.pages[s.after - 1].w}
                  height={d!.parsed.B.pages[s.after - 1].h}
                  opacity=".54"
                  transform={"matrix(" + project(reg.matrix, 1, 1) + ")"}
                />
              )}
              {items.flatMap((v) =>
                v.evidence
                  .filter(
                    (e) =>
                      e.page &&
                      e.box &&
                      (!["added", "deleted"].includes(v.rule) || e.symbol) &&
                      ((e.release === k && e.page === page) ||
                        (overlay &&
                          e.release === "B" &&
                          e.page === s?.after)) &&
                      (!i || v.id === selected) &&
                      !(v.rule === "reference" && e !== v.evidence[0]),
                  )
                  .map((e) => {
                    let [x, y, x2, y2] = e.symbol || e.box!;
                    return (
                      <g
                        key={v.id + e.id}
                        transform={
                          overlay && e.release === "B" && reg?.ok
                            ? "matrix(" + reg.matrix.join(",") + ")"
                            : undefined
                        }
                        onClick={() => focus(v)}
                        style={{ cursor: "pointer" }}
                      >
                        <title>{v.target + " " + v.message}</title>
                        <rect
                          x={x - 4}
                          y={y - 4}
                          width={x2 - x + 8}
                          height={y2 - y + 8}
                          fill="#db6c1911"
                          stroke="#b14a12"
                          strokeWidth="2"
                        />
                        <circle cx={x - 4} cy={y - 4} r="11" fill="#a44212" />
                        <text
                          x={x - 4}
                          y={y}
                          textAnchor="middle"
                          fontSize="13"
                          fill="white"
                        >
                          {v.id}
                        </text>
                      </g>
                    );
                  }),
              )}
            </svg>
          ) : (
            <p>No source page in release {k}.</p>
          )}
        </div>
      </section>
    );
  }
  const list = items.filter(
    (v) =>
      filter === "All" ||
      (filter === "Open" ? !approved([v]) : filter === v.rule),
  );
  function rows() {
    return list.map((v) => (
      <button
        key={v.id}
        className={"row " + (i === v ? "active" : "")}
        onClick={() => focus(v)}
      >
        <b>
          {String(v.id).padStart(2, "0")}　{v.target}
        </b>
        <span>
          {v.rule} · {v.evidence[0]?.sheet}
        </span>
        <span>{v.message}</span>
        <small>
          {v.status} / {v.verification}
        </small>
      </button>
    ));
  }
  return (
    <>
      <header>
        <strong>
          <em>R</em> RevGuard
        </strong>
        <nav>
          {["Documents", "Compare", "Verify", "Report"].map((t) => (
            <button
              key={t}
              disabled={!id && t !== "Documents"}
              className={stage === t ? "current" : ""}
              onClick={() => {
                go(t);
                select(0);
                choose("All");
              }}
            >
              {t}
            </button>
          ))}
        </nav>
        <small>
          {provider.data?.enabled ? "Cloud opt-in available" : "Local analysis"}
        </small>
      </header>
      {error && <p role="alert">{error}</p>}
      {stage === "Documents" ? (
        <main className="paper">
          <small>REVGUARD　 /　 THE REVISION DESK</small>
          <h1>Compare two releases</h1>
          <p>
            Use flattened vector PDFs with visible sheet IDs and supported door
            symbols. Optional CSV schedules use id,width,unit,fire_min.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              let form = new FormData(e.currentTarget);
              for (let k of keys)
                if (!(form.get("rows" + k) as File).size)
                  form.delete("rows" + k);
              submit("upload", form);
            }}
          >
            <div className="grid gap-4 md:grid-cols-2">
              {keys.map((k) => (
                <fieldset key={k}>
                  <h2>Issue {k}</h2>
                  <label>
                    Drawing set · PDF
                    <input name={k} type="file" required accept=".pdf" />
                  </label>
                  <label>
                    Schedule · CSV
                    <input name={"rows" + k} type="file" accept=".csv" />
                  </label>
                </fieldset>
              ))}
            </div>
            <button className="primary">Compare releases →</button>
          </form>
          <h2>Harbour municipal works</h2>
          <button onClick={() => submit("demo")}>
            Open sample comparison
          </button>{" "}
          <a href="/api/samples">Download sample files</a>
          {provider.data?.enabled && (
            <button onClick={() => submit("demo?cloud=true")}>
              Send one sample clause to Gemini
            </button>
          )}
          <h2>Local history</h2>
          {history.data?.map((r) => (
            <button key={r.id} onClick={() => open(r.id)}>
              {r.id.slice(0, 8)} · {r.state}
            </button>
          ))}
        </main>
      ) : !ready || !d || !s ? (
        <main className="paper" role="status">
          {d?.error ||
            job.error?.message ||
            "Reading drawings and checking evidence…"}{" "}
          <button onClick={() => go("Documents")}>Documents</button>
        </main>
      ) : stage === "Compare" ? (
        <main className="desk">
          <div className="bar">
            <b>The Revision Desk</b>
            <small> A → B　/　{d.id.slice(0, 8)}</small>
            <select
              aria-label="Sheet"
              value={idx}
              onChange={(e) => sheet(+e.target.value)}
            >
              {d.sheets.map((v, n) => (
                <option key={v.id} value={n}>
                  {v.id} · {v.state}
                </option>
              ))}
            </select>
            <span className="grow" />
            <button
              onClick={() => mix(false)}
              className={!overlay ? "active" : ""}
            >
              Split
            </button>
            <button
              disabled={!s.registration?.ok}
              className={overlay ? "active" : ""}
              onClick={() => mix(true)}
            >
              Overlay
            </button>
            <button onClick={() => link(!sync)}>
              Sync {sync ? "on" : "off"}
            </button>
            <button onClick={() => scale(Math.max(1, zoom - 0.25))}>−</button>
            <button onClick={() => scale(1)}>
              Fit {Math.round(zoom * 100)}%
            </button>
            <button onClick={() => scale(Math.min(5, zoom + 0.25))}>+</button>
            <button
              className="mobile"
              onClick={() => tab(side === "A" ? "B" : "A")}
            >
              Show {side === "A" ? "after" : "before"}
            </button>
          </div>
          <div className="workspace">
            <div className="drawings">
              {overlay ? pane("A") : keys.map(pane)}
            </div>
            {i && (
              <dialog ref={panel} onCancel={() => select(0)}>
                <button className="float-right" onClick={() => select(0)}>
                  Close
                </button>
                <small>
                  FINDING {i.id} / {i.rule}
                </small>
                <h2>{i.target}</h2>
                <p>{i.message}</p>
                <b>
                  {i.verification} · {i.status}
                </b>
                <p>{i.check}</p>
                {i.correction && <p>Correction · {i.correction}</p>}
                {i.evidence.map((e) => (
                  <details open key={e.id}>
                    <summary>
                      {e.release} · {e.sheet} ·{" "}
                      {e.page ? "p. " + e.page : "CSV " + (e.row || "scope")}
                    </summary>
                    <p>{e.quote}</p>
                    <small>
                      {e.method} / {e.doc.slice(0, 12)}
                    </small>
                  </details>
                ))}
                {i.evidence.some((e) => e.box) && (
                  <button onClick={region}>Zoom to source</button>
                )}
                <label>
                  Reviewer
                  <input value={actor} onChange={(e) => name(e.target.value)} />
                </label>
                <label>
                  Reason or correction
                  <textarea
                    value={note}
                    onChange={(e) => write(e.target.value)}
                  />
                </label>
                {["approved", "rejected", "corrected", "pending"].map(
                  (v, n) => (
                    <button
                      key={v}
                      disabled={!actor.trim() || !note.trim()}
                      onClick={() => decide(v)}
                    >
                      {["Approve", "Reject", "Correct", "Reopen"][n]}
                    </button>
                  ),
                )}
              </dialog>
            )}
          </div>
          <div className="bar">
            <button onClick={() => expand(!rail)}>
              {rail ? "▾" : "▸"}　Change Rail　{list.length}
            </button>
            <select
              aria-label="Filter"
              value={filter}
              onChange={(e) => choose(e.target.value)}
            >
              {["All", "Open", ...new Set(items.map((v) => v.rule))].map(
                (t) => (
                  <option key={t}>{t}</option>
                ),
              )}
            </select>
            <span className="grow" />
            <small>
              ● Source marker　/　
              {s.registration?.ok
                ? "Aligned · " + s.registration.residual.toFixed(3) + " pt"
                : "Overlay unavailable"}
            </small>
          </div>
          {rail && (
            <section className="rail">
              {rows()}
              {!list.length && (
                <p>
                  No matching findings. Coverage is limited to supported symbols
                  and text.
                </p>
              )}
            </section>
          )}
        </main>
      ) : stage === "Verify" ? (
        <main className="paper">
          <h1>Verification ledger</h1>
          <p>
            Gemini · {d.ai.state} · {d.ai.calls} calls　{d.ai.proposal?.quote}
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(String(new FormData(e.currentTarget).get("q")));
            }}
          >
            <input
              aria-label="Search PDFs"
              placeholder="Find source text"
              name="q"
            />
            <button>Search PDFs</button>
          </form>
          {search.data?.map((r) => (
            <p key={r.release + r.page}>
              {r.release} p.{r.page} · {r.excerpt}
            </p>
          ))}
          <h2>Dependencies</h2>
          {d.edges.map((edge, n) => (
            <button
              key={n}
              onClick={() => {
                sheet(
                  Math.max(
                    0,
                    d.sheets.findIndex((v) => v.id === edge[0]),
                  ),
                );
                go("Compare");
              }}
            >
              {edge.join(" → ")}
            </button>
          ))}
          <h2>Findings</h2>
          {rows()}
        </main>
      ) : (
        <main className="paper">
          <h1>Issue register</h1>
          <p>
            {items.filter((v) => !approved([v])).length} open · Decision support
            only. No engineering approval.
          </p>
          <a href={"/api/" + base + "/export"}>Draft JSON + RFI questions</a>　
          {approved(items) && (
            <a href={"/api/" + base + "/export?reviewed=true"}>Reviewed JSON</a>
          )}
          <h2>Review trail</h2>
          {d.audit.map((a, n) => (
            <p key={n}>
              {new Date(a.stamp * 1000).toLocaleString()} · #{a.item} ·{" "}
              {a.actor} · {a.status} — {a.note}
            </p>
          ))}
          {rows()}
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <Desk />
  </QueryClientProvider>,
);
