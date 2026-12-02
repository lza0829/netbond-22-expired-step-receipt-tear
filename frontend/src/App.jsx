import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Devices from "./pages/Devices";
import Sessions from "./pages/Sessions";
import Creds from "./pages/Creds";
import Handshake from "./pages/Handshake";
import Rollbacks from "./pages/Rollbacks";
import Lamps from "./pages/Lamps";
import Rotate from "./pages/Rotate";
import Verify from "./pages/Verify";
import Rules from "./pages/Rules";

const links = [
  ["/", "待入网册"],
  ["/sessions", "配网闸"],
  ["/creds", "凭证匣"],
  ["/handshake", "握手轨"],
  ["/rollbacks", "回退痕"],
  ["/lamps", "在线灯"],
  ["/rotate", "轮换口"],
  ["/verify", "核读廊"],
  ["/rules", "配网规"],
];

export default function App() {
  return (
    <div className="shell">
      <header className="hero">
        <div className="hero-mark">配网栓</div>
        <p className="hero-line">第一次把设备拴进网：开闸、下凭证、握手走完；半截失败要能退干净。</p>
        <nav className="top-nav">
          {links.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "nav-on" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="stage">
        <Routes>
          <Route path="/" element={<Devices />} />
          <Route path="/sessions" element={<Sessions />} />
          <Route path="/creds" element={<Creds />} />
          <Route path="/handshake" element={<Handshake />} />
          <Route path="/rollbacks" element={<Rollbacks />} />
          <Route path="/lamps" element={<Lamps />} />
          <Route path="/rotate" element={<Rotate />} />
          <Route path="/verify" element={<Verify />} />
          <Route path="/rules" element={<Rules />} />
        </Routes>
      </main>
    </div>
  );
}
