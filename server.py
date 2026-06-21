"""
Leonardo Account Manager — Backend API
FastAPI server untuk mengelola akun Leonardo AI.
Menyimpan FULL auth data (access_token, refresh_token, cookies, dll) apa adanya.
Script auto-create di PC kirim JSON lengkap → server simpan apa adanya.
Dual storage: SQLite (local) + Supabase (cloud backup).
"""
import os
import json
import sqlite3
import secrets
import time
import hashlib
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uvicorn

# ============================================
# CONFIG
# ============================================
BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "data" / "accounts.db"
DIST_DIR = BASE_DIR / "dist"
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Supabase config
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://szkyrhmjzduydluqyuby.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# ============================================
# AUTH
# ============================================
SESSIONS = {}  # token → expiry timestamp

def get_password_hash():
    """Ambil password hash dari Supabase app_settings."""
    result = supabase_request("GET", "app_settings?key=eq.admin_password_hash&select=value")
    if result and len(result) > 0:
        return result[0]["value"]
    return None

def verify_password(password):
    """Verify password against hash di Supabase."""
    stored = get_password_hash()
    if not stored:
        return False
    parts = stored.split(":")
    if len(parts) != 2:
        return False
    salt, expected_hash = parts
    hashed = hashlib.sha256((salt + password).encode()).hexdigest()
    return hashed == expected_hash

def create_session():
    """Buat session token baru."""
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = time.time() + 86400 * 7  # 7 hari
    return token

def verify_session(request):
    """Cek apakah request punya valid session cookie."""
    token = request.cookies.get("session")
    if not token:
        return False
    expiry = SESSIONS.get(token)
    if not expiry:
        return False
    if time.time() > expiry:
        del SESSIONS[token]
        return False
    return True

# Paths yang tidak butuh auth
PUBLIC_PATHS = {"/api/login", "/api/logout"}
PUBLIC_PREFIXES = ("/login", "/assets/")

# ============================================
# SUPABASE SYNC
# ============================================
def supabase_request(method, path, data=None):
    """Kirim request ke Supabase REST API. Return JSON atau None."""
    if not SUPABASE_KEY:
        return None
    url = f"{SUPABASE_URL}/rest/v1/{path}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    if data is not None:
        body = json.dumps(data).encode("utf-8")
    else:
        body = None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except Exception as e:
        print(f"[supabase] {method} {path} error: {e}")
        return None

def supa_sync_account(account_dict):
    """Upsert 1 akun ke Supabase (by code)."""
    if not SUPABASE_KEY:
        return
    payload = {
        "code": account_dict.get("code"),
        "name": account_dict.get("name"),
        "email": account_dict.get("email"),
        "credits": account_dict.get("credits", 0),
        "auth_mode": account_dict.get("auth_mode", "-"),
        "status": account_dict.get("status", "available"),
        "source_file": account_dict.get("source_file"),
        "uploaded_at": account_dict.get("uploaded_at"),
        "sold_at": account_dict.get("sold_at"),
        "redeemed_at": account_dict.get("redeemed_at"),
        "revoked_at": account_dict.get("revoked_at"),
        "auth_data": account_dict.get("auth_data"),
    }
    # Upsert by code
    path = f"leonardo_accounts?code=eq.{payload['code']}"
    existing = supabase_request("GET", path)
    if existing and len(existing) > 0:
        supabase_request("PATCH", path, payload)
    else:
        supabase_request("POST", "leonardo_accounts", payload)

def supa_delete_account(code):
    """Hapus 1 akun dari Supabase by code."""
    if not SUPABASE_KEY:
        return
    supabase_request("DELETE", f"leonardo_accounts?code=eq.{code}")

def supa_clear_all():
    """Hapus semua akun dari Supabase."""
    if not SUPABASE_KEY:
        return
    supabase_request("DELETE", "leonardo_accounts?code=neq.NULL")

