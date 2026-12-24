import {Link, NavLink, Route, Routes} from "react-router-dom";
import {
  Activity,
  ClipboardCheck,
  FileSearch,
  FileText,
  LayoutDashboard,
  ListChecks,
  ShieldCheck
} from "lucide-react";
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
    <div className="app-shell app-frame">
      <LiquidGlassOptics />
      <div className="lg-scene" aria-hidden="true">
        <svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
          <defs>
            <linearGradient id="lgSceneGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#e8f2ff" />
              <stop offset="0.52" stopColor="#f3f8ff" />
              <stop offset="1" stopColor="#f2f7fe" />
            </linearGradient>
            <radialGradient id="lgSceneGlow" cx="0.8" cy="0.08" r="0.72">
              <stop offset="0" stopColor="#93c5fd" stopOpacity="0.46" />
              <stop offset="1" stopColor="#dbeafe" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="lgSceneSea" cx="0.08" cy="0.42" r="0.62">
              <stop offset="0" stopColor="#1d4ed8" stopOpacity="0.16" />
              <stop offset="1" stopColor="#1d4ed8" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="lgSceneCyan" cx="0.9" cy="0.7" r="0.55">
              <stop offset="0" stopColor="#38bdf8" stopOpacity="0.14" />
              <stop offset="1" stopColor="#38bdf8" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="1440" height="900" fill="url(#lgSceneGrad)" />
          <rect width="1440" height="900" fill="url(#lgSceneGlow)" />
          <rect width="1440" height="900" fill="url(#lgSceneSea)" />
          <rect width="1440" height="900" fill="url(#lgSceneCyan)" />
          <g fill="none" stroke="rgba(37,99,235,0.15)" strokeWidth="1.2">
            <path d="M-40 70 C 180 22, 340 118, 560 78 S 940 18, 1160 74 S 1370 118, 1500 56" />
            <path d="M-40 104 C 190 58, 330 148, 570 108 S 960 48, 1170 102 S 1370 142, 1500 86" />
            <path d="M-40 140 C 170 96, 360 176, 590 136 S 980 86, 1190 132 S 1390 170, 1500 118" />
            <path d="M-40 180 C 160 136, 380 212, 620 168 S 990 124, 1210 168 S 1400 204, 1500 152" />
            <path d="M-40 222 C 150 182, 390 250, 650 206 S 1010 164, 1230 206 S 1410 240, 1500 192" />
          </g>
          <g fill="none" stroke="rgba(15,39,66,0.055)" strokeWidth="1">
            {Array.from({length: 13}).map((_, index) => (
              <line key={`v-${index}`} x1={index * 120} y1="0" x2={index * 120 + 90} y2="900" />
            ))}
            {Array.from({length: 10}).map((_, index) => (
              <line key={`h-${index}`} x1="0" y1={index * 94 + 20} x2="1440" y2={index * 94 + 20} />
            ))}
          </g>
        </svg>
      </div>

      <aside className="sidebar" data-glass="true">
        <Link className="brand" to="/">
          <span className="brand-mark">盾</span>
          <span className="brand-text">
            <strong>ReimburseGuard</strong>
            <small>智票风控 Agent</small>
          </span>
        </Link>

        <div className="sidebar-context">
          <span>当前工作空间</span>
          <strong>企业费控中心</strong>
          <small>财务共享 · 2026 年度</small>
        </div>

        <nav className="side-nav" aria-label="主导航">
          <p className="side-nav-group">总览</p>
          <NavLink className="side-link" end to="/">
            <LayoutDashboard size={16} aria-hidden="true" /><span>处理台</span>
          </NavLink>

          <p className="side-nav-group">政策与风控</p>
          <NavLink className="side-link" to="/policies">
            <ShieldCheck size={16} aria-hidden="true" /><span>政策中心</span>
          </NavLink>
          <NavLink className="side-link" to="/precheck">
            <ClipboardCheck size={16} aria-hidden="true" /><span>报销预检</span>
          </NavLink>
          <a className="side-link" href="/expense/new" target="_top">
            <FileText size={16} aria-hidden="true" /><span>智能表单</span>
          </a>

          <p className="side-nav-group">运营与审计</p>
          <NavLink className="side-link" to="/tasks">
            <ListChecks size={16} aria-hidden="true" /><span>任务中心</span>
          </NavLink>
          <NavLink className="side-link" to="/audit">
            <FileSearch size={16} aria-hidden="true" /><span>审计日志</span>
          </NavLink>
        </nav>

        <div className="sidebar-footer">
          <div className="system-status"><Activity size={14} aria-hidden="true" /><span className="status-dot" /><span>风控引擎运行中</span></div>
          <small>Enterprise Workspace · v2.4</small>
        </div>
      </aside>

      <div className="app-main">
        <header className="workbench-header" data-glass="true">
          <div className="workbench-title">
            <span>ENTERPRISE EXPENSE CONTROL</span>
            <strong>智能费控工作台</strong>
          </div>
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
    </div>
  );
}
