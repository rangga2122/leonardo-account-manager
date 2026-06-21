#!/bin/bash
# Bulk sync semua akun dari SQLite ke Supabase
SERVICE_KEY=$(cat /tmp/supa_service_key.txt | tr -d '[:space:]')
SUPA="https://szkyrhmjzduydluqyuby.supabase.co"

echo "=== Clear Supabase first ==="
curl -s -X DELETE "$SUPA/rest/v1/leonardo_accounts?code=neq.NULL" \
  -H "apikey: $SERVICE_KEY" -H "Authorization: Bearer *** ""
echo "=== Export from server ==="
DATA=$(curl -sk https://akunleonardo.azkazamdigital.com/api/accounts/export)
COUNT=$(echo "$DATA" | python3 -c "import json,sys; print(len(json.load(sys.stdin)['accounts']))")
echo "Accounts to sync: $COUNT"

echo "=== Bulk insert to Supabase ==="
echo "$DATA" | python3 -c "
import json, sys, urllib.request

data = json.load(sys.stdin)
accounts = data['accounts']
service_key = '$SERVICE_KEY'
url = 'https://szkyrhmjzduydluqyuby.supabase.co/rest/v1/leonardo_accounts'

for a in accounts:
    payload = {
        'code': a.get('code'),
        'name': a.get('name'),
        'email': a.get('email'),
        'credits': a.get('credits', 0),
        'auth_mode': a.get('auth_mode', '-'),
        'status': a.get('status', 'available'),
        'source_file': a.get('source_file'),
        'uploaded_at': a.get('uploaded_at'),
        'sold_at': a.get('sold_at'),
        'redeemed_at': a.get('redeemed_at'),
        'revoked_at': a.get('revoked_at'),
        'auth_data': a.get('auth_data'),
    }
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        'apikey': service_key,
        'Authorization': f'Bearer {service_key}',
        'Content-Type': 'application/json',
        'Prefer': 'return=minimal'
    }, method='POST')
    try:
        urllib.request.urlopen(req, timeout=10)
        print(f'  OK: {payload[\"code\"]} - {payload[\"name\"]}')
    except Exception as e:
        print(f'  FAIL: {payload[\"code\"]} - {e}')
"

echo ""
echo "=== Verify ==="
COUNT2=$(curl -s "$SUPA/rest/v1/leonardo_accounts?select=code" -H "apikey: $SERVICE_KEY" -H "Authorization: Bearer *** | python3 -c "import json,sys; print(len(json.load(sys.stdin)))")
echo "Supabase now: $COUNT2 accounts"