def supa_restore_from_cloud():
    """Restore SQLite dari Supabase jika SQLite kosong."""
    if not SUPABASE_KEY:
        return 0
    cloud = supabase_request("GET", "leonardo_accounts?select=*&order=id.asc")
    if not cloud or len(cloud) == 0:
        return 0
    conn = get_db()
    count = 0
    for item in cloud:
        auth_data = item.get("auth_data")
        if isinstance(auth_data, str):
            auth_data_str = auth_data
        else:
            auth_data_str = json.dumps(auth_data, default=str) if auth_data else "{}"
        conn.execute("""
            INSERT OR IGNORE INTO accounts (code, name, email, credits, auth_mode, status, source_file, uploaded_at, sold_at, redeemed_at, revoked_at, auth_data)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item.get("code"), item.get("name"), item.get("email", ""),
            item.get("credits", 0), item.get("auth_mode", "-"),
            item.get("status", "available"), item.get("source_file"),
            item.get("uploaded_at"), item.get("sold_at"),
            item.get("redeemed_at"), item.get("revoked_at"),
            auth_data_str
        ))
        count += 1
    conn.commit()
    conn.close()
    return count

# ============================================
# DATABASE
# ============================================
def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT,
            credits INTEGER DEFAULT 0,
            auth_mode TEXT DEFAULT '-',
            status TEXT DEFAULT 'available',
            source_file TEXT,
            uploaded_at TEXT,
            sold_at TEXT,
            redeemed_at TEXT,
            revoked_at TEXT,
            auth_data TEXT
        )
    """)
    conn.commit()
    conn.close()

# Init DB dulu
init_db()

# Restore dari Supabase jika SQLite kosong
existing = get_db().execute("SELECT COUNT(*) as c FROM accounts").fetchone()["c"]
if existing == 0:
    restored = supa_restore_from_cloud()
    if restored > 0:
        print(f"[supabase] Restored {restored} accounts from cloud")
    else:
        print("[supabase] No cloud data to restore")
else:
    print(f"[supabase] SQLite has {existing} accounts, skip restore")

# ============================================
# HELPERS
# ============================================
def generate_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part = lambda: "".join(secrets.choice(alphabet) for _ in range(4))
    return f"LEO-{part()}-{part()}-{part()}"

def row_to_dict(row):
    d = dict(row)
    if d.get("auth_data"):
        try:
            d["auth_data"] = json.loads(d["auth_data"])
        except:
            pass
    return d

def row_to_safe_dict(row):
    """Return row tanpa auth_data (untuk list/dashboard)."""
    d = dict(row)
    d.pop("auth_data", None)
    return d

# ============================================
# FASTAPI
# ============================================
app = FastAPI(title="Leonardo Account Manager API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================
# AUTH MIDDLEWARE
# ============================================
@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path

    # Public paths: login page, assets, login/logout API, redeem API (untuk buyer)
    if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES) or path == "/api/redeem" or path == "/favicon.ico":
        return await call_next(request)

    # Cek session
    if verify_session(request):
        return await call_next(request)

    # API calls → 401 JSON
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)

    # Web pages → redirect ke /login
    return RedirectResponse(url="/login", status_code=302)


# ============================================
# LOGIN / LOGOUT
# ============================================
LOGIN_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Login — Leonardo Account Manager</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    background: #0f172a;
    color: #e2e8f0;
    display: flex;
    justify-content: center;
    align-items: center;
    min-height: 100vh;
  }
  .login-card {
    background: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 40px;
    width: 100%;
    max-width: 360px;
    box-shadow: 0 4px 24px rgba(0,0,0,0.3);
  }
  h1 {
    font-size: 20px;
    margin-bottom: 24px;
    text-align: center;
    color: #818cf8;
  }
  input {
    width: 100%;
    padding: 12px 14px;
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 8px;
    color: #e2e8f0;
    font-size: 16px;
    margin-bottom: 16px;
    outline: none;
  }
  input:focus { border-color: #6366f1; }
  button {
    width: 100%;
    padding: 12px;
    background: #6366f1;
    border: none;
    border-radius: 8px;
    color: white;
    font-size: 16px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.2s;
  }
  button:hover { background: #4f46e5; }
  .error {
    color: #f87171;
    font-size: 14px;
    text-align: center;
    margin-bottom: 16px;
    display: none;
  }
</style>
</head>
<body>
  <div class="login-card">
    <h1>🔒 Leonardo Account Manager</h1>
    <div class="error" id="err">Password salah</div>
    <form id="form">
      <input type="password" id="password" placeholder="Password" autofocus>
      <button type="submit">Masuk</button>
    </form>
  </div>
  <script>
    document.getElementById('form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const password = document.getElementById('password').value;
      const res = await fetch('/api/login', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({password})
      });
      if (res.ok) {
        window.location.href = '/';
      } else {
        document.getElementById('err').style.display = 'block';
        document.getElementById('password').value = '';
      }
    });
  </script>
