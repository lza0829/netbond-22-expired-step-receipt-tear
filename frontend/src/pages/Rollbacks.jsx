import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Rollbacks() {
  const [rows, setRows] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState("");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/回退痕"), api("/配网闸")]).then(([r, s]) => { setRows(r); setSessions(s); if (!sessionId && s[0]) setSessionId(String(s[0].id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="panel">
      <h2>回退痕</h2>
      <div className="row">
        <select value={sessionId} onChange={(e) => setSessionId(e.target.value)}>
          {sessions.map((s) => <option key={s.id} value={s.id}>会话{s.id} · {s.status}</option>)}
        </select>
        <button className="warn" onClick={() => api("/回退痕/半截回退", { method: "POST", body: JSON.stringify({ session_id: Number(sessionId) }) }).then(load).catch((e) => setErr(String(e.message || e)))}>半截回退</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>会话</th><th>种类</th><th>时间</th><th>备注</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.session_id}</td>
              <td>{r.kind}</td>
              <td className="mono">{r.at}</td>
              <td>{r.note || "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
