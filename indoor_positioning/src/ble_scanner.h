#pragma once
#include <Arduino.h>
#include <map>

// ============================================================
//  ble_scanner.h
//  Módulo de escaneo BLE.
//  Escanea en background y almacena el último RSSI filtrado
//  de cada dispositivo conocido.
// ============================================================

// Estructura con los datos de un dispositivo detectado
struct DeviceData {
    String  mac;
    String  name;        // Nombre del tag (de KNOWN_DEVICES o el nombre BLE)
    int     rssiRaw;     // Último RSSI sin filtrar
    int     rssiFiltered;// RSSI con media móvil aplicada
    unsigned long lastSeen; // millis() de la última detección
};

// Inicializa el stack BLE y arranca el escaneo continuo
void bleScanner_init();

// Devuelve un mapa MAC → DeviceData con todos los dispositivos detectados
// (solo los que estén en KNOWN_DEVICES, o todos si la lista está vacía)
const std::map<String, DeviceData>& bleScanner_getDevices();

// Limpia dispositivos que no se han visto en los últimos `timeoutMs` ms
void bleScanner_cleanup(unsigned long timeoutMs = 10000);
