#!/bin/bash
# Deploy Leonardo Account Manager — Supabase as source of truth
# Data aman di Supabase cloud, SQLite hanya cache lokal
set -e

REPO_DIR="/home/ubuntu/leonardo-account-manager"
IMAGE_NAME="leonardo-account-manager"
CONTAINER_NAME="leonardo-account-manager"

# Get Supabase service key
TOKEN=$(grep '^SUPABASE_ACCESS_TOKEN=' ~/.hermes/.env | cut -d= -f2)
SERVICE_KEY=$(curl -s -H "Authorization: Bearer $TOKEN" \
  "https://api.supabase.com/v1/projects/szkyrhmjzduydluqyuby/api-keys" \
  | python3 -c "import json,sys; k=json.load(sys.stdin); print([x['api_key'] for x in k if x['name']=='service_role'][0])")

echo "Building image..."
sudo docker build -t "$IMAGE_NAME" "$REPO_DIR"

echo "Removing old container..."
sudo docker rm -f "$CONTAINER_NAME" 2>/dev/null || true

echo "Starting new container..."
sudo docker run -d \
  --name "$CONTAINER_NAME" \
  --network coolify \
  --restart unless-stopped \
  -v "$REPO_DIR/data:/app/data" \
  -e SUPABASE_URL=https://szkyrhmjzduydluqyuby.supabase.co \
  -e "SUPABASE_KEY=$SERVICE_KEY" \
  --label "traefik.enable=true" \
  --label "traefik.http.routers.leonardo-akun.rule=Host(\`akunleonardo.azkazamdigital.com\`)" \
  --label "traefik.http.routers.leonardo-akun.entrypoints=https" \
  --label "traefik.http.routers.leonardo-akun.tls=true" \
  --label "traefik.http.services.leonardo-akun.loadbalancer.server.port=1941" \
  "$IMAGE_NAME"

echo ""
sleep 3
echo "=== Logs ==="
sudo docker logs "$CONTAINER_NAME" 2>&1 | tail -10
echo ""
echo "=== Health check ==="
curl -sk https://akunleonardo.azkazamdigital.com/api/stats | python3 -m json.tool
