import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Lamps() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState("");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/在线灯"), api("/待入网册")]).then(([l, d]) => { setRows(l); setDevices(d); if (!deviceId && d[0]) setDeviceId(String(d[0].id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="panel">
      <h2>在线灯</h2>
      <div className="row">
        <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)}>
          {devices.map((d) => <option key={d.id} value={d.id}>{d.id} · {d.name}</option>)}
        </select>
        <button onClick={() => api("/在线灯/拨灯", { method: "POST", body: JSON.stringify({ device_id: Number(deviceId), lamp: "亮" }) }).then(load).catch((e) => setErr(String(e.message || e)))}>拨亮</button>
        <button className="ghost" onClick={() => api("/在线灯/拨灯", { method: "POST", body: JSON.stringify({ device_id: Number(deviceId), lamp: "熄" }) }).then(load).catch((e) => setErr(String(e.message || e)))}>拨熄</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>设备</th><th>灯</th><th>更新</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.device_id}</td>
              <td><span className={"pill" + (r.lamp === "熄" ? " bad" : "")}>{r.lamp}</span></td>
              <td className="mono">{r.updated_at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
