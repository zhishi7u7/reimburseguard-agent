import {Link, NavLink, Route, Routes} from "react-router-dom";
import {Dashboard} from "./pages/Dashboard";
import {PolicyCenter} from "./pages/PolicyCenter";
import {Review} from "./pages/Review";
import {TaskCenter} from "./pages/TaskCenter";
import {AuditCenter} from "./pages/AuditCenter";
import {Precheck} from "./pages/Precheck";
import {NotificationBell, RoleSwitch} from "./components/TopbarTools";
import {LiquidGlassOptics} from "./components/LiquidGlassOptics";

export function App() {
  return (
    <div className="app-shell">
      <LiquidGlassOptics />
      <div className="lg-scene" aria-hidden="true">
        <svg viewBox="0 0 1440 300" preserveAspectRatio="none">
          <defs>
            <linearGradient id="lgSceneGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#e7f0ed" />
              <stop offset="0.55" stopColor="#f1f4f1" />
              <stop offset="1" stopColor="#f3f2ed" />
            </linearGradient>
            <radialGradient id="lgSceneGlow" cx="0.76" cy="0.22" r="0.62">
              <stop offset="0" stopColor="#c3dcd5" stopOpacity="0.82" />
              <stop offset="1" stopColor="#e4efeb" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="lgSceneSea" cx="0.06" cy="0" r="0.52">
              <stop offset="0" stopColor="#25414a" stopOpacity="0.28" />
              <stop offset="1" stopColor="#25414a" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="1440" height="300" fill="url(#lgSceneGrad)" />
          <rect width="1440" height="300" fill="url(#lgSceneGlow)" />
          <rect width="1440" height="300" fill="url(#lgSceneSea)" />
          <g fill="none" stroke="rgba(37,65,74,0.18)" strokeWidth="1.3">
            <path d="M-40 70 C 180 22, 340 118, 560 78 S 940 18, 1160 74 S 1370 118, 1500 56" />
            <path d="M-40 104 C 190 58, 330 148, 570 108 S 960 48, 1170 102 S 1370 142, 1500 86" />
            <path d="M-40 140 C 170 96, 360 176, 590 136 S 980 86, 1190 132 S 1390 170, 1500 118" />
            <path d="M-40 180 C 160 136, 380 212, 620 168 S 990 124, 1210 168 S 1400 204, 1500 152" />
            <path d="M-40 222 C 150 182, 390 250, 650 206 S 1010 164, 1230 206 S 1410 240, 1500 192" />
          </g>
          <g fill="none" stroke="rgba(37,65,74,0.065)" strokeWidth="1">
            {Array.from({length: 12}).map((_, index) => (
              <line key={`v-${index}`} x1={index * 130} y1="0" x2={index * 130 + 90} y2="300" />
            ))}
            {Array.from({length: 5}).map((_, index) => (
              <line key={`h-${index}`} x1="0" y1={index * 58 + 20} x2="1440" y2={index * 58 + 20} />
            ))}
          </g>
        </svg>
      </div>
      <header className="topbar" data-glass="true">
        <Link className="brand" to="/">
          <span className="brand-mark">盾</span>
          <span className="brand-text">
            <strong>ReimburseGuard</strong>
            <small>智票风控 Agent</small>
          </span>
        </Link>
        <nav className="nav">
          <NavLink to="/" end>处理台</NavLink>
          <NavLink to="/policies">政策中心</NavLink>
          <NavLink to="/tasks">任务中心</NavLink>
          <NavLink to="/precheck">报销预检</NavLink>
          <NavLink to="/audit">审计日志</NavLink>
          <a href="/expense/new">报销表单</a>
        </nav>
        <div className="topbar-tools">
          <RoleSwitch />
          <NotificationBell />
        </div>
      </header>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/policies" element={<PolicyCenter />} />
        <Route path="/tasks" element={<TaskCenter />} />
        <Route path="/precheck" element={<Precheck />} />
        <Route path="/audit" element={<AuditCenter />} />
        <Route path="/documents/:documentId" element={<Review />} />
        <Route path="*" element={<Dashboard />} />
      </Routes>
    </div>
  );
}
