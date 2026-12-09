import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

async function api(path, opts) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.summary || data.detail || res.statusText);
  return data;
}

const SampleCtx = createContext({ sampleId: "alpha", setSampleId: () => {} });

const NAV = [
  ["/", "样本目录"],
  ["/static", "静态扫读"],
  ["/dynamic", "动态调试迹"],
  ["/debug", "改写断点"],
  ["/payload", "荷载还原"],
  ["/keypoints", "关键点对读"],
  ["/memslice", "内存切片"],
  ["/suite", "抽取合取"],
  ["/dial", "裁决选择"],
  ["/contrast", "失败对照"],
];

function AuthorityBadges({ data }) {
  return (
    <>
      {data?.ok === true && <span className="badge ok">通过</span>}
      {data?.ok === false && <span className="badge bad">未通过</span>}
      {data?.static_failed === true && (
        <span className="badge ok" style={{ marginLeft: 8 }}>
          静态失败面成立
        </span>
      )}
      {data?.arm_label && (
        <span
          className="badge arm"
          style={{ marginLeft: 8 }}
          title={`裁决臂 ${data.active_arm || ""}${data.authority_gen != null ? ` · 依据 gen${data.authority_gen}` : ""}`}
        >
          裁决：{data.arm_label}
          {data.authority_gen != null ? ` · gen${data.authority_gen}` : ""}
        </span>
      )}
      {data?.gdb_present === true && (
        <span className="badge ok" style={{ marginLeft: 8 }}>
          gdb 断点已核对
        </span>
      )}
      {data?.degraded === true && (
        <span className="badge degraded" style={{ marginLeft: 8 }}>
          无 gdb · 台账降级
        </span>
      )}
    </>
  );
}

