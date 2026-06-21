# Leonardo Account Manager

React + Vite frontend + FastAPI backend untuk mengelola akun Leonardo AI.

Script auto-create di PC kirim JSON lengkap (access_token, refresh_token, cookie, dll) ke server. Server menyimpan **full auth data** apa adanya di SQLite.

## Jalankan

### Development
```bash
npm install
npm run dev      # frontend :5173
python server.py # backend :1941
```

### Production (Docker)
```bash
docker build -t leonardo-account-manager .
docker run -d -p 1941:1941 -v $(pwd)/data:/app/data leonardo-account-manager
```

## API Endpoints

### Import akun (dari script auto-create di PC)
```http
POST /api/accounts/import
Content-Type: application/json
```

Single akun:
```json
{
  "email": "xxx@mozmail.com",
  "credits": 8435,
  "auth_mode": "canva-sso",
  "access_token": "eyJraWQiOi...",
  "refresh_token": "eyJraWQiOi...",
  "session_cookie": "__Secure-...",
  "all_cookies": "...",
  "expires_at": 1782013367,
  "captured_at": "2026-06-21T08:58:05"
}
```

Bulk (array):
```json
[
  {"email": "a@mozmail.com", "credits": 8435, "access_token": "...", "refresh_token": "..."},
  {"email": "b@mozmail.com", "credits": 8500, "access_token": "...", "refresh_token": "..."}
]
```

Response:
```json
{
  "status": "ok",
  "imported": 1,
  "skipped": 0,
  "details": [
    {"email": "xxx@mozmail.com", "code": "LEO-XXXX-XXXX-XXXX", "name": "Akun 1", "credits": 8435}
  ]
}
```

### List akun (tanpa auth_data)
```http
GET /api/accounts
GET /api/accounts?status=available
```

### Detail akun (dengan full auth_data)
```http
GET /api/accounts/{id}
```

### Mark sold / revoke / delete
```http
POST /api/accounts/{id}/sold
POST /api/accounts/{id}/revoke
DELETE /api/accounts/{id}
```

### Redeem kode
```http
POST /api/redeem
{"code": "LEO-XXXX-XXXX-XXXX"}
```

### Export semua (dengan auth_data)
```http
GET /api/accounts/export
```

### Stats
```http
GET /api/stats
```

### Clear all
```http
POST /api/accounts/clear-all
```

## Contoh script auto-create (PC → Server)

```python
import requests

# Setelah capture auth selesai di script auto-create
account_data = {
    "email": email,
    "credits": credits,
    "auth_mode": "canva-sso",
    "access_token": access_token,
    "refresh_token": refresh_token,
    "session_cookie": session_cookie,
    "all_cookies": all_cookies,
    "expires_at": expires_at,
    "captured_at": captured_at,
}

r = requests.post(
    "https://account-manager.azkazamdigital.com/api/accounts/import",
    json=account_data
)
print(r.json())
```

## Fitur

- Import JSON akun (single/bulk) — full auth data disimpan apa adanya
- Auto-generate kode unik `LEO-XXXX-XXXX-XXXX`
- Mark akun: Tersedia → Terjual → Dipakai (redeem), atau Diblokir
- Duplicate detection by email
- Export inventory (lengkap dengan auth_data)
- Dark theme, responsive mobile
- SQLite storage (persistent)
