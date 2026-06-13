#pragma once

// ============================================================
//  config.h  –  ÚNICO ARCHIVO A EDITAR POR CADA ANCHOR
//  Copia este proyecto, cambia los valores de abajo y flashea.
// ============================================================

// ---- IDENTIFICACIÓN DEL ANCHOR ----------------------------
// ID único para cada anchor. Aparece en el topic MQTT.
#define ANCHOR_ID       "anchor_01"     // anchor_01, anchor_02, anchor_03...

// Posición física del anchor en el plano (metros desde origen)
// Úsalos en el backend para la trilateration.
#define ANCHOR_POS_X    0.0f            // metros
#define ANCHOR_POS_Y    0.0f            // metros

// ---- WIFI -------------------------------------------------
#define WIFI_SSID       "TU_RED_WIFI"
#define WIFI_PASSWORD   "TU_PASSWORD"

// ---- MQTT BROKER ------------------------------------------
// Si usas Mosquitto en local: IP de tu PC en la red local
#define MQTT_BROKER     "192.168.1.100"
#define MQTT_PORT       1883
#define MQTT_USER       ""              // Dejar vacío si no hay autenticación
#define MQTT_PASSWORD   ""

// Topic donde se publican los datos RSSI:
// ips/rssi/<ANCHOR_ID>/<TAG_ID>
#define MQTT_BASE_TOPIC "ips/rssi"

// ---- BLE SCAN ---------------------------------------------
// Duración de cada ciclo de escaneo BLE (en segundos)
#define BLE_SCAN_DURATION   2

// Intervalo entre publicaciones MQTT (milisegundos)
#define PUBLISH_INTERVAL_MS 500

// RSSI mínimo para considerar válida una lectura (filtra ruido lejano)
#define RSSI_MIN_THRESHOLD  -90         // dBm

// ---- DISPOSITIVOS CONOCIDOS (tags a rastrear) -------------
// Añade aquí las MACs BLE de tus tags en minúsculas.
// El anchor solo publicará RSSI de estas MACs.
// Si está vacío (0 entradas), publica de cualquier dispositivo BLE.
struct KnownDevice {
    const char* mac;
    const char* name;
};

static const KnownDevice KNOWN_DEVICES[] = {
    { "aa:bb:cc:dd:ee:01", "TAG_01" },
    { "aa:bb:cc:dd:ee:02", "TAG_02" },
    // Añade más tags aquí
};
static const int KNOWN_DEVICES_COUNT =
    sizeof(KNOWN_DEVICES) / sizeof(KNOWN_DEVICES[0]);
