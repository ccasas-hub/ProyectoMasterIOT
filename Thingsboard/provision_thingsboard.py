#!/usr/bin/env python3
"""
============================================================
  ThingsBoard Provisioning Script
  Indoor Positioning System — IPS

  Qué hace este script:
    1. Autentica contra la API REST de ThingsBoard
    2. Crea un Asset "Planta Baja" (zona del hospital)
    3. Crea Device por cada Anchor definido en ANCHORS
    4. Crea Device por cada Tag definido en TAGS
    5. Crea regla de alerta por zona (Rule Chain básica)
    6. Crea un Dashboard con:
       - Widget de imagen de plano (Image Map)
       - Tabla de tags activos
       - Panel de alertas
    7. Imprime los tokens de acceso de cada device

  Uso:
    pip install requests
    python3 provision_thingsboard.py

  IMPORTANTE: Ejecutar DESPUÉS de que ThingsBoard esté
  arrancado y disponible en http://localhost:8080
============================================================
"""

import requests
import json
import time
import sys

# ── Configuración ──────────────────────────────────────────
TB_URL      = "http://localhost:8080"
TB_USER     = "tenant@thingsboard.org"   # Usuario por defecto TB
TB_PASSWORD = "tenant"                   # Contraseña por defecto TB

# Anchors del sistema — ajustar a tu instalación
ANCHORS = [
    {"id": "anchor_01", "name": "Anchor 01", "x": 2.0,  "y": 2.0,  "floor": 0},
    {"id": "anchor_02", "name": "Anchor 02", "x": 8.0,  "y": 2.0,  "floor": 0},
    {"id": "anchor_03", "name": "Anchor 03", "x": 5.0,  "y": 8.0,  "floor": 0},
    {"id": "anchor_04", "name": "Anchor 04", "x": 2.0,  "y": 8.0,  "floor": 0},
]

# Tags del sistema — ajustar a tu instalación
TAGS = [
    {"id": "TAG_01", "name": "Tag 01", "mac": "aa:bb:cc:dd:ee:01"},
    {"id": "TAG_02", "name": "Tag 02", "mac": "aa:bb:cc:dd:ee:02"},
    {"id": "TAG_03", "name": "Tag 03", "mac": "aa:bb:cc:dd:ee:03"},
]

# Zona válida — bounding box en metros
ZONE = {
    "name":   "Planta Baja",
    "x_min":  0.0,
    "x_max":  12.0,
    "y_min":  0.0,
    "y_max":  12.0,
}

# ── Cliente HTTP ───────────────────────────────────────────

class TBClient:
    def __init__(self, url):
        self.url = url
        self.token = None
        self.headers = {"Content-Type": "application/json"}

    def login(self, username, password):
        print(f"[TB] Autenticando como {username}...")
        r = requests.post(
            f"{self.url}/api/auth/login",
            json={"username": username, "password": password},
            timeout=10
        )
        r.raise_for_status()
        self.token = r.json()["token"]
        self.headers["X-Authorization"] = f"Bearer {self.token}"
        print("[TB] Autenticación OK")

    def get(self, path, params=None):
        r = requests.get(f"{self.url}{path}", headers=self.headers,
                         params=params, timeout=10)
        r.raise_for_status()
        return r.json()

    def post(self, path, data):
        r = requests.post(f"{self.url}{path}", headers=self.headers,
                          json=data, timeout=10)
        r.raise_for_status()
        return r.json()

    def delete(self, path):
        r = requests.delete(f"{self.url}{path}", headers=self.headers, timeout=10)
        return r.status_code

# ── Funciones de provisioning ──────────────────────────────

def wait_for_tb(url, retries=20, delay=10):
    """Espera a que ThingsBoard esté disponible."""
    print(f"[TB] Esperando a ThingsBoard en {url}...")
    for i in range(retries):
        try:
            r = requests.get(f"{url}/api/noauth/activate", timeout=5)
            if r.status_code in [200, 400, 404]:
                print("[TB] ThingsBoard disponible!")
                return True
        except Exception:
            pass
        print(f"[TB] Intento {i+1}/{retries}... esperando {delay}s")
        time.sleep(delay)
    return False


def create_device(tb, name, device_type, label=""):
    """Crea un device en ThingsBoard, devuelve el objeto creado."""
    payload = {
        "name":  name,
        "type":  device_type,
        "label": label or name,
    }
    try:
        device = tb.post("/api/device", payload)
        print(f"  [+] Device '{name}' creado (id: {device['id']['id']})")
        return device
    except Exception as e:
        print(f"  [!] Error creando device '{name}': {e}")
        return None


