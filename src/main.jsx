import React, { useMemo, useState } from "react";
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

const STORAGE_KEY = "leo_safe_account_inventory_v1";

const SENSITIVE_KEYS = new Set([
  "access_token",
  "refresh_token",
  "session_token",
  "session_cookie",
  "cookie_header",
  "all_cookies",
  "leonardo_cookies",
  "localStorage",
  "sessionStorage",
  "user_info",
]);

function loadInventory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveInventory(items) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(items, null, 2));
}

function codePart(length = 4) {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let out = "";
  crypto.getRandomValues(new Uint8Array(length)).forEach((value) => {
    out += alphabet[value % alphabet.length];
  });
  return out;
}

function generateCode() {
  return `LEO-${codePart()}-${codePart()}-${codePart()}`;
}

function readAccountList(json) {
  if (Array.isArray(json)) return json;
  if (Array.isArray(json.accounts)) return json.accounts;
  return [json];
}

function scrubAccount(raw, fallbackName, index) {
  const clean = {};
  for (const [key, value] of Object.entries(raw || {})) {
    if (!SENSITIVE_KEYS.has(key)) {
      clean[key] = value;
    }
  }

  return {
    id: crypto.randomUUID(),
    code: generateCode(),
    name: `Akun ${index + 1}`,
    sourceFile: fallbackName,
    credits: Number(raw?.credit_balance ?? raw?.credits ?? 0),
    authMode: raw?.auth_mode || "-",
    status: "available",
    uploadedAt: new Date().toISOString(),
    soldAt: null,
    redeemedAt: null,
    safeMeta: {
      source: raw?.source || "imported-json",
      lastRefreshAt: raw?.last_refresh_at || null,
      nextRefreshAt: raw?.next_refresh_at || null,
      originalId: raw?.id || null,
      hasSensitiveDataRemoved: true,
      ...clean,
    },
  };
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

function statusLabel(status) {
  if (status === "sold") return "Terjual";
  if (status === "redeemed") return "Dipakai";
  if (status === "revoked") return "Diblokir";
  return "Tersedia";
}

function App() {
  const [accounts, setAccounts] = useState(loadInventory);
  const [query, setQuery] = useState("");
  const [redeemCode, setRedeemCode] = useState("");
  const [message, setMessage] = useState("Siap mengelola kode akun.");

  const stats = useMemo(() => {
    return accounts.reduce(
      (acc, item) => {
        acc.total += 1;
        acc[item.status] = (acc[item.status] || 0) + 1;
        return acc;
      },
      { total: 0, available: 0, sold: 0, redeemed: 0, revoked: 0 },
    );
  }, [accounts]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return accounts;
    return accounts.filter((item) => {
      return [item.name, item.code, item.status, item.sourceFile]
        .filter(Boolean)
        .some((text) => String(text).toLowerCase().includes(needle));
    });
  }, [accounts, query]);

  function commit(next, msg) {
    setAccounts(next);
    saveInventory(next);
    if (msg) setMessage(msg);
  }

  async function handleImport(event) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;

    const imported = [];
    for (const file of files) {
      try {
        const json = JSON.parse(await file.text());
        const list = readAccountList(json);
        list.forEach((item) => imported.push(scrubAccount(item, file.name, accounts.length + imported.length)));
      } catch (error) {
        setMessage(`Gagal import ${file.name}: ${error.message}`);
      }
    }

    if (imported.length) {
      commit([...accounts, ...imported], `Import ${imported.length} akun. Field cookies/token otomatis dibuang.`);
    }
    event.target.value = "";
  }

  function markSold(id) {
    commit(
      accounts.map((item) => {
        if (item.id !== id) return item;
        return { ...item, status: "sold", soldAt: new Date().toISOString() };
      }),
      "Akun ditandai terjual.",
    );
  }

  function revoke(id) {
    commit(
      accounts.map((item) => (item.id === id ? { ...item, status: "revoked" } : item)),
      "Akun diblokir dari penjualan.",
    );
  }

  function remove(id) {
    commit(accounts.filter((item) => item.id !== id), "Akun dihapus dari inventory.");
  }

  async function copyCode(code) {
    await navigator.clipboard.writeText(code);
    setMessage(`Kode ${code} disalin.`);
  }

  function redeem() {
    const code = redeemCode.trim().toUpperCase();
    if (!code) return;
    const found = accounts.find((item) => item.code === code);
    if (!found) {
      setMessage("Kode tidak ditemukan.");
      return;
    }
    if (found.status !== "available" && found.status !== "sold") {
      setMessage(`Kode sudah berstatus ${statusLabel(found.status)}.`);
      return;
    }
    commit(
      accounts.map((item) =>
        item.id === found.id
          ? {
              ...item,
              status: "redeemed",
              soldAt: item.soldAt || new Date().toISOString(),
              redeemedAt: new Date().toISOString(),
            }
          : item,
      ),
      `${found.name} berhasil diredeem. Server harus mengembalikan entitlement non-sensitif saja.`,
    );
    setRedeemCode("");
  }

  function exportInventory() {
    const blob = new Blob([JSON.stringify({ accounts }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `leonardo-safe-inventory-${Date.now()}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  function clearAll() {
    if (!confirm("Hapus semua inventory lokal?")) return;
    commit([], "Inventory lokal dikosongkan.");
  }

  return (
    <main className="app">
      <section className="hero">
        <div>
          <h1>Leonardo Account Manager</h1>
          <p>Kelola kode unik dan status penjualan tanpa menyimpan atau membagikan cookies/token akun.</p>
        </div>
        <div className="safe-badge">
          <ShieldCheck size={18} />
          Sensitive fields scrubbed
        </div>
      </section>

      <section className="toolbar">
        <label className="primary-button">
          <Upload size={17} />
          Import JSON Akun
          <input type="file" accept=".json,application/json" multiple onChange={handleImport} />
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
      </section>

      <section className="redeem-panel">
        <div>
          <h2>Simulasi Redeem Kode</h2>
          <p>Endpoint ekstensi nanti cukup mengirim kode. Server menandai kode terjual/dipakai tanpa mengirim cookies.</p>
        </div>
        <div className="redeem-form">
          <input
            value={redeemCode}
            onChange={(event) => setRedeemCode(event.target.value)}
            placeholder="LEO-XXXX-XXXX-XXXX"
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
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Cari kode/status/file" />
          </label>
        </div>

        <div className="table">
          <div className="table-row header">
            <span>Nama</span>
            <span>Kode</span>
            <span>Credits</span>
            <span>Status</span>
            <span>Upload</span>
            <span>Aksi</span>
          </div>
          {filtered.map((item) => (
            <div className="table-row" key={item.id}>
              <span className="name">{item.name}</span>
              <code>{item.code}</code>
              <span>{item.credits}</span>
              <span className={`pill ${item.status}`}>{statusLabel(item.status)}</span>
              <span>{formatTime(item.uploadedAt)}</span>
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
          {!filtered.length && <div className="empty">Belum ada akun. Import JSON dari folder akun yang sudah jadi.</div>}
        </div>
      </section>

      <section className="api-panel">
        <h2>Kontrak API Aman Untuk Server</h2>
        <pre>{`POST /api/safe-accounts/import
{
  "code": "LEO-XXXX-XXXX-XXXX",
  "name": "Akun 1",
  "credits": 8370,
  "status": "available"
}

POST /api/safe-accounts/redeem
{
  "code": "LEO-XXXX-XXXX-XXXX"
}

Response:
{
  "status": "ok",
  "account": "Akun 1",
  "credits": 8370,
  "sold": true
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
