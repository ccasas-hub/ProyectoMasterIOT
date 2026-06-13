#pragma once
#include <Arduino.h>

// ============================================================
//  mqtt_client.h
//  Módulo MQTT: conexión WiFi + broker, publicación de RSSI.
// ============================================================

// Conecta WiFi y MQTT. Llama en setup().
void mqttClient_init();

// Mantiene la conexión activa. Llama en loop().
void mqttClient_loop();

// Publica un dato RSSI.
// Topic generado: ips/rssi/<ANCHOR_ID>/<tagId>
// Payload JSON: {"anchor":"anchor_01","tag":"TAG_01","rssi":-65,"rssi_raw":-67,"x":0.0,"y":0.0,"ts":12345}
void mqttClient_publishRssi(const String& tagId,
                             const String& tagMac,
                             int rssiFiltered,
                             int rssiRaw);

// Devuelve true si el cliente MQTT está conectado
bool mqttClient_isConnected();