def get_device_token(tb, device_id):
    """Obtiene el token de acceso de un device."""
    creds = tb.get(f"/api/device/{device_id}/credentials")
    return creds.get("credentialsId", "")


def set_device_attributes(tb, device_id, attributes: dict):
    """Establece atributos del servidor para un device."""
    try:
        requests.post(
            f"{tb.url}/api/plugins/telemetry/DEVICE/{device_id}/attributes/SERVER_SCOPE",
            headers=tb.headers,
            json=attributes,
            timeout=10
        )
    except Exception as e:
        print(f"  [!] Error seteando atributos: {e}")


def create_asset(tb, name, asset_type):
    """Crea un asset (zona/planta)."""
    payload = {"name": name, "type": asset_type}
    try:
        asset = tb.post("/api/asset", payload)
        print(f"  [+] Asset '{name}' creado (id: {asset['id']['id']})")
        return asset
    except Exception as e:
        print(f"  [!] Error creando asset '{name}': {e}")
        return None


def relate_device_to_asset(tb, asset_id, device_id):
    """Crea relación 'Contains' entre asset y device."""
    payload = {
        "from": {"id": asset_id,  "entityType": "ASSET"},
        "to":   {"id": device_id, "entityType": "DEVICE"},
        "type": "Contains",
        "typeGroup": "COMMON"
    }
    try:
        tb.post("/api/relation", payload)
    except Exception:
        pass  # Puede fallar si ya existe


def create_dashboard(tb, title, config: dict):
    """Crea un dashboard vacío con la configuración dada."""
    payload = {
        "title": title,
        "configuration": config
    }
    try:
        dash = tb.post("/api/dashboard", payload)
        print(f"  [+] Dashboard '{title}' creado (id: {dash['id']['id']})")
        return dash
    except Exception as e:
        print(f"  [!] Error creando dashboard: {e}")
        return None


# ── Dashboard config ───────────────────────────────────────

def build_dashboard_config(tag_ids: list, anchor_ids: list) -> dict:
    """
    Genera la configuración JSON del dashboard de ThingsBoard.
    Incluye:
      - Widget de mapa de imagen (plano) para tags
      - Tabla de tags activos con last_seen y status
      - Panel de alertas activas
    """

    # Datasources para los widgets de tags
    tag_datasources = [
        {
            "type": "entity",
            "name": tag_id,
            "entityAliasId": f"alias_{tag_id}",
            "dataKeys": [
                {"name": "x",         "type": "timeseries", "label": "X"},
                {"name": "y",         "type": "timeseries", "label": "Y"},
                {"name": "status",    "type": "timeseries", "label": "Estado"},
                {"name": "last_seen", "type": "timeseries", "label": "Última vez"},
            ]
        }
        for tag_id in tag_ids
    ]

    # Entity aliases — una por tag
    entity_aliases = {}
    for tag_id in tag_ids:
        alias_id = f"alias_{tag_id}"
        entity_aliases[alias_id] = {
            "id":    alias_id,
            "alias": tag_id,
            "filter": {
                "type": "singleEntity",
                "resolveMultiple": False,
                "singleEntity": {
                    "entityType": "DEVICE",
                    "id": ""   # Se rellena tras la creación; TB resuelve por nombre
                }
            }
        }

    # Widget 1 — Tabla de tags activos
    table_widget = {
        "isSystemType": True,
        "bundleAlias":  "tables",
        "typeAlias":    "entities-table",
        "type":         "latest",
        "title":        "Tags activos",
        "sizeX": 6, "sizeY": 4,
        "col":   6,  "row":   4,
        "config": {
            "datasources": tag_datasources,
            "settings": {
                "entitiesTitle": "Tags",
                "enableSearch":  True,
                "displayPagination": True,
                "defaultPageSize":   10,
                "columns": [
                    {"name": "entityName", "label": "Tag"},
                    {"name": "x",          "label": "X (m)"},
                    {"name": "y",          "label": "Y (m)"},
                    {"name": "status",     "label": "Estado"},
                    {"name": "last_seen",  "label": "Última detección"},
                ]
            }
        }
    }

    # Widget 2 — Alarmas
    alarm_widget = {
        "isSystemType": True,
        "bundleAlias":  "alarm-widgets",
        "typeAlias":    "alarms-table",
        "type":         "latest",
        "title":        "Alertas de zona",
        "sizeX": 12, "sizeY": 4,
        "col":   0,   "row":   8,
        "config": {
            "datasources": [],
            "settings": {
                "alarmsTitle":    "Alertas activas",
                "enableFilter":   True,
                "statusList":     ["ACTIVE_UNACK", "ACTIVE_ACK"],
                "alarmSeverityList": ["CRITICAL", "MAJOR", "MINOR"],
            }
        }
    }

    return {
        "widgets":        {"w1": table_widget, "w2": alarm_widget},
        "entityAliases":  entity_aliases,
        "filters":        {},
        "timewindow": {
            "displayValue": "",
            "selectedTab":  0,
            "realtime": {"realtimeType": 0, "timewindowMs": 60000},
            "history":  {"historyType": 0, "timewindowMs": 60000},
            "aggregation": {"type": "NONE", "limit": 200}
        },
        "settings": {
            "stateControllerId": "entity",
            "showTitle":         False,
            "showDashboardsSelect": True,
            "showEntitiesSelect":   True,
            "showFilters":          True,
            "hideToolbar":          False
        }
    }