function Board({ title, data, err, busy, onRefresh, extra }) {
  return (
    <section className="board">
      <div className="toolbar">
        {onRefresh && (
          <button type="button" disabled={busy} onClick={onRefresh}>
            {busy ? "处理中…" : "刷新"}
          </button>
        )}
        {extra}
      </div>
      {err && <p className="err">{err}</p>}
      <div className="badges">
        <AuthorityBadges data={data} />
      </div>
      <h2 style={{ fontFamily: "var(--font-display)", margin: "0.6rem 0 0.4rem" }}>{data?.title || title}</h2>
      <p className="summary">{data?.summary || (busy ? "读取中…" : "暂无数据")}</p>
      {!!data?.lines?.length && (
        <ul className="lines">
          {data.lines.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      )}
      {data?.report && <div className="report">{data.report}</div>}
      {data?.table?.headers && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {data.table.headers.map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(data.table.rows || []).map((row, i) => (
                <tr key={i}>
                  {row.map((cell, j) => (
                    <td key={j}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function useUi(path, deps = []) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api(path);
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [path]);
  useEffect(() => {
    load();
  }, [load, ...deps]);
  return { data, err, busy, load };
}

/* 双裁决臂切换条：两个按钮都是真实写 /api/dial 的拨号操作，
   切换后重载当前页，正文/关键点/对照立即落到另一版片上。 */
function ArmBar({ onChanged }) {
  const [dial, setDial] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const refresh = useCallback(async () => {
    try {
      setDial(await api("/api/dial"));
    } catch (e) {
      setErr(String(e.message || e));
    }
  }, []);
  useEffect(() => {
    refresh();
  }, [refresh]);

  async function pick(arm) {
    setBusy(true);
    setErr("");
    try {
      await api("/api/dial", { method: "POST", body: JSON.stringify({ arm }) });
      await refresh();
      await onChanged?.();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }

  const rows = dial?.table?.rows || [];
  return (
    <span className="arm-bar" role="group" aria-label="还原裁决臂">
      <span className="arm-bar-label">裁决纪律</span>
      {rows.map(([arm, label, mark]) => (
        <button
          key={arm}
          type="button"
          className={mark === "当前" ? "arm-active" : ""}
          aria-pressed={mark === "当前"}
          disabled={busy}
          title={arm}
          onClick={() => pick(arm)}
        >
          {label || arm}
          {mark === "当前" ? " ●" : ""}
        </button>
      ))}
      {err && <span className="err arm-err">{err}</span>}
    </span>
  );
}

function SamplesPage() {
  const { data, err, busy, load } = useUi("/api/samples");
  return (
    <Board
      title="样本目录"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <button
          type="button"
          onClick={async () => {
            await api("/api/rebuild", { method: "POST", body: "{}" });
            load();
          }}
        >
          重新编译样本
        </button>
      }
    />
  );
}

function SamplePage({ endpoint, title }) {
  const { sampleId } = useContext(SampleCtx);
  const { data, err, busy, load } = useUi(`${endpoint}?sample_id=${encodeURIComponent(sampleId)}`, [sampleId]);
  return <Board title={title} data={data} err={err} busy={busy} onRefresh={load} />;
}

/* 带裁决臂切换条的观测页：迹 / 还原 / 关键点 / 对照共用同一拨号口径。 */
function ArmedSamplePage({ endpoint, title }) {
  const { sampleId } = useContext(SampleCtx);
  const { data, err, busy, load } = useUi(
    `${endpoint}?sample_id=${encodeURIComponent(sampleId)}`,
    [sampleId],
  );
  return (
    <Board
      title={title}
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={<ArmBar onChanged={load} />}
    />
  );
}

function RewriteDebugPage() {
  const { sampleId } = useContext(SampleCtx);
  const path = `/api/debug/rewrite?sample_id=${encodeURIComponent(sampleId)}&sessions=2`;
  const { data, err, busy, load } = useUi(path, [sampleId]);
  return (
    <Board
      title="改写断点调试（selfmod_apply_patch）"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <span className="debug-hint">
          有 gdb 时在改写断点反复踩点并核对同 VA 前后片；无 gdb 时自动降级为台账核对
        </span>
      }
    />
  );
}

function DialPage() {
  const { data, err, busy, load } = useUi("/api/dial");
  const arms = data?.table?.rows || [];
  async function pick(arm) {
    await api("/api/dial", { method: "POST", body: JSON.stringify({ arm }) });
    load();
  }
  return (
    <Board
      title="裁决选择"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <>
          {arms.map(([arm, label]) => (
            <button key={arm} type="button" disabled={busy} onClick={() => pick(arm)}>
              选用：{label || arm}
            </button>
          ))}
          <button type="button" disabled={busy} onClick={() => pick(null)}>
            清空
          </button>
        </>
      }
    />
  );
}

function SuitePage() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true);
    setErr("");
    try {
      const d = await api("/api/suite", { method: "POST", body: "{}" });
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Board
      title="抽取合取"
      data={data}
      err={err}
      busy={busy}
      onRefresh={run}
      extra={
        <button type="button" disabled={busy} onClick={run}>
          跑合取
        </button>
      }
    />
  );
}

function Shell({ children }) {
  const { sampleId, setSampleId } = useContext(SampleCtx);
  return (
    <div className="lab">
      <aside className="rail">
        <div className="mark">
          雾载
          <small>静态看不到的正文，放到动态迹里抠出来。还原要对，关键点要对，纯静态必须失败。</small>
        </div>
        <nav>
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="work">
        <div className="topbar">
          <div>
            <h1>动态取证工作台</h1>
            <p>页面只展示摘要、条目和表格，不展示原始结构包。topic-06：同一虚拟地址的两套指令片，由裁决臂决定交付哪一版。</p>
          </div>
          <div className="sample-pick">
            <label htmlFor="sid">当前样本</label>
            <select id="sid" value={sampleId} onChange={(e) => setSampleId(e.target.value)}>
              <option value="alpha">晨雾样本 · 自改指令区</option>
              <option value="beta">夜雾样本 · 从不自改对照</option>
            </select>
          </div>
        </div>
        {children}
      </main>
    </div>
  );
}

export default function App() {
  const [sampleId, setSampleId] = useState("alpha");
  return (
    <SampleCtx.Provider value={{ sampleId, setSampleId }}>
      <Shell>
        <Routes>
          <Route path="/" element={<SamplesPage />} />
          <Route path="/static" element={<SamplePage endpoint="/api/static" title="静态扫读" />} />
          <Route path="/dynamic" element={<ArmedSamplePage endpoint="/api/dynamic" title="动态调试迹" />} />
          <Route path="/debug" element={<RewriteDebugPage />} />
          <Route path="/payload" element={<ArmedSamplePage endpoint="/api/payload" title="荷载还原" />} />
          <Route path="/keypoints" element={<ArmedSamplePage endpoint="/api/keypoints" title="关键点对读" />} />
          <Route path="/memslice" element={<SamplePage endpoint="/api/memslice" title="内存切片" />} />
          <Route path="/suite" element={<SuitePage />} />
          <Route path="/dial" element={<DialPage />} />
          <Route path="/contrast" element={<ArmedSamplePage endpoint="/api/contrast" title="失败对照" />} />
        </Routes>
      </Shell>
    </SampleCtx.Provider>
  );
}
