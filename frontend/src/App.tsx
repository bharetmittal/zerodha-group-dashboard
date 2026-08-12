import { useEffect, useState } from "react";
import { Navigate, Route, Routes, Link, useNavigate } from "react-router-dom";
import Login from "./pages/Login";
import Signup from "./pages/Signup";
import Accounts from "./pages/Accounts";
import Dashboard from "./pages/Dashboard";
import Stocks from "./pages/Stocks";
import MutualFunds from "./pages/MutualFunds";
import News from "./pages/News";
import { api } from "./api";
import { usePrivacy } from "./privacy";

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const { hidden, toggle } = usePrivacy();
  const navigate = useNavigate();

  useEffect(() => {
    api
      .summary()
      .then(() => setAuthed(true))
      .catch(() => setAuthed(false));
  }, []);

  if (authed === null) {
    return <div className="center">Loading...</div>;
  }

  if (!authed) {
    return (
      <Routes>
        <Route path="/signup" element={<Signup />} />
        <Route path="*" element={<Login onSuccess={() => setAuthed(true)} />} />
      </Routes>
    );
  }

  const logout = async () => {
    await api.logout();
    setAuthed(false);
    navigate("/");
  };

  return (
    <div>
      <nav className="navbar">
        <div className="brand">Group Account Dashboard</div>
        <div className="nav-links">
          <Link to="/">Dashboard</Link>
          <Link to="/stocks">Stocks</Link>
          <Link to="/mutual-funds">Mutual Funds</Link>
          <Link to="/accounts">Accounts</Link>
          <Link to="/news">News</Link>
          <button
            onClick={toggle}
            className="link-button"
            title={hidden ? "Show rupee amounts again" : "Mask all rupee amounts on screen"}
          >
            {hidden ? "Show amounts" : "Hide amounts"}
          </button>
          <button onClick={logout} className="link-button">
            Logout
          </button>
        </div>
      </nav>
      <main className="container">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/stocks" element={<Stocks />} />
          <Route path="/mutual-funds" element={<MutualFunds />} />
          <Route path="/accounts" element={<Accounts />} />
          <Route path="/news" element={<News />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
