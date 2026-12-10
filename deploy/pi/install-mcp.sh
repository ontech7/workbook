#!/bin/sh
# Run ON THE PI with sudo, from the copy of this repo (only with the user's yes):
#   sudo ./deploy/pi/install-mcp.sh
# Builds the image workbook-mcp:local and prepares /etc/workbook-mcp (token, serve.json). The token is created
# once and never printed; read it with: sudo cat /etc/workbook-mcp/token
set -eu
[ "$(id -u)" -eq 0 ] || { echo "Run it with sudo"; exit 1; }
REPO=$(cd "$(dirname "$0")/../.." && pwd)
install -d -m 0750 -o root -g 1000 /etc/workbook-mcp
if [ ! -s /etc/workbook-mcp/token ]; then
  umask 077
  python3 -c "import secrets; print(secrets.token_urlsafe(32))" > /etc/workbook-mcp/token
fi
chown 1000:1000 /etc/workbook-mcp/token
chmod 0400 /etc/workbook-mcp/token
printf '%s\n' '{"TCP": {"8765": {"TCPForward": "workbook-mcp:8765"}}}' > /etc/workbook-mcp/serve.json
chmod 0644 /etc/workbook-mcp/serve.json
docker build --network host -t workbook-mcp:local -f "$REPO/deploy/pi/Dockerfile" "$REPO"
echo ">> image workbook-mcp:local ready; token in /etc/workbook-mcp/token (not printed)"
echo ">> if the Coolify service already exists, restart it to use the new image"
