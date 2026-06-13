#include "mqtt_client.h"
#include "config.h"

#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "../config.h"

// ============================================================
//  mqtt_client.cpp
// ============================================================

static WiFiClient   _wifiClient;
static PubSubClient _mqttClient(_wifiClient);

// --- WiFi ---------------------------------------------------

static void connectWifi() {
    if (WiFi.status() == WL_CONNECTED) return;

    Serial.printf("[WiFi] Conectando a %s", WIFI_SSID);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    int retries = 0;
    while (WiFi.status() != WL_CONNECTED && retries < 30) {
        delay(500);
        Serial.print(".");
        retries++;
    }

    if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("\n[WiFi] Conectado. IP: %s\n",
                      WiFi.localIP().toString().c_str());
    } else {
        Serial.println("\n[WiFi] ERROR: no se pudo conectar. Reiniciando...");
        ESP.restart();
    }
}

// --- MQTT ---------------------------------------------------

static void connectMqtt() {
    if (_mqttClient.connected()) return;

    Serial.printf("[MQTT] Conectando a %s:%d ...", MQTT_BROKER, MQTT_PORT);

    String clientId = String(ANCHOR_ID) + "_" + String(random(0xffff), HEX);
    bool ok;

    if (strlen(MQTT_USER) > 0) {
        ok = _mqttClient.connect(clientId.c_str(), MQTT_USER, MQTT_PASSWORD);
    } else {
        ok = _mqttClient.connect(clientId.c_str());
    }

    if (ok) {
        Serial.printf(" OK (clientId: %s)\n", clientId.c_str());
        // Publicar mensaje de presencia (útil para saber que el anchor arrancó)
        String topic = String(MQTT_BASE_TOPIC) + "/status/" + ANCHOR_ID;
        _mqttClient.publish(topic.c_str(),
                            "{\"status\":\"online\",\"anchor\":\"" ANCHOR_ID "\"}",
                            true); // retain=true
    } else {
        Serial.printf(" ERROR (rc=%d). Reintentando en 5s...\n",
                      _mqttClient.state());
    }
}

// --- API pública --------------------------------------------

void mqttClient_init() {
    connectWifi();
    _mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
    _mqttClient.setKeepAlive(15);
    _mqttClient.setBufferSize(512);
    connectMqtt();
}

void mqttClient_loop() {
    if (WiFi.status() != WL_CONNECTED) connectWifi();
    if (!_mqttClient.connected())       connectMqtt();
    _mqttClient.loop();
}

void mqttClient_publishRssi(const String& tagId,
                              const String& tagMac,
                              int rssiFiltered,
                              int rssiRaw) {
    if (!_mqttClient.connected()) return;

    // Topic: ips/rssi/anchor_01/TAG_01
    String topic = String(MQTT_BASE_TOPIC) + "/" + ANCHOR_ID + "/" + tagId;

    // Payload JSON
    JsonDocument doc;
    doc["anchor"]   = ANCHOR_ID;
    doc["tag"]      = tagId;
    doc["mac"]      = tagMac;
    doc["rssi"]     = rssiFiltered;   // RSSI promediado (usar para trilateration)
    doc["rssi_raw"] = rssiRaw;        // RSSI sin filtrar (para debug)
    doc["ax"]       = ANCHOR_POS_X;   // Posición del anchor (para el backend)
    doc["ay"]       = ANCHOR_POS_Y;
    doc["floor"]    = ANCHOR_FLOOR;
    doc["ts"]       = millis();       // Timestamp relativo al anchor

    char payload[256];
    serializeJson(doc, payload, sizeof(payload));

    bool ok = _mqttClient.publish(topic.c_str(), payload);
    if (!ok) {
        Serial.printf("[MQTT] ERROR publicando en %s\n", topic.c_str());
    }
}

bool mqttClient_isConnected() {
    return _mqttClient.connected();
}
