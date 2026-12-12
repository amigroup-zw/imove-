#!/bin/bash
# imove — Oracle Always Free setup script.
# Run on a fresh Ubuntu VM (ARM Ampere or AMD) as the default 'ubuntu' user.
set -euo pipefail

echo "[imove] 1/4 installing Docker + Compose plugin"
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update -y
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"

echo "[imove] 2/4 cloning repository"
if [ ! -d imove- ]; then
  git clone https://github.com/amigroup-zw/imove-.git
fi
cd imove-

echo "[imove] 3/4 generating secrets (.env)"
if [ ! -f .env ]; then
  cat > .env <<EOF
POSTGRES_PASSWORD=$(openssl rand -hex 16)
OBJECT_STORE_ACCESS_KEY=imove
OBJECT_STORE_SECRET_KEY=$(openssl rand -hex 16)
EOF
fi

echo "[imove] 4/4 building and starting the stack"
sudo docker compose -f docker-compose.prod.yml up -d --build

echo ""
echo "[imove] done. The app is at http://$(curl -s ifconfig.me)/  (login: demo@imove.local / imove-demo)"
