"""
============================================================
  tb_forwarder.py
  Puente entre el backend FastAPI/MQTT y ThingsBoard

  Responsabilidades:
    - Suscribirse al broker Mosquitto local (mismos topics
      que ya usa el backend FastAPI)
    - Recibir posiciones calculadas del backend (via cola
      asyncio o nuevo topic MQTT: ips/position/<tag_id>)
    - Enviar telemetría a ThingsBoard via HTTP REST API
      (sin MQTT para no mezclar brokers)
    - Detectar tags fuera de zona y crear alarmas en TB
    - Publicar heartbeat de anchors

  Topics MQTT escuchados:
    ips/position/<tag_id>   → posición calculada por el backend
    ips/rssi/<anchor>/<tag> → RSSI crudo (para estado de anchors)

  Formato esperado en ips/position/<tag_id>:
    {
      "tag":    "TAG_01",
      "x":      4.5,
      "y":      3.2,
      "floor":  0,
      "ts":     1234567890,
      "anchors_used": 3
    }

  Uso:
    pip install paho-mqtt requests python-dotenv
    python3 tb_forwarder.py

  Variables de entorno (.env):
    MQTT_BROKER      = localhost
    MQTT_PORT        = 1883
    MQTT_USER        = (vacío si sin auth)
    MQTT_PASSWORD    = (vacío si sin auth)
    TB_URL           = http://localhost:8080
    ZONE_X_MIN       = 0.0
    ZONE_X_MAX       = 12.0
    ZONE_Y_MIN       = 0.0
    ZONE_Y_MAX       = 12.0
    STALE_TIMEOUT_S  = 30
============================================================
"""

import os
import json
import time
import threading
import logging
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
import requests
from dotenv import load_dotenv

# ── Config ─────────────────────────────────────────────────
load_dotenv()

MQTT_BROKER     = os.getenv("MQTT_BROKER",     "localhost")
MQTT_PORT       = int(os.getenv("MQTT_PORT",   "1883"))
MQTT_USER       = os.getenv("MQTT_USER",       "")
MQTT_PASSWORD   = os.getenv("MQTT_PASSWORD",   "")
MQTT_BASE_TOPIC = os.getenv("MQTT_BASE_TOPIC", "ips")

TB_URL          = os.getenv("TB_URL",          "http://localhost:8080")

ZONE_X_MIN      = float(os.getenv("ZONE_X_MIN", "0.0"))
ZONE_X_MAX      = float(os.getenv("ZONE_X_MAX", "12.0"))
ZONE_Y_MIN      = float(os.getenv("ZONE_Y_MIN", "0.0"))
ZONE_Y_MAX      = float(os.getenv("ZONE_Y_MAX", "12.0"))

STALE_TIMEOUT_S = int(os.getenv("STALE_TIMEOUT_S", "30"))

# Fichero generado por provision_thingsboard.py
TOKENS_FILE     = os.getenv("TOKENS_FILE", "device_tokens.json")

# ── Logging ────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("tb_forwarder")

# ── Estado global ──────────────────────────────────────────
_tokens: dict[str, str] = {}         # device_id → TB access token
_last_seen: dict[str, float] = {}    # tag_id → timestamp último dato
_active_alarms: set[str] = set()     # tag_ids con alarma activa
_lock = threading.Lock()

# ── ThingsBoard REST helpers ───────────────────────────────

def tb_send_telemetry(device_token: str, telemetry: dict) -> bool:
    """Envía telemetría a un device TB via HTTP."""
    url = f"{TB_URL}/api/v1/{device_token}/telemetry"
    try:
        r = requests.post(url, json=telemetry, timeout=5)
        return r.status_code == 200
    except Exception as e:
        log.warning(f"[TB] Error enviando telemetría: {e}")
        return False


