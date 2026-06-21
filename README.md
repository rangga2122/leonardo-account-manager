# Leonardo Account Manager Web

React + Vite dashboard untuk mengelola kode unik dan status inventory akun secara aman.

Catatan penting: project ini sengaja tidak menyimpan, mengirim, atau membagikan cookies, bearer token, localStorage, sessionStorage, atau data login akun. Saat JSON akun di-import, field sensitif otomatis dibuang dari inventory web.

## Jalankan

```bash
cd leonardo_account_manager_web
npm install
npm run dev
```

## Fitur

- Import file JSON akun satuan atau `leonardo_accounts.json`.
- Generate kode unik format `LEO-XXXX-XXXX-XXXX`.
- Tampilkan akun sebagai `Akun 1`, `Akun 2`, dan seterusnya.
- Mark akun sebagai `Terjual`, `Dipakai`, atau `Diblokir`.
- Simulasi redeem kode.
- Export inventory aman.

## Kontrak API Aman

Contoh endpoint backend yang aman untuk nanti:

```http
POST /api/safe-accounts/import
```

```json
{
  "code": "LEO-XXXX-XXXX-XXXX",
  "name": "Akun 1",
  "credits": 8370,
  "status": "available"
}
```

```http
POST /api/safe-accounts/redeem
```

```json
{
  "code": "LEO-XXXX-XXXX-XXXX"
}
```

Response:

```json
{
  "status": "ok",
  "account": "Akun 1",
  "credits": 8370,
  "sold": true
}
```

Ekstensi Chrome boleh memakai endpoint redeem ini untuk validasi kode, tetapi tidak untuk menerima cookies/token akun.
