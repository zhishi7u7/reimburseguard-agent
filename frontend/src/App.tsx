import {Link, Route, Routes} from "react-router-dom";
import {Dashboard} from "./pages/Dashboard";
import {PolicyCenter} from "./pages/PolicyCenter";
import {Review} from "./pages/Review";
import {TaskCenter} from "./pages/TaskCenter";
import {AuditCenter} from "./pages/AuditCenter";
import {Precheck} from "./pages/Precheck";
import {NotificationBell, RoleSwitch} from "./components/TopbarTools";

export function App() {
  return (
    <div className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/">
          <span className="brand-mark">盾</span>
          <span className="brand-text">
            <strong>ReimburseGuard</strong>
            <small>智票风控 Agent</small>
          </span>
        </Link>
        <nav className="nav">
          <Link to="/">处理台</Link>
          <Link to="/policies">政策中心</Link>
          <Link to="/tasks">任务中心</Link>
          <Link to="/precheck">报销预检</Link>
          <Link to="/audit">审计日志</Link>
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
