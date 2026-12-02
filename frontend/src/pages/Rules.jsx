import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Rules() {
  const [rules, setRules] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api("/配网规").then(setRules).catch((e) => setErr(String(e.message || e)));
  useEffect(() => { load(); }, []);
  if (!rules) return <div className="panel"><h2>配网规</h2>{err && <div className="err">{err}</div>}</div>;
  return (
    <div className="panel">
      <h2>配网规</h2>
      <div className="row">
        <label>窗秒 <input type="number" value={rules.window_sec} onChange={(e) => setRules({ ...rules, window_sec: Number(e.target.value) })} /></label>
        <label>争配
          <select value={rules.contend} onChange={(e) => setRules({ ...rules, contend: e.target.value })}>
            <option>互斥拒开</option>
            <option>允许并行</option>
          </select>
        </label>
        <label>回退默认
          <select value={rules.rollback_default} onChange={(e) => setRules({ ...rules, rollback_default: e.target.value })}>
            <option>收回凭证</option>
            <option>废标留行</option>
          </select>
        </label>
        <label>到期口径
          <select value={rules.expiry_policy} onChange={(e) => setRules({ ...rules, expiry_policy: e.target.value })}>
            <option>到期禁握</option>
            <option>到期可续窗</option>
          </select>
        </label>
        <label>轮换策略
          <select value={rules.rotate_policy} onChange={(e) => setRules({ ...rules, rotate_policy: e.target.value })}>
            <option>旧证即废</option>
            <option>双证宽限</option>
          </select>
        </label>
        <button onClick={() => api("/配网规", { method: "POST", body: JSON.stringify(rules) }).then(load).catch((e) => setErr(String(e.message || e)))}>保存</button>
      </div>
      {err && <div className="err">{err}</div>}
      <p className="mono">当前：窗{rules.window_sec}s · {rules.contend} · {rules.rollback_default} · {rules.rotate_policy} · {rules.expiry_policy}</p>
    </div>
  );
}