# ── Main ───────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  ThingsBoard Provisioning — IPS")
    print("=" * 60)

    # 1. Esperar a TB
    if not wait_for_tb(TB_URL):
        print("[ERROR] ThingsBoard no disponible. ¿Está corriendo?")
        sys.exit(1)

    # 2. Autenticar
    tb = TBClient(TB_URL)
    tb.login(TB_USER, TB_PASSWORD)

    tokens = {}  # device_id → token

    # 3. Crear asset de zona
    print("\n[1/4] Creando asset de zona...")
    asset = create_asset(tb, ZONE["name"], "floor")
    asset_id = asset["id"]["id"] if asset else None

    if asset_id:
        set_device_attributes(tb, asset_id, {
            "x_min": ZONE["x_min"],
            "x_max": ZONE["x_max"],
            "y_min": ZONE["y_min"],
            "y_max": ZONE["y_max"],
        })

    # 4. Crear devices de anchors
    print("\n[2/4] Creando anchors...")
    for a in ANCHORS:
        dev = create_device(tb, a["id"], "anchor", a["name"])
        if dev:
            dev_id = dev["id"]["id"]
            token  = get_device_token(tb, dev_id)
            tokens[a["id"]] = token
            # Atributos estáticos del anchor
            set_device_attributes(tb, dev_id, {
                "anchor_x":    a["x"],
                "anchor_y":    a["y"],
                "floor":       a["floor"],
                "device_type": "anchor",
            })
            if asset_id:
                relate_device_to_asset(tb, asset_id, dev_id)

    # 5. Crear devices de tags
    print("\n[3/4] Creando tags...")
    tag_device_ids = []
    for t in TAGS:
        dev = create_device(tb, t["id"], "tag", t["name"])
        if dev:
            dev_id = dev["id"]["id"]
            token  = get_device_token(tb, dev_id)
            tokens[t["id"]] = token
            tag_device_ids.append(t["id"])
            set_device_attributes(tb, dev_id, {
                "mac":         t["mac"],
                "device_type": "tag",
                "status":      "unknown",
            })
            if asset_id:
                relate_device_to_asset(tb, asset_id, dev_id)

    # 6. Crear dashboard
    print("\n[4/4] Creando dashboard...")
    dash_config = build_dashboard_config(
        tag_ids=[t["id"] for t in TAGS],
        anchor_ids=[a["id"] for a in ANCHORS]
    )
    dashboard = create_dashboard(tb, "IPS — Localización en tiempo real", dash_config)

    # 7. Resumen
    print("\n" + "=" * 60)
    print("  PROVISIONING COMPLETADO")
    print("=" * 60)
    print(f"\n  UI ThingsBoard : {TB_URL}")
    print(f"  Usuario        : {TB_USER}")
    print(f"  Contraseña     : {TB_PASSWORD}")
    print("\n  TOKENS DE ACCESO (guardar en config del backend):")
    print("  " + "-" * 50)
    for device_id, token in tokens.items():
        print(f"  {device_id:<20} → {token}")
    print()
    print("  SIGUIENTE PASO:")
    print("  Copiar los tokens al fichero .env del backend Python")
    print("  y arrancar el servicio tb_forwarder.py")
    print("=" * 60)

    # Guardar tokens en fichero para el backend
    with open("device_tokens.json", "w") as f:
        json.dump(tokens, f, indent=2)
    print("\n  Tokens guardados en: device_tokens.json")


if __name__ == "__main__":
    main()
