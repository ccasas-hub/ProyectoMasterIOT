#pragma once
#include <Arduino.h>
#include "config.h"

// ============================================================
//  known_devices.h
//  Utilidades para trabajar con la lista de MACs conocidas.
// ============================================================

/**
 * Busca una MAC en la lista KNOWN_DEVICES (case-insensitive).
 * Devuelve el nombre del tag si se encuentra, nullptr si no.
 */
inline const char* findKnownDevice(const String& mac) {
    String macLower = mac;
    macLower.toLowerCase();

    for (int i = 0; i < KNOWN_DEVICES_COUNT; i++) {
        if (macLower == String(KNOWN_DEVICES[i].mac)) {
            return KNOWN_DEVICES[i].name;
        }
    }
    return nullptr;
}

/**
 * Devuelve true si la MAC está en la lista de conocidos.
 * Si la lista está vacía (KNOWN_DEVICES_COUNT == 0), siempre devuelve true
 * (modo promiscuo: acepta cualquier dispositivo BLE).
 */
inline bool isKnownDevice(const String& mac) {
    if (KNOWN_DEVICES_COUNT == 0) return true;
    return findKnownDevice(mac) != nullptr;
}
