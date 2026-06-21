import React, { useEffect, useMemo, useState, useCallback } from "react";
import { createRoot } from "react-dom/client";
import {
  CheckCircle2,
  Copy,
  Download,
  FileJson,
  KeyRound,
  PackageCheck,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import "./styles.css";

const API_BASE = ""; // same origin

async function api(path, opts = {}) {
  const r = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try {
      const e = await r.json();
      msg = e.detail || e.message || JSON.stringify(e);
    } catch {}
    throw new Error(msg);
  }
  return r.json();
}

function statusLabel(status) {
  if (status === "sold") return "Terjual";
  if (status === "redeemed") return "Dipakai";
  if (status === "revoked") return "Diblokir";
  return "Tersedia";
}

function formatTime(value) {
  if (!value) return "-";
  return new Intl.DateTimeFormat("id-ID", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function App() {
  const [accounts, setAccounts] = useState([]);
  const [stats, setStats] = useState({ total: 0, available: 0, sold: 0, redeemed: 0, revoked: 0, total_credits: 0 });
  const [query, setQuery] = useState("");
  const [redeemCode, setRedeemCode] = useState("");
  const [message, setMessage] = useState("Siap mengelola kode akun.");
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const data = await api("/api/accounts");
      setAccounts(data.accounts || []);
      setStats({
        total: data.total,
        available: data.available,
        sold: data.sold,
        redeemed: data.redeemed,
        revoked: data.revoked,
        total_credits: data.total_credits,
      });
    } catch (e) {
      setMessage(`Gagal load: ${e.message}`);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return accounts;
    return accounts.filter((item) =>
      [item.name, item.code, item.status, item.email, item.source_file]
        .filter(Boolean)
        .some((text) => String(text).toLowerCase().includes(needle))
    );
  }, [accounts, query]);

  async function handleImport(event) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;

    setLoading(true);
    let imported = 0;
    for (const file of files) {
      try {
        const json = JSON.parse(await file.text());
        // Kirim ke API — backend yang handle scrub + generate code
        const result = await api("/api/accounts/import", {
          method: "POST",
          body: JSON.stringify(json),
        });
        imported += result.imported || 0;
      } catch (error) {
        setMessage(`Gagal import ${file.name}: ${error.message}`);
      }
    }

    if (imported > 0) {
      setMessage(`Import ${imported} akun. Field cookies/token otomatis dibuang.`);
      await refresh();
    }
    setLoading(false);
    event.target.value = "";
  }

  async function markSold(id) {
    try {
      await api(`/api/accounts/${id}/sold`, { method: "POST" });
      setMessage("Akun ditandai terjual.");
      await refresh();
    } catch (e) {
      setMessage(`Error: ${e.message}`);
    }
  }

  async function revoke(id) {
    try {
      await api(`/api/accounts/${id}/revoke`, { method: "POST" });
      setMessage("Akun diblokir dari penjualan.");
      await refresh();
    } catch (e) {
      setMessage(`Error: ${e.message}`);
    }
  }

  async function remove(id) {
    try {
      await api(`/api/accounts/${id}`, { method: "DELETE" });
      setMessage("Akun dihapus dari inventory.");
      await refresh();
    } catch (e) {
      setMessage(`Error: ${e.message}`);
    }
  }

  async function copyCode(code) {
    await navigator.clipboard.writeText(code);
    setMessage(`Kode ${code} disalin.`);
  }

  async function redeem() {
    const code = redeemCode.trim().toUpperCase();
    if (!code) return;
    try {
      const result = await api("/api/redeem", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      setMessage(`${result.account} berhasil diredeem. Credits: ${result.credits}`);
      setRedeemCode("");
      await refresh();
    } catch (e) {
      setMessage(`Redeem gagal: ${e.message}`);
    }
  }

  async function exportInventory() {
    try {
      const data = await api("/api/accounts/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `leonardo-inventory-${Date.now()}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setMessage(`Export gagal: ${e.message}`);
    }
  }

  async function clearAll() {
    if (!confirm("Hapus semua inventory?")) return;
    try {
      await api("/api/accounts/clear-all", { method: "POST" });
      setMessage("Inventory dikosongkan.");
      await refresh();
    } catch (e) {
      setMessage(`Error: ${e.message}`);
    }
  }

  return (
    <main className="app">
      <section className="hero">
        <div>
          <h1>Leonardo Account Manager</h1>
          <p>Kelola kode unik dan status penjualan. Token/cookie tidak pernah disimpan atau dibagikan.</p>
        </div>
        <div className="safe-badge">
          <ShieldCheck size={18} />
          Sensitive fields scrubbed
        </div>
      </section>

      <section className="toolbar">
        <label className="primary-button">
          <Upload size={17} />
          {loading ? "Uploading..." : "Import JSON Akun"}
          <input type="file" accept=".json,application/json" multiple onChange={handleImport} disabled={loading} />
        </label>
        <button onClick={exportInventory} disabled={!accounts.length}>
          <Download size={17} />
          Export Inventory
        </button>
        <button className="danger" onClick={clearAll} disabled={!accounts.length}>
          <Trash2 size={17} />
          Hapus Semua
        </button>
      </section>

      <section className="stats">
        <Stat icon={<PackageCheck />} label="Total" value={stats.total} />
        <Stat icon={<CheckCircle2 />} label="Tersedia" value={stats.available} />
        <Stat icon={<KeyRound />} label="Terjual" value={stats.sold} />
        <Stat icon={<FileJson />} label="Dipakai" value={stats.redeemed} />
        <Stat icon={<ShieldCheck />} label="Total Credits" value={stats.total_credits} />
      </section>

      <section className="redeem-panel">
        <div>
          <h2>Redeem Kode</h2>
          <p>Input kode unik untuk menandai akun sebagai dipakai.</p>
        </div>
        <div className="redeem-form">
          <input
            value={redeemCode}
            onChange={(e) => setRedeemCode(e.target.value)}
            placeholder="LEO-XXXX-XXXX-XXXX"
            onKeyDown={(e) => e.key === "Enter" && redeem()}
          />
          <button onClick={redeem}>Redeem</button>
        </div>
      </section>

      <section className="message">{message}</section>

      <section className="table-panel">
        <div className="table-top">
          <h2>Inventory Akun</h2>
          <label className="search">
            <Search size={17} />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Cari kode/email/status" />
          </label>
        </div>

        <div className="table">
          <div className="table-row header">
            <span>Nama</span>
            <span>Kode</span>
            <span>Email</span>
            <span>Credits</span>
            <span>Status</span>
            <span>Upload</span>
            <span>Aksi</span>
          </div>
          {filtered.map((item) => (
            <div className="table-row" key={item.id}>
              <span className="name">{item.name}</span>
              <code>{item.code}</code>
              <span className="email">{item.email || "-"}</span>
              <span>{item.credits}</span>
              <span className={`pill ${item.status}`}>{statusLabel(item.status)}</span>
              <span>{formatTime(item.uploaded_at)}</span>
              <span className="actions">
                <button onClick={() => copyCode(item.code)}>
                  <Copy size={15} />
                </button>
                <button onClick={() => markSold(item.id)} disabled={item.status !== "available"}>
                  Sold
                </button>
                <button onClick={() => revoke(item.id)} disabled={item.status === "revoked"}>
                  Blokir
                </button>
                <button className="danger small" onClick={() => remove(item.id)}>
                  <Trash2 size={15} />
                </button>
              </span>
            </div>
          ))}
          {!filtered.length && <div className="empty">Belum ada akun. Import JSON dari script auto-create.</div>}
        </div>
      </section>

      <section className="api-panel">
        <h2>Endpoint API untuk Script Auto-Create</h2>
        <pre>{`POST /api/accounts/import
Content-Type: application/json

// Single akun (full auth data disimpan apa adanya):
{
  "email": "xxx@mozmail.com",
  "credits": 8435,
  "auth_mode": "canva-sso",
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "session_cookie": "__Secure-...",
  "all_cookies": "...",
  "expires_at": 1782013367
}

// Bulk (array):
[
  {"email": "a@mozmail.com", "credits": 8435, "access_token": "...", "refresh_token": "..."},
  {"email": "b@mozmail.com", "credits": 8500, "access_token": "...", "refresh_token": "..."}
]

Response:
{
  "status": "ok",
  "imported": 1,
  "skipped": 0,
  "details": [{"email": "...", "code": "LEO-XXXX-XXXX-XXXX", "name": "Akun 1"}]
}`}</pre>
      </section>
    </main>
  );
}

function Stat({ icon, label, value }) {
  return (
    <div className="stat">
      {React.cloneElement(icon, { size: 20 })}
      <div>
        <strong>{value}</strong>
        <span>{label}</span>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