</body>
</html>"""

@app.get("/login")
async def login_page():
    return HTMLResponse(LOGIN_HTML)

class LoginRequest(BaseModel):
    password: str

@app.post("/api/login")
async def api_login(req: LoginRequest):
    if not verify_password(req.password):
        raise HTTPException(401, "Password salah")
    token = create_session()
    resp = JSONResponse({"status": "ok"})
    resp.set_cookie(
        key="session",
        value=token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=86400 * 7,
    )
    return resp

@app.post("/api/logout")
async def api_logout(request: Request):
    token = request.cookies.get("session")
    if token and token in SESSIONS:
        del SESSIONS[token]
    resp = JSONResponse({"status": "ok"})
    resp.delete_cookie("session")
    return resp

# ============================================
# API ENDPOINTS
# ============================================

@app.post("/api/accounts/import")
async def api_import_account(request: Request):
    """
    Import akun dari script auto-create di PC.
    Accept: single object, array, atau {accounts: [...]}.
    Menyimpan FULL auth data apa adanya (access_token, refresh_token, cookie, dll).
    Auto-generate kode unik LEO-XXXX-XXXX-XXXX.
    """
    raw = await request.body()
    try:
        data = json.loads(raw)
    except:
        raise HTTPException(400, "Invalid JSON")

    # Normalize ke list
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        if "accounts" in data and isinstance(data["accounts"], list):
            items = data["accounts"]
        else:
            items = [data]
    else:
        raise HTTPException(400, "Invalid format")

    conn = get_db()
    results = {"imported": 0, "skipped": 0, "details": []}
    now = datetime.now().isoformat()

    for item in items:
        email = item.get("email", "")
        credits = item.get("credits") or item.get("credit_balance") or 0
        auth_mode = item.get("auth_mode", "-")

        # Cek duplikat by email
        if email:
            existing = conn.execute("SELECT id FROM accounts WHERE email = ?", (email,)).fetchone()
            if existing:
                results["skipped"] += 1
                results["details"].append({"email": email, "status": "duplicate_skipped"})
                continue

        # Generate kode unik
        code = generate_code()
        while conn.execute("SELECT id FROM accounts WHERE code = ?", (code,)).fetchone():
            code = generate_code()

        # Tentukan name
        count = conn.execute("SELECT COUNT(*) as c FROM accounts").fetchone()["c"]
        name = f"Akun {count + 1}"

        # Simpan FULL auth data apa adanya
        auth_data = json.dumps(item, default=str)

        conn.execute("""
            INSERT INTO accounts (code, name, email, credits, auth_mode, status, source_file, uploaded_at, auth_data)
            VALUES (?, ?, ?, ?, ?, 'available', ?, ?, ?)
        """, (
            code, name, email or "", int(credits), auth_mode,
            item.get("source_file", "auto-create"),
            now, auth_data
        ))
        conn.commit()

        results["imported"] += 1
        results["details"].append({
            "email": email,
            "code": code,
            "name": name,
            "credits": credits,
            "status": "imported"
        })

        # Sync ke Supabase
        supa_sync_account({
            "code": code,
            "name": name,
            "email": email or "",
            "credits": int(credits),
            "auth_mode": auth_mode,
            "status": "available",
            "source_file": item.get("source_file", "auto-create"),
            "uploaded_at": now,
            "auth_data": item,
        })

    conn.close()
    return {"status": "ok", **results}


@app.get("/api/accounts")
async def api_get_accounts(status: Optional[str] = None):
    """Get semua akun. auth_data TIDAK dikirim di list (terlalu besar)."""
    conn = get_db()
    if status:
        rows = conn.execute("SELECT * FROM accounts WHERE status = ? ORDER BY id DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM accounts ORDER BY id DESC").fetchall()
    conn.close()

    accounts = [row_to_safe_dict(r) for r in rows]

    total = len(accounts)
    available = sum(1 for a in accounts if a["status"] == "available")
    sold = sum(1 for a in accounts if a["status"] == "sold")
    redeemed = sum(1 for a in accounts if a["status"] == "redeemed")
    revoked = sum(1 for a in accounts if a["status"] == "revoked")
    total_credits = sum(a["credits"] for a in accounts if a["status"] in ("available", "sold"))

    return {
        "total": total,
        "available": available,
        "sold": sold,
        "redeemed": redeemed,
        "revoked": revoked,
        "total_credits": total_credits,
        "accounts": accounts,
    }


@app.get("/api/accounts/{account_id}")
async def api_get_account_detail(account_id: int):
    """Get detail 1 akun TERMASUK full auth_data."""
    conn = get_db()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Account not found")
    return row_to_dict(row)


@app.post("/api/accounts/{account_id}/sold")
async def api_mark_sold(account_id: int):
    """Tandai akun terjual."""
    conn = get_db()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Account not found")
    conn.execute("UPDATE accounts SET status = 'sold', sold_at = ? WHERE id = ?",
                 (datetime.now().isoformat(), account_id))
    conn.commit()
    conn.close()
    return {"status": "ok", "message": "Account marked as sold"}


@app.post("/api/accounts/{account_id}/revoke")
async def api_revoke(account_id: int):
    """Blokir akun."""
    conn = get_db()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Account not found")
    conn.execute("UPDATE accounts SET status = 'revoked', revoked_at = ? WHERE id = ?",
                 (datetime.now().isoformat(), account_id))
    conn.commit()
    conn.close()
    return {"status": "ok", "message": "Account revoked"}


@app.delete("/api/accounts/{account_id}")
async def api_delete_account(account_id: int):
    """Hapus akun dari inventory."""
    conn = get_db()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Account not found")
    account = row_to_dict(row)
    conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()

    # Sync ke Supabase
    if account.get("code"):
        supa_delete_account(account["code"])

    return {"status": "ok", "message": "Account deleted"}


class RedeemRequest(BaseModel):
    code: str

@app.post("/api/redeem")
async def api_redeem(req: RedeemRequest):
    """Redeem kode unik. Buyer input kode → akun ditandai redeemed."""
    code = req.code.strip().upper()
    if not code:
        raise HTTPException(400, "Code is required")

    conn = get_db()
    row = conn.execute("SELECT * FROM accounts WHERE code = ?", (code,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Code not found")

    account = row_to_dict(row)

    if account["status"] == "revoked":
        conn.close()
        raise HTTPException(403, "Account is blocked")

    # Redeem bisa berkali-kali (user login di HP & PC, dll).
    # Tapi tetap tandai status redeemed + update redeemed_at.
    now = datetime.now().isoformat()
    conn.execute("""
        UPDATE accounts SET status = 'redeemed', redeemed_at = ?, sold_at = COALESCE(sold_at, ?)
        WHERE code = ?
    """, (now, now, code))
    conn.commit()
    conn.close()

    # Sync ke Supabase
    supa_sync_account({
        "code": code,
        "status": "redeemed",
        "redeemed_at": now,
        "sold_at": now,
    })

    return {
        "status": "ok",
        "account": account["name"],
        "credits": account["credits"],
        "code": code,
        "auth_data": account["auth_data"],
    }


@app.get("/api/accounts/export")
async def api_export():
    """Export semua inventory TERMASUK full auth_data."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM accounts ORDER BY id").fetchall()
    conn.close()
    accounts = [row_to_dict(r) for r in rows]
    return {"accounts": accounts}


@app.post("/api/accounts/clear-all")
async def api_clear_all():
    """Hapus semua inventory."""
    conn = get_db()
    conn.execute("DELETE FROM accounts")
    conn.execute("DELETE FROM sqlite_sequence WHERE name = 'accounts'")
    conn.commit()
    conn.close()

    # Sync ke Supabase
    supa_clear_all()

    return {"status": "ok", "message": "All accounts cleared"}


@app.get("/api/stats")
async def api_stats():
    """Summary stats untuk dashboard."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM accounts").fetchall()
    conn.close()
    accounts = [row_to_safe_dict(r) for r in rows]

    return {
        "total": len(accounts),
        "available": sum(1 for a in accounts if a["status"] == "available"),
        "sold": sum(1 for a in accounts if a["status"] == "sold"),
        "redeemed": sum(1 for a in accounts if a["status"] == "redeemed"),
        "revoked": sum(1 for a in accounts if a["status"] == "revoked"),
        "total_credits": sum(a["credits"] for a in accounts if a["status"] in ("available", "sold")),
    }


# ============================================
# SERVE FRONTEND
# ============================================
if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="dist")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=1941)
