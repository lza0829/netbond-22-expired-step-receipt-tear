import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Devices() {
  const [rows, setRows] = useState([]);
  const [name, setName] = useState("廊灯-新");
  const [serial, setSerial] = useState("NB-2" + String(Date.now()).slice(-4));
  const [err, setErr] = useState("");
  const load = () => api("/待入网册").then(setRows).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  return (
    <div className="panel">
      <h2>待入网册</h2>
      <div className="row">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="名称" />
        <input value={serial} onChange={(e) => setSerial(e.target.value)} placeholder="序列" className="mono" />
        <button onClick={() => api("/待入网册", { method: "POST", body: JSON.stringify({ name, serial }) }).then(load).catch((e) => setErr(String(e.message || e)))}>登记</button>
      </div>
      {err && <div className="err">{err}</div>}
      <table>
        <thead><tr><th>编号</th><th>名称</th><th>序列</th><th>入网态</th><th>备注</th><th></th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td>{r.name}</td>
              <td className="mono">{r.serial}</td>
              <td><span className="pill">{r.join_state}</span></td>
              <td>{r.note || "-"}</td>
              <td><button className="ghost" onClick={() => api(`/待入网册/${r.id}/撤册`, { method: "POST" }).then(load).catch((e) => setErr(String(e.message || e)))}>撤册</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
