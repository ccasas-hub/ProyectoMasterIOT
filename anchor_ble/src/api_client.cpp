#include "api_client.h"
#include <HTTPClient.h>
#include <ArduinoJson.h>

// ============================================================
//  api_client.cpp
//  Descarga la lista de tags activos desde el backend FastAPI
// ============================================================

static std::vector<RemoteTag> _tags;

void apiClient_init() {
    _tags.clear();
    apiClient_fetchTags();
}

bool apiClient_fetchTags() {
    HTTPClient http;
    http.begin(BACKEND_URL);
    http.setTimeout(5000);

    int httpCode = http.GET();

    if (httpCode != 200) {
        Serial.printf("[API] Error descargando tags: HTTP %d\n", httpCode);
        http.end();
        return false;
    }

    String payload = http.getString();
    http.end();

    // Parsear JSON
    JsonDocument doc;
    DeserializationError error = deserializeJson(doc, payload);
    if (error) {
        Serial.printf("[API] Error parseando JSON: %s\n", error.c_str());
        return false;
    }

    // Limpiar lista anterior y cargar nueva
    _tags.clear();
    for (JsonObject tag : doc.as<JsonArray>()) {
        RemoteTag t;
        t.mac  = String(tag["mac"].as<const char*>());
        t.name = String(tag["name"].as<const char*>());
        t.mac.toLowerCase();
        _tags.push_back(t);
        Serial.printf("[API] Tag cargado: %s (%s)\n", t.name.c_str(), t.mac.c_str());
    }

    Serial.printf("[API] %d tags activos descargados\n", _tags.size());
    return true;
}

const std::vector<RemoteTag>& apiClient_getTags() {
    return _tags;
}

bool apiClient_isKnownMac(const String& mac) {
    if (_tags.empty()) return false;
    String macLower = mac;
    macLower.toLowerCase();
    for (const auto& t : _tags) {
        if (t.mac == macLower) return true;
    }
    return false;
}

String apiClient_getTagName(const String& mac) {
    String macLower = mac;
    macLower.toLowerCase();
    for (const auto& t : _tags) {
        if (t.mac == macLower) return t.name;
    }
    return "";
}