def tb_send_attributes(device_token: str, attributes: dict) -> bool:
    """Actualiza atributos de cliente de un device TB."""
    url = f"{TB_URL}/api/v1/{device_token}/attributes"
    try:
        r = requests.post(url, json=attributes, timeout=5)
        return r.status_code == 200
    except Exception as e:
        log.warning(f"[TB] Error enviando atributos: {e}")
        return False


def tb_create_alarm(admin_token: str, device_id: str,
                    alarm_type: str, severity: str, details: dict) -> bool:
    """Crea una alarma en ThingsBoard (requiere JWT admin, no device token)."""
    url = f"{TB_URL}/api/alarm"
    payload = {
        "originator": {"entityType": "DEVICE", "id": device_id},
        "type":       alarm_type,
        "severity":   severity,    # CRITICAL, MAJOR, MINOR, WARNING, INDETERMINATE
        "status":     "ACTIVE_UNACK",
        "details":    {"description": json.dumps(details)}
    }
    headers = {
        "Content-Type":    "application/json",
        "X-Authorization": f"Bearer {admin_token}"
    }
    try:
        r = requests.post(url, json=payload, headers=headers, timeout=5)
        return r.status_code == 200
    except Exception as e:
        log.warning(f"[TB] Error creando alarma: {e}")
        return False

# ── Zona check ─────────────────────────────────────────────

def is_in_zone(x: float, y: float) -> bool:
    return ZONE_X_MIN <= x <= ZONE_X_MAX and ZONE_Y_MIN <= y <= ZONE_Y_MAX

# ── Procesamiento de mensajes MQTT ────────────────────────

def handle_position(tag_id: str, payload: dict):
    """
    Recibe una posición calculada y la envía a ThingsBoard.
    Detecta salida de zona y crea alarma.
    """
    token = _tokens.get(tag_id)
    if not token:
        log.debug(f"[POS] Sin token para {tag_id}, ignorando")
        return

    x      = payload.get("x", 0.0)
    y      = payload.get("y", 0.0)
    floor  = payload.get("floor", 0)
    ts     = payload.get("ts", int(time.time() * 1000))
    anchors_used = payload.get("anchors_used", 0)

    in_zone = is_in_zone(x, y)
    now_str = datetime.now(timezone.utc).isoformat()

    # Telemetría enviada a TB
    telemetry = {
        "xPos":            x,
        "yPos":            y,
        "floor":        floor,
        "in_zone":      in_zone,
        "anchors_used": anchors_used,
        "last_seen":    now_str,
        "status":       "active",
    }

    ok = tb_send_telemetry(token, telemetry)
    if ok:
        log.info(f"[TB] {tag_id} → x={x:.2f} y={y:.2f} "
                 f"{'✓ en zona' if in_zone else '⚠ FUERA DE ZONA'}")
    
    # Actualizar timestamp local
    with _lock:
        _last_seen[tag_id] = time.time()
        
        # Gestión de alarma de zona
        if not in_zone and tag_id not in _active_alarms:
            _active_alarms.add(tag_id)
            # Usamos telemetría simple para la alarma (la regla de TB la dispara)
            tb_send_telemetry(token, {"zone_alarm": True,
                                      "alarm_detail": f"Tag fuera de zona: x={x:.1f}, y={y:.1f}"})
            log.warning(f"[ALARM] {tag_id} FUERA DE ZONA ({x:.1f}, {y:.1f})")
        
        elif in_zone and tag_id in _active_alarms:
            _active_alarms.discard(tag_id)
            tb_send_telemetry(token, {"zone_alarm": False, "alarm_detail": ""})
            log.info(f"[ALARM] {tag_id} regresó a zona — alarma borrada")


def handle_rssi(anchor_id: str, tag_id: str, payload: dict):
    """
    Recibe RSSI crudo y actualiza heartbeat del anchor en TB.
    También registra que el tag está activo.
    """
    anchor_token = _tokens.get(anchor_id)
    if not anchor_token:
        return

    rssi     = payload.get("rssi",     0)
    rssi_raw = payload.get("rssi_raw", 0)

    # Telemetría del anchor: qué tags ve y con qué RSSI
    tb_send_telemetry(anchor_token, {
        f"rssi_{tag_id}":     rssi,
        f"rssi_raw_{tag_id}": rssi_raw,
        "last_active":        datetime.now(timezone.utc).isoformat(),
        "status":             "online",
    })


