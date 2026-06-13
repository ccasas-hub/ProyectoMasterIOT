#!/bin/bash
# ============================================================
#  setup_thingsboard.sh
#  Instala y arranca todo el stack ThingsBoard en Zorin OS
#
#  Ejecución:
#    chmod +x setup_thingsboard.sh
#    ./setup_thingsboard.sh
#
#  Requisitos previos:
#    - Docker instalado  (si no: script lo instala)
#    - Python 3.9+
#    - Mosquitto corriendo en el mismo PC
# ============================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log()     { echo -e "${GREEN}[OK]${NC}  $1"; }
warn()    { echo -e "${YELLOW}[!!]${NC}  $1"; }
error()   { echo -e "${RED}[ERR]${NC} $1"; exit 1; }
section() { echo -e "\n${BLUE}══ $1 ══${NC}"; }

# ── Directorio del script ──────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TB_DIR="$SCRIPT_DIR"
PROVISION_DIR="$TB_DIR/provisioning"
BACKEND_DIR="$TB_DIR/backend_integration"

section "1. Verificar Docker"
if ! command -v docker &>/dev/null; then
    warn "Docker no encontrado. Instalando..."
    curl -fsSL https://get.docker.com | sudo sh
    sudo usermod -aG docker "$USER"
    warn "Docker instalado. REINICIA la sesión y vuelve a ejecutar este script."
    exit 0
fi
log "Docker $(docker --version | awk '{print $3}' | tr -d ',')"

if ! command -v docker-compose &>/dev/null && ! docker compose version &>/dev/null 2>&1; then
    warn "docker-compose no encontrado. Instalando plugin..."
    sudo apt-get update -qq
    sudo apt-get install -y docker-compose-plugin
fi
log "Docker Compose OK"


section "2. Crear directorios de datos ThingsBoard"
sudo mkdir -p /var/thingsboard/data
sudo mkdir -p /var/thingsboard/logs
sudo mkdir -p /var/thingsboard/postgres
sudo chown -R "$USER:$USER" /var/thingsboard 2>/dev/null || true
log "Directorios creados en /var/thingsboard/"


section "3. Arrancar ThingsBoard con Docker Compose"
cd "$TB_DIR"

if docker ps --format '{{.Names}}' | grep -q '^thingsboard$'; then
    warn "ThingsBoard ya está corriendo. Omitiendo arranque."
else
    docker compose up -d
    log "Contenedores arrancados"
fi


section "4. Esperar a que ThingsBoard esté listo"
echo "   Primera vez puede tardar 2-3 minutos (inicializa BD)..."
MAX_WAIT=180
ELAPSED=0
while [ $ELAPSED -lt $MAX_WAIT ]; do
    if curl -sf "http://localhost:8080/api/noauth/activate" -o /dev/null 2>/dev/null; then
        log "ThingsBoard responde en http://localhost:8080"
        break
    fi
    # También aceptar 404 (TB está arriba pero la ruta no existe)
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8080/ 2>/dev/null || echo "0")
    if [[ "$HTTP_CODE" =~ ^[2-4] ]]; then
        log "ThingsBoard responde (HTTP $HTTP_CODE)"
        break
    fi
    echo -ne "   Esperando... ${ELAPSED}s / ${MAX_WAIT}s\r"
    sleep 5
    ELAPSED=$((ELAPSED + 5))
done

if [ $ELAPSED -ge $MAX_WAIT ]; then
    error "ThingsBoard no respondió tras ${MAX_WAIT}s. Comprueba: docker logs thingsboard"
fi


section "5. Instalar dependencias Python del forwarder"
cd "$BACKEND_DIR"
if command -v pip3 &>/dev/null; then
    pip3 install paho-mqtt requests python-dotenv --break-system-packages --quiet
    log "Dependencias Python instaladas"
else
    warn "pip3 no encontrado. Instala con: sudo apt install python3-pip"
fi


section "6. Ejecutar provisioning de ThingsBoard"
cd "$PROVISION_DIR"
# Instalar requests si no está
pip3 install requests --break-system-packages --quiet 2>/dev/null || true

python3 provision_thingsboard.py

# Copiar device_tokens.json al directorio del forwarder
if [ -f "device_tokens.json" ]; then
    cp device_tokens.json "$BACKEND_DIR/device_tokens.json"
    log "Tokens copiados a $BACKEND_DIR/device_tokens.json"
fi


section "7. Crear servicio systemd para tb_forwarder"
SERVICE_FILE="/etc/systemd/system/tb-forwarder.service"

sudo tee "$SERVICE_FILE" > /dev/null << EOF
[Unit]
Description=ThingsBoard IPS Forwarder
After=network.target mosquitto.service
Wants=mosquitto.service

[Service]
Type=simple
User=$USER
WorkingDirectory=$BACKEND_DIR
ExecStart=$(command -v python3) $BACKEND_DIR/tb_forwarder.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable tb-forwarder
sudo systemctl start tb-forwarder
log "Servicio tb-forwarder creado y arrancado"


section "✅ Instalación completada"
echo ""
echo "  ThingsBoard UI  →  http://localhost:8080"
echo "  Usuario         →  tenant@thingsboard.org"
echo "  Contraseña      →  tenant"
echo ""
echo "  Estado del forwarder:"
sudo systemctl status tb-forwarder --no-pager -l || true
echo ""
echo "  Logs en tiempo real:"
echo "    sudo journalctl -u tb-forwarder -f"
echo ""
echo "  Estado de los contenedores:"
docker compose -f "$TB_DIR/docker-compose.yml" ps
echo ""
warn "IMPORTANTE: Cambia la contraseña de ThingsBoard tras el primer login."
