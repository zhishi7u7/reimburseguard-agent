import {Link, Route, Routes} from "react-router-dom";
import {Dashboard} from "./pages/Dashboard";
import {PolicyCenter} from "./pages/PolicyCenter";
import {Review} from "./pages/Review";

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
          <a href="/expense/new">报销表单</a>
        </nav>
      </header>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/policies" element={<PolicyCenter />} />
        <Route path="/documents/:documentId" element={<Review />} />
        <Route path="*" element={<Dashboard />} />
      </Routes>
    </div>
  );
}