# ── MQTT callbacks ─────────────────────────────────────────

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        log.info(f"[MQTT] Conectado al broker {MQTT_BROKER}:{MQTT_PORT}")
        # Suscribirse a posiciones calculadas
        client.subscribe(f"{MQTT_BASE_TOPIC}/position/#")
        # Suscribirse a RSSI de anchors
        client.subscribe(f"{MQTT_BASE_TOPIC}/rssi/#")
        log.info(f"[MQTT] Suscrito a {MQTT_BASE_TOPIC}/position/# y rssi/#")
    else:
        log.error(f"[MQTT] Error de conexión rc={rc}")


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        topic   = msg.topic
        parts   = topic.split("/")

        # ips/position/TAG_01
        if len(parts) == 3 and parts[1] == "position":
            tag_id = parts[2]
            handle_position(tag_id, payload)

        # ips/rssi/anchor_01/TAG_01
        elif len(parts) == 4 and parts[1] == "rssi":
            anchor_id = parts[2]
            tag_id    = parts[3]
            handle_rssi(anchor_id, tag_id, payload)

    except json.JSONDecodeError:
        log.warning(f"[MQTT] JSON inválido en {msg.topic}")
    except Exception as e:
        log.error(f"[MQTT] Error procesando mensaje: {e}")


def on_disconnect(client, userdata, rc, properties=None):
    if rc != 0:
        log.warning(f"[MQTT] Desconexión inesperada (rc={rc}), reconectando...")


# ── Watchdog: tags sin datos → status inactive ─────────────

def stale_watchdog():
    """
    Hilo que cada 10s comprueba si algún tag lleva más de
    STALE_TIMEOUT_S sin datos y actualiza su estado en TB.
    """
    while True:
        time.sleep(10)
        now = time.time()
        with _lock:
            for tag_id, last in list(_last_seen.items()):
                if (now - last) > STALE_TIMEOUT_S:
                    token = _tokens.get(tag_id)
                    if token:
                        tb_send_telemetry(token, {
                            "status":    "inactive",
                            "in_zone":   False,
                            "zone_alarm": False,
                        })
                        log.info(f"[WATCHDOG] {tag_id} marcado como inactivo "
                                 f"({int(now - last)}s sin datos)")
                    # No lo eliminamos, solo marcamos


# ── Carga de tokens ────────────────────────────────────────

def load_tokens():
    global _tokens
    try:
        with open(TOKENS_FILE, "r") as f:
            _tokens = json.load(f)
        log.info(f"[TOKENS] {len(_tokens)} tokens cargados desde {TOKENS_FILE}")
    except FileNotFoundError:
        log.error(f"[TOKENS] No se encontró {TOKENS_FILE}. "
                  "Ejecuta provision_thingsboard.py primero.")
        raise
    except json.JSONDecodeError as e:
        log.error(f"[TOKENS] Error leyendo {TOKENS_FILE}: {e}")
        raise


# ── Main ───────────────────────────────────────────────────

def main():
    log.info("=" * 50)
    log.info("  TB Forwarder — IPS")
    log.info("=" * 50)

    # Cargar tokens
    load_tokens()

    # Arrancar watchdog en hilo separado
    t = threading.Thread(target=stale_watchdog, daemon=True)
    t.start()
    log.info("[WATCHDOG] Hilo de detección de inactividad arrancado")

    # Configurar cliente MQTT
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect    = on_connect
    client.on_message    = on_message
    client.on_disconnect = on_disconnect

    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)

    # Reconexión automática
    client.reconnect_delay_set(min_delay=2, max_delay=30)

    log.info(f"[MQTT] Conectando a {MQTT_BROKER}:{MQTT_PORT}...")
    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()
