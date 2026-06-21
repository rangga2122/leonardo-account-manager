#!/bin/bash
set -e

SERVICE_KEY=$(cat /tmp/supa_service_key.txt | tr -d '[:space:]')
echo "Service key: ${SERVICE_KEY:0:20}..."

# Build
cd /home/ubuntu/leonardo-account-manager
sudo docker build -t leonardo-account-manager .

# Remove old
sudo docker rm -f leonardo-account-manager 2>/dev/null || true

# Run with Supabase env
sudo docker run -d \
  --name leonardo-account-manager \
  --network coolify \
  --restart unless-stopped \
  -v /home/ubuntu/leonardo-account-manager/data:/app/data \
  -v /home/ubuntu/leonardo-account-manager/backups:/app/data/backups \
  -e SUPABASE_URL=https://szkyrhmjzduydluqyuby.supabase.co \
  -e "SUPABASE_KEY=$SERVICE_KEY" \
  --label "traefik.enable=true" \
  --label "traefik.http.routers.leonardo-akun.rule=Host(\`akunleonardo.azkazamdigital.com\`)" \
  --label "traefik.http.routers.leonardo-akun.entrypoints=https" \
  --label "traefik.http.routers.leonardo-akun.tls=true" \
  --label "traefik.http.services.leonardo-akun.loadbalancer.server.port=1941" \
  leonardo-account-manager

echo ""
echo "Container started"
sleep 3
sudo docker logs leonardo-account-manager 2>&1 | tail -10
