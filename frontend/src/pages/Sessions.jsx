import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Sessions() {
  const [rows, setRows] = useState([]);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState("");
  const [err, setErr] = useState("");
  const load = () => Promise.all([api("/配网闸"), api("/待入网册")]).then(([s, d]) => { setRows(s); setDevices(d); if (!deviceId && d[0]) setDeviceId(String(d[0].id)); }).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  const extend = (sid) => {
    const sec = Number(window.prompt("续窗秒数", "600"));
    if (!(sec > 0)) return;
    api(`/配网闸/${sid}/续窗`, { method: "POST", body: JSON.stringify({ add_sec: sec }) }).then(load).catch((e) => setErr(String(e.message || e)));
  };
  return (
    <div className="panel">
      <h2>配网闸</h2>
      <div className="row">
        <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)}>
          {devices.map((d) => <option key={d.id} value={d.id}>{d.id} · {d.name}</option>)}
        </select>
        <button onClick={() => api("/配网闸/开闸", { method: "POST", body: JSON.stringify({ device_id: Number(deviceId) }) }).then(load).catch((e) => setErr(String(e.message || e)))}>开闸</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>会话</th><th>设备</th><th>状态</th><th>窗秒</th><th>到期判定</th><th>开闸时</th><th></th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td className="mono">{r.device_id}</td>
              <td><span className={"pill" + (r.status.includes("失败") || r.status.includes("回退") ? " bad" : "")}>{r.status}</span></td>
              <td className="mono">{r.window_sec}</td>
              <td>
                {r.expired
                  ? <span className="pill bad" title={`截止 ${r.deadline_at}`}>已到期</span>
                  : <span className="pill" title={`截止 ${r.deadline_at}`}>窗内</span>}
              </td>
              <td className="mono">{r.opened_at}</td>
              <td>
                {r.expired && <button className="warn" onClick={() => extend(r.id)}>续窗</button>}{" "}
                <button className="ghost" onClick={() => api(`/配网闸/${r.id}/关闸`, { method: "POST" }).then(load).catch((e) => setErr(String(e.message || e)))}>关闸</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
