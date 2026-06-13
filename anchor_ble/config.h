#pragma once

// ============================================================
//  config.h  –  ÚNICO ARCHIVO A EDITAR POR CADA ANCHOR
//  Copia este proyecto, cambia los valores de abajo y flashea.
// ============================================================

// ---- IDENTIFICACIÓN DEL ANCHOR ----------------------------
#define ANCHOR_ID    "anchor_03"
#define ANCHOR_POS_X  6.0f
#define ANCHOR_POS_Y  3.0f
#define ANCHOR_FLOOR  0

// ---- WIFI -------------------------------------------------
#define WIFI_SSID       "Asgard"
#define WIFI_PASSWORD   "CONTRASEÑA"

// ---- MQTT BROKER ------------------------------------------
#define MQTT_BROKER     "192.168.1.50"
#define MQTT_PORT       1883
#define MQTT_USER       ""
#define MQTT_PASSWORD   ""
#define MQTT_BASE_TOPIC "ips/rssi"

// ---- BLE SCAN ---------------------------------------------
#define BLE_SCAN_DURATION       2
#define PUBLISH_INTERVAL_MS     500
#define RSSI_MIN_THRESHOLD      -90

// ---- API BACKEND ------------------------------------------
#define BACKEND_URL                 "http://192.168.1.50:8000/tags/active"
#define BACKEND_REFRESH_INTERVAL_MS 60000