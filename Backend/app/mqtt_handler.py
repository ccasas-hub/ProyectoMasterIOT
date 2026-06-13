import json
import threading
import time
import paho.mqtt.client as mqtt
from datetime import datetime, timedelta
from .database import SessionLocal
from .models import RssiReading, Position, Tag, Alert

# ── Configuración ─────────────────────────────────────────────
MQTT_BROKER = "localhost"
MQTT_PORT   = 1883
MQTT_TOPIC  = "ips/rssi/#"

# Modelo de propagación BLE: RSSI = TX_POWER - 10 * N * log10(d)
TX_POWER = -83   # RSSI a 1 metro (calibrar experimentalmente)
N        = 2.5   # Exponente de propagación (2.0 espacio libre, 3.0 interiores)

# Zona válida (metros) — ajustar a la instalación real
ZONE_X_MIN = 0.0
ZONE_X_MAX = 12.0
ZONE_Y_MIN = 0.0
ZONE_Y_MAX = 12.0

# Tiempo máximo sin datos antes de marcar tag como inactivo (segundos)
STALE_TIMEOUT_S = 30

# Buffer de lecturas por tag: {tag_mac: {anchor_id: {rssi, x, y, floor, ts}}}
rssi_buffer: dict = {}

# Último timestamp de posición por tag: {tag_mac: datetime}
last_position_ts: dict = {}

# Estado de alarma de zona activa: {tag_mac: bool}
zone_alarm_active: dict = {}

# Cliente MQTT global (para publicar desde callbacks)
_mqtt_client: mqtt.Client = None

# ── Conversión RSSI → distancia ───────────────────────────────
def rssi_to_distance(rssi: int) -> float:
    if rssi == 0:
        return -1.0
    ratio = rssi / TX_POWER
    if ratio < 1.0:
        return round(ratio ** 10, 2)
    distance = (10 ** ((TX_POWER - rssi) / (10 * N)))
    return round(distance, 2)

# ── Trilateration ─────────────────────────────────────────────
def trilaterate(anchors: list) -> tuple:
    """
    Recibe lista de dicts con {x, y, distance}.
    Devuelve (x, y) estimado mediante mínimos cuadrados.
    Necesita mínimo 3 anchors.
    """
    if len(anchors) < 3:
        return None, None

    # Usar los 3 anchors con menor distancia estimada
    anchors = sorted(anchors, key=lambda a: a["distance"])[:3]

    x1, y1, r1 = anchors[0]["x"], anchors[0]["y"], anchors[0]["distance"]
    x2, y2, r2 = anchors[1]["x"], anchors[1]["y"], anchors[1]["distance"]
    x3, y3, r3 = anchors[2]["x"], anchors[2]["y"], anchors[2]["distance"]

    A = 2 * (x2 - x1)
    B = 2 * (y2 - y1)
    C = r1**2 - r2**2 - x1**2 + x2**2 - y1**2 + y2**2
    D = 2 * (x3 - x2)
    E = 2 * (y3 - y2)
    F = r2**2 - r3**2 - x2**2 + x3**2 - y2**2 + y3**2

    denom = A * E - B * D
    if denom == 0:
        return None, None

    x = (C * E - F * B) / denom
    y = (A * F - D * C) / denom

    return round(x, 2), round(y, 2)

# ── Zona check ─────────────────────────────────────────────────
def is_in_zone(x: float, y: float) -> bool:
    return ZONE_X_MIN <= x <= ZONE_X_MAX and ZONE_Y_MIN <= y <= ZONE_Y_MAX

# ── Motor de alertas ───────────────────────────────────────────
def check_alerts(tag_mac: str, tag_name: str, x: float, y: float):
    """
    Evalúa condiciones de alerta tras cada posición calculada:
      - OUT_OF_ZONE: el tag ha salido de la zona definida
    Guarda en BD y publica telemetría para ThingsBoard.
    """
    in_zone = is_in_zone(x, y)

    db = SessionLocal()
    try:
        if not in_zone and not zone_alarm_active.get(tag_mac, False):
            # Nueva alarma de zona
            zone_alarm_active[tag_mac] = True
            alert = Alert(
                tag_mac=tag_mac,
                alert_type="OUT_OF_ZONE",
                message=f"Tag {tag_name} fuera de zona: ({x}, {y}) m",
                resolved=False
            )
            db.add(alert)
            db.commit()
            print(f"[ALERT] {tag_name} FUERA DE ZONA ({x}, {y})")

        elif in_zone and zone_alarm_active.get(tag_mac, False):
            # Resolver alarma existente
            zone_alarm_active[tag_mac] = False
            db.query(Alert).filter(
                Alert.tag_mac == tag_mac,
                Alert.alert_type == "OUT_OF_ZONE",
                Alert.resolved == False
            ).update({"resolved": True})
            db.commit()
            print(f"[ALERT] {tag_name} regresó a zona — alarma resuelta")
    finally:
        db.close()

# ── Guardar posición en BD ────────────────────────────────────
def save_position(tag_mac: str, x: float, y: float, floor: int = 0):
    db = SessionLocal()
    try:
        pos = Position(tag_mac=tag_mac, x=x, y=y, floor=floor)
        db.add(pos)
        db.commit()
    finally:
        db.close()

# ── Publicar posición al broker MQTT ──────────────────────────
def publish_position(tag_mac: str, tag_name: str, x: float, y: float,
                     floor: int, anchors_used: int):
    """
    Publica la posición calculada en ips/position/<tag_name>
    para que tb_forwarder la recoja y la envíe a ThingsBoard.
    """
    if _mqtt_client is None:
        return
    payload = json.dumps({
        "tag":          tag_name,
        "mac":          tag_mac,
        "x":            x,
        "y":            y,
        "floor":        floor,
        "ts":           int(datetime.now().timestamp() * 1000),
        "anchors_used": anchors_used,
        "in_zone":      is_in_zone(x, y),
    })
    topic = f"ips/position/{tag_name}"
    _mqtt_client.publish(topic, payload)

# ── Procesar buffer de RSSI ───────────────────────────────────
def process_rssi_buffer(tag_mac: str, tag_name: str):
    anchors_data = rssi_buffer.get(tag_mac, {})
    if len(anchors_data) < 3:
        return

    anchors = []
    for anchor_id, data in anchors_data.items():
        dist = rssi_to_distance(data["rssi"])
        anchors.append({
            "anchor_id": anchor_id,
            "x":         data["x"],
            "y":         data["y"],
            "floor":     data["floor"],
            "distance":  dist
        })

    x, y = trilaterate(anchors)
    if x is None or y is None:
        return

    # Determinar planta por mayoría de anchors
    floors = [a["floor"] for a in anchors[:3]]
    dominant_floor = max(set(floors), key=floors.count)

    # Guardar en BD
    save_position(tag_mac, x, y, dominant_floor)

    # Actualizar timestamp de última posición
    last_position_ts[tag_mac] = datetime.now()

    # Publicar al broker para tb_forwarder → ThingsBoard
    publish_position(tag_mac, tag_name, x, y, dominant_floor, len(anchors[:3]))

    # Evaluar alertas
    check_alerts(tag_mac, tag_name, x, y)

    print(f"[IPS] {tag_name} ({tag_mac}) → ({x}, {y}) planta {dominant_floor} "
          f"| {'✓ en zona' if is_in_zone(x, y) else '⚠ FUERA DE ZONA'}")

# ── Callback MQTT ─────────────────────────────────────────────
def on_message(client, userdata, msg):
    try:
        payload   = json.loads(msg.payload.decode())
        tag_mac   = payload.get("mac", "").lower()
        anchor_id = payload.get("anchor", "")
        rssi      = payload.get("rssi", 0)
        ax        = payload.get("ax", 0.0)
        ay        = payload.get("ay", 0.0)
        floor     = payload.get("floor", 0)

        if not tag_mac or not anchor_id:
            return

        # Verificar que el tag está registrado y activo, obtener su nombre
        db = SessionLocal()
        try:
            tag = db.query(Tag).filter(
                Tag.mac == tag_mac,
                Tag.active == True
            ).first()
            if not tag:
                return
            tag_name = tag.name
        finally:
            db.close()

        # Guardar lectura RSSI en BD
        db = SessionLocal()
        try:
            reading = RssiReading(
                tag_mac=tag_mac,
                anchor_id=anchor_id,
                rssi=rssi,
                rssi_raw=payload.get("rssi_raw", rssi),
                anchor_x=ax,
                anchor_y=ay,
                floor=floor
            )
            db.add(reading)
            db.commit()
        finally:
            db.close()

        # Actualizar buffer con la lectura más reciente de este anchor
        if tag_mac not in rssi_buffer:
            rssi_buffer[tag_mac] = {}
        rssi_buffer[tag_mac][anchor_id] = {
            "rssi":  rssi,
            "x":     ax,
            "y":     ay,
            "floor": floor,
            "ts":    datetime.now()
        }

        # Calcular posición si hay suficientes anchors
        process_rssi_buffer(tag_mac, tag_name)

    except Exception as e:
        print(f"[MQTT] Error procesando mensaje: {e}")

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print(f"[MQTT] Conectado al broker {MQTT_BROKER}:{MQTT_PORT}")
        client.subscribe(MQTT_TOPIC)
        print(f"[MQTT] Suscrito a {MQTT_TOPIC}")
    else:
        print(f"[MQTT] Error de conexión rc={rc}")

# ── Watchdog: tags sin datos → alerta de inactividad ──────────
def stale_tag_watchdog():
    """
    Cada 10s comprueba si algún tag lleva más de STALE_TIMEOUT_S
    sin recibir una posición calculada y genera alerta de inactividad.
    """
    while True:
        time.sleep(10)
        now = datetime.now()
        for tag_mac, last_ts in list(last_position_ts.items()):
            elapsed = (now - last_ts).total_seconds()
            if elapsed > STALE_TIMEOUT_S:
                db = SessionLocal()
                try:
                    tag = db.query(Tag).filter(Tag.mac == tag_mac).first()
                    tag_name = tag.name if tag else tag_mac
                    # Solo crear alerta si no hay una activa ya
                    existing = db.query(Alert).filter(
                        Alert.tag_mac == tag_mac,
                        Alert.alert_type == "INACTIVE",
                        Alert.resolved == False
                    ).first()
                    if not existing:
                        alert = Alert(
                            tag_mac=tag_mac,
                            alert_type="INACTIVE",
                            message=f"Tag {tag_name} sin datos desde hace {int(elapsed)}s",
                            resolved=False
                        )
                        db.add(alert)
                        db.commit()
                        print(f"[ALERT] {tag_name} INACTIVO ({int(elapsed)}s sin datos)")
                except Exception as e:
                    print(f"[WATCHDOG] Error: {e}")
                finally:
                    db.close()

# ── Limpieza automática de lecturas antiguas ──────────────────
def cleanup_old_readings():
    """Borra lecturas RSSI de más de 1 hora"""
    while True:
        try:
            db = SessionLocal()
            cutoff = datetime.now() - timedelta(hours=1)
            deleted = db.query(RssiReading).filter(
                RssiReading.timestamp < cutoff
            ).delete()
            db.commit()
            if deleted > 0:
                print(f"[CLEANUP] {deleted} lecturas antiguas eliminadas")
        except Exception as e:
            print(f"[CLEANUP] Error: {e}")
        finally:
            db.close()
        time.sleep(3600)

# ── Arranque del cliente MQTT ─────────────────────────────────
def start_mqtt():
    global _mqtt_client

    _mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    _mqtt_client.on_connect = on_connect
    _mqtt_client.on_message = on_message
    _mqtt_client.reconnect_delay_set(min_delay=2, max_delay=30)
    _mqtt_client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)

    # Hilo MQTT
    threading.Thread(target=_mqtt_client.loop_forever, daemon=True).start()

    # Hilo de limpieza de BD
    threading.Thread(target=cleanup_old_readings, daemon=True).start()

    # Hilo watchdog de inactividad
    threading.Thread(target=stale_tag_watchdog, daemon=True).start()

    print("[MQTT] Handler arrancado en background")
    print("[CLEANUP] Tarea de limpieza automática arrancada")
    print("[WATCHDOG] Hilo de detección de inactividad arrancado")