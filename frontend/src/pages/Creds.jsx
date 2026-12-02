import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Creds() {
  const [rows, setRows] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState("");
  const [ssid, setSsid] = useState("home-edge");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/凭证匣"), api("/配网闸")]).then(([c, s]) => { setRows(c); setSessions(s); if (!sessionId && s[0]) setSessionId(String(s[0].id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  const cur = sessions.find((s) => String(s.id) === String(sessionId));
  return (
    <div className="panel">
      <h2>凭证匣</h2>
      <div className="row">
        <select value={sessionId} onChange={(e) => setSessionId(e.target.value)}>
          {sessions.map((s) => <option key={s.id} value={s.id}>会话{s.id} · 设备{s.device_id} · {s.status}</option>)}
        </select>
        <input value={ssid} onChange={(e) => setSsid(e.target.value)} />
        <button onClick={() => api("/凭证匣/下发", { method: "POST", body: JSON.stringify({ device_id: cur.device_id, session_id: Number(sessionId), ssid }) }).then(load).catch((e) => setErr(String(e.message || e)))}>下发</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>设备</th><th>会话</th><th>SSID</th><th>版本</th><th>状态</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.device_id}</td>
              <td className="mono">{r.session_id ?? "-"}</td>
              <td>{r.ssid}</td>
              <td className="mono">v{r.token_ver}</td>
              <td><span className={"pill" + (r.status !== "有效" ? " bad" : "")}>{r.status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
