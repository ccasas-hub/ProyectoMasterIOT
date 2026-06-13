# Guía: Configuración del Dashboard ThingsBoard — IPS

## 0. Acceso inicial

1. Abre `http://localhost:8080` en el navegador
2. Login: `tenant@thingsboard.org` / `tenant`
3. **Cambia la contraseña** en el perfil (esquina superior derecha)

---

## 1. Verificar que el provisioning funcionó

Ir a **Devices** en el menú lateral:
- Deberías ver `anchor_01`, `anchor_02`, `anchor_03`, `anchor_04`
- Deberías ver `TAG_01`, `TAG_02`, `TAG_03`

Si no aparecen, ejecutar de nuevo:
```bash
cd provisioning/
python3 provision_thingsboard.py
```

---

## 2. Añadir el widget de plano (Image Map)

Este widget muestra el plano del espacio con los tags como puntos en tiempo real.

### 2.1. Abrir el dashboard

Menú → **Dashboards** → `IPS — Localización en tiempo real` → botón **Editar** (lápiz)

### 2.2. Añadir widget de mapa de imagen

1. Click en **"+ Add widget"**
2. Buscar `Image Map` en el buscador de widgets
3. Seleccionar **"Image Map"** del bundle `Maps`

### 2.3. Configurar la fuente de datos

En la pestaña **Datasource**:
1. Tipo: **Device**
2. Seleccionar cada tag: `TAG_01`, `TAG_02`, `TAG_03`
3. Keys a añadir:
   - `x` → tipo `timeseries`
   - `y` → tipo `timeseries`
   - `status` → tipo `timeseries`

### 2.4. Configurar el mapa de imagen

En la pestaña **Widget settings**:

**Image URL**: Subir tu plano en formato PNG/JPG:
- Opción A: Arrastrar imagen al widget directamente
- Opción B: Subir a un servidor y pegar la URL
- Opción C (recomendada): Subir a la UI de TB:
  1. Menú → **Resources** → **Images**
  2. Upload tu fichero PNG del plano
  3. Copiar la URL generada

**Coordinate keys**:
- X key: `x`
- Y key: `y`

**Image dimensions (en metros)**:
- Min X: `0`    Max X: `12`   (ajustar a tu plano)
- Min Y: `0`    Max Y: `12`

**Marker settings**:
- Color: verde para "active", rojo para "inactive"
- Label: usar `${entityName}`
- Tamaño: 32px

**Tooltip** (al hacer click en el tag):
```
Tag: ${entityName}
Posición: (${x}, ${y}) m
Estado: ${status}
Última vez: ${last_seen}
```

### 2.5. Guardar

Click **"Add"** → **"Save"** (icono guardar arriba a la derecha)

---

## 3. Configurar la regla de alerta de zona

ThingsBoard puede disparar alarmas automáticamente desde el Rule Engine.

### 3.1. Ir al Rule Chain por defecto

Menú → **Rule chains** → **Root Rule Chain** → Abrir editor

### 3.2. Añadir nodo de alarma

1. En el editor de reglas, buscar el nodo **"Create Alarm"**
2. Arrastrarlo al canvas
3. Configuración del nodo:
   - **Alarm type**: `OUT_OF_ZONE`
   - **Alarm severity**: `MAJOR`
   - **Alarm status**: `Active`
   - **Propagate to related**: ✓ (propaga al asset Planta Baja)
   - **Alarm details function**:
     ```javascript
     var details = {};
     if (metadata.prevAlarmDetails) {
         details = JSON.parse(metadata.prevAlarmDetails);
     }
     details.x = msg.x;
     details.y = msg.y;
     details.tag = metadata.deviceName;
     return details;
     ```

4. Añadir nodo **"Clear Alarm"** con el mismo tipo `OUT_OF_ZONE`

### 3.3. Conectar nodos con script de condición

Entre el nodo de entrada de mensajes y los nodos de alarma, añadir un **"Script Filter"**:

```javascript
// Dispara alarma si zone_alarm es true
return msg.zone_alarm === true;
```

Para el clear:
```javascript
return msg.zone_alarm === false;
```

### 3.4. Guardar el Rule Chain

Click **"Apply changes"**

---

## 4. Añadir widget de lista de tags activos

El provisioning ya lo crea, pero si quieres personalizarlo:

1. **+ Add widget** → **Tables** → **Entities Table**
2. Datasource: tipo **Device**, seleccionar todos los tags
3. Columns a mostrar:
   - `entityName` → "Tag"
   - `x` → "X (m)"
   - `y` → "Y (m)"
   - `status` → "Estado"
   - `last_seen` → "Última detección"
   - `in_zone` → "En zona"

**Color condicional** en columna `status`:
- `active` → fondo verde
- `inactive` → fondo gris
- `zone_alarm=true` → fondo rojo

---

## 5. Verificar que llegan datos

### 5.1. Comprobar el forwarder

```bash
sudo journalctl -u tb-forwarder -f
```

Deberías ver líneas como:
```
[TB] TAG_01 → x=4.52 y=3.21 ✓ en zona
[TB] TAG_02 → x=13.10 y=2.00 ⚠ FUERA DE ZONA
```

### 5.2. Verificar telemetría en TB

1. Menú → **Devices** → click en `TAG_01`
2. Pestaña **"Latest telemetry"**
3. Deberías ver: `x`, `y`, `status`, `last_seen`, `in_zone`

### 5.3. Si no llegan datos

Comprobar en orden:
```bash
# 1. ¿El broker Mosquitto recibe mensajes?
mosquitto_sub -t "ips/#" -v

# 2. ¿El forwarder está corriendo?
sudo systemctl status tb-forwarder

# 3. ¿ThingsBoard está corriendo?
docker ps | grep thingsboard

# 4. ¿El backend publica en ips/position/?
# En el backend FastAPI, asegurarse de publicar:
# Topic: ips/position/TAG_01
# Payload: {"tag":"TAG_01","x":4.5,"y":3.2,"floor":0,"ts":1234567890}
```

---

## 6. Publicar posiciones desde el backend FastAPI

El forwarder escucha el topic `ips/position/<tag_id>`.

Añadir en el backend Python, después de calcular la posición por trilateration:

```python
import paho.mqtt.publish as publish
import json, time

def publish_position(tag_id: str, x: float, y: float, floor: int = 0, anchors_used: int = 3):
    payload = {
        "tag":          tag_id,
        "x":            round(x, 3),
        "y":            round(y, 3),
        "floor":        floor,
        "ts":           int(time.time() * 1000),
        "anchors_used": anchors_used,
    }
    publish.single(
        topic   = f"ips/position/{tag_id}",
        payload = json.dumps(payload),
        hostname= "localhost",
        port    = 1883,
    )
```

---

## 7. Recursos útiles

- ThingsBoard Docs: https://thingsboard.io/docs/
- Image Map widget: https://thingsboard.io/docs/user-guide/widgets/maps-widget/
- Rule Engine: https://thingsboard.io/docs/user-guide/rule-engine-2-0/overview/
- Logs de ThingsBoard: `docker logs thingsboard -f`
