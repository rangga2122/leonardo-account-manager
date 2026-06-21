"""
Leonardo Account Manager — Backend API
FastAPI server untuk mengelola akun Leonardo AI (inventory, kode unik, redeem).
Tidak menyimpan token/cookie di response — field sensitif di-strip saat import.
"""
import os
import json
import sqlite3
import secrets
import string
import time
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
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

# Field sensitif yang di-strip saat import
SENSITIVE_KEYS = {
    "access_token", "refresh_token", "session_token", "session_cookie",
    "cookie_header", "all_cookies", "leonardo_cookies", "cookie",
    "localStorage", "sessionStorage", "user_info",
}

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
            safe_meta TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

# ============================================
# HELPERS
# ============================================
def generate_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part = lambda: "".join(secrets.choice(alphabet) for _ in range(4))
    return f"LEO-{part()}-{part()}-{part()}"

def scrub_account(raw: dict) -> dict:
    """Buang field sensitif dari akun."""
    clean = {}
    for k, v in (raw or {}).items():
        if k not in SENSITIVE_KEYS:
            clean[k] = v
    return clean

def row_to_dict(row):
    d = dict(row)
    if d.get("safe_meta"):
        try:
            d["safe_meta"] = json.loads(d["safe_meta"])
        except:
            pass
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
# API ENDPOINTS
# ============================================

class AccountImport(BaseModel):
    """Format upload akun dari PC/script auto-create."""
    email: str = ""
    credits: int = 0
    auth_mode: str = "-"
    access_token: str = ""  # diterima tapi di-strip, tidak disimpan
    refresh_token: str = ""
    cookie: str = ""
    session_cookie: str = ""
    all_cookies: str = ""
    # Field tambahan opsional
    source: str = "auto-create"
    last_refresh_at: str = ""
    next_refresh_at: str = ""


@app.post("/api/accounts/import")
async def api_import_account(request: Request):
    """
    Import akun dari script auto-create di PC.
    Accept: single object atau array of objects.
    Field sensitif (token, cookie) diterima tapi TIDAK disimpan.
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
        # Bisa {accounts: [...]} atau single object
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

        # Scrub sensitive data
        clean = scrub_account(item)

        # Tentukan name
        count = conn.execute("SELECT COUNT(*) as c FROM accounts").fetchone()["c"]
        name = f"Akun {count + 1}"

        safe_meta = json.dumps({
            "source": item.get("source", "auto-create"),
            "lastRefreshAt": item.get("last_refresh_at"),
            "nextRefreshAt": item.get("next_refresh_at"),
            "hasSensitiveDataRemoved": True,
            **{k: v for k, v in clean.items() if k not in ("email", "credits", "auth_mode")}
        })

        conn.execute("""
            INSERT INTO accounts (code, name, email, credits, auth_mode, status, source_file, uploaded_at, safe_meta)
            VALUES (?, ?, ?, ?, ?, 'available', ?, ?, ?)
        """, (
            code, name, email or "", int(credits), auth_mode,
            item.get("source_file", "auto-create"),
            now, safe_meta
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

    conn.close()
    return {"status": "ok", **results}


@app.get("/api/accounts")
async def api_get_accounts(status: Optional[str] = None):
    """Get semua akun. Optional filter by status."""
    conn = get_db()
    if status:
        rows = conn.execute("SELECT * FROM accounts WHERE status = ? ORDER BY id DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM accounts ORDER BY id DESC").fetchall()
    conn.close()

    accounts = [row_to_dict(r) for r in rows]

    # Stats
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
    conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()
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
    if account["status"] == "redeemed":
        conn.close()
        raise HTTPException(409, "Code already redeemed")

    now = datetime.now().isoformat()
    conn.execute("""
        UPDATE accounts SET status = 'redeemed', redeemed_at = ?, sold_at = COALESCE(sold_at, ?)
        WHERE code = ?
    """, (now, now, code))
    conn.commit()
    conn.close()

    return {
        "status": "ok",
        "account": account["name"],
        "credits": account["credits"],
        "code": code,
    }


@app.get("/api/accounts/export")
async def api_export():
    """Export semua inventory (safe, tanpa token)."""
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
    return {"status": "ok", "message": "All accounts cleared"}


@app.get("/api/stats")
async def api_stats():
    """Summary stats untuk dashboard."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM accounts").fetchall()
    conn.close()
    accounts = [row_to_dict(r) for r in rows]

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
