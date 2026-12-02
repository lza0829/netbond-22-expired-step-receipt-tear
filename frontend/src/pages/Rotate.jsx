import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Rotate() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState("");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/轮换口"), api("/待入网册")]).then(([r, d]) => { setRows(r); setDevices(d.filter((x) => x.join_state === "已入网")); if (!deviceId && d.find((x) => x.join_state === "已入网")) setDeviceId(String(d.find((x) => x.join_state === "已入网").id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="panel">
      <h2>轮换口</h2>
      <div className="row">
        <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)}>
          {devices.map((d) => <option key={d.id} value={d.id}>{d.id} · {d.name}</option>)}
        </select>
        <button onClick={() => api("/轮换口/开轮换", { method: "POST", body: JSON.stringify({ device_id: Number(deviceId) }) }).then(load).catch((e) => setErr(String(e.message || e)))}>开轮换</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>设备</th><th>旧证</th><th>新证</th><th>状态</th><th>说明</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.device_id}</td>
              <td className="mono">{r.old_cred_id ?? "-"}</td>
              <td className="mono">{r.new_cred_id ?? "-"}</td>
              <td><span className="pill">{r.status}</span></td>
              <td>{r.detail}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
