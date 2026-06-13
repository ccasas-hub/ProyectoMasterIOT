#include <Arduino.h>
#include <WiFi.h>
#include "config.h"
#include "ble_scanner.h"
#include "mqtt_client.h"
#include "api_client.h"

// ============================================================
//  main.cpp  –  Anchor BLE → MQTT
//  Indoor Positioning System
// ============================================================

static unsigned long _lastPublish   = 0;
static unsigned long _lastCleanup   = 0;
static unsigned long _lastHeartbeat = 0;
static unsigned long _lastApiRefresh = 0;

void setup() {
    Serial.begin(115200);
    delay(500);

    Serial.println("\n========================================");
    Serial.printf("  Anchor ID : %s\n", ANCHOR_ID);
    Serial.printf("  Posición  : (%.1f, %.1f) m\n", ANCHOR_POS_X, ANCHOR_POS_Y);
    Serial.println("========================================\n");

    // Inicializar WiFi + MQTT (conecta WiFi internamente)
    mqttClient_init();

    // Descargar lista de tags desde la API
    apiClient_init();

    // Inicializar escáner BLE
    bleScanner_init();

    Serial.println("[MAIN] Setup completo. Escaneando...\n");
}

void loop() {
    unsigned long now = millis();

    // 1. Mantener conexión MQTT activa
    mqttClient_loop();

    // 2. Refrescar lista de tags desde la API cada 60 segundos
    if (now - _lastApiRefresh >= BACKEND_REFRESH_INTERVAL_MS) {
        _lastApiRefresh = now;
        Serial.println("[MAIN] Refrescando lista de tags desde la API...");
        apiClient_fetchTags();
    }

    // 3. Publicar RSSI de todos los tags detectados
    if (now - _lastPublish >= PUBLISH_INTERVAL_MS) {
        _lastPublish = now;

        const auto& devices = bleScanner_getDevices();

        if (devices.empty()) {
            Serial.printf("[MAIN] Sin tags detectados (RSSI mín: %d dBm)\n",
                          RSSI_MIN_THRESHOLD);
        }

        for (const auto& kv : devices) {
            const DeviceData& d = kv.second;
            mqttClient_publishRssi(d.name, d.mac, d.rssiFiltered, d.rssiRaw);
            Serial.printf("[MAIN] %s | MAC: %s | RSSI: %d dBm (raw: %d)\n",
                          d.name.c_str(), d.mac.c_str(),
                          d.rssiFiltered, d.rssiRaw);
        }
    }

    // 4. Limpiar dispositivos que llevan >10s sin verse
    if (now - _lastCleanup >= 10000) {
        _lastCleanup = now;
        bleScanner_cleanup(10000);
    }

    // 5. Heartbeat cada 30s
    if (now - _lastHeartbeat >= 30000) {
        _lastHeartbeat = now;
        Serial.printf("[MAIN] Heartbeat | WiFi: %s | MQTT: %s | Tags: %d | Heap: %d B\n",
                      WiFi.status() == WL_CONNECTED ? "OK" : "FAIL",
                      mqttClient_isConnected()       ? "OK" : "FAIL",
                      (int)apiClient_getTags().size(),
                      esp_get_free_heap_size());
    }
}