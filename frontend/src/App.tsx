import {Link, Route, Routes} from "react-router-dom";
import {Dashboard} from "./pages/Dashboard";
import {Review} from "./pages/Review";

export function App() {
  return (
    <div className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/">
          <span className="brand-mark">票</span>
          <span>智票 Agent</span>
        </Link>
        <nav className="nav">
          <Link to="/">处理台</Link>
          <a href="/expense/new">报销表单</a>
        </nav>
      </header>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/documents/:documentId" element={<Review />} />
        <Route path="*" element={<Dashboard />} />
      </Routes>
    </div>
  );
}
