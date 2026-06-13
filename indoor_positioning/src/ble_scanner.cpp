#include "ble_scanner.h"
#include "config.h"
#include "known_devices.h"
#include "rssi_filter.h"

#include <BLEDevice.h>
#include <BLEScan.h>
#include <BLEAdvertisedDevice.h>
#include <map>

// ============================================================
//  ble_scanner.cpp
// ============================================================

// --- Estado interno -----------------------------------------
static std::map<String, DeviceData>  _devices;    // Dispositivos detectados
static std::map<String, RssiFilter>  _filters;    // Filtros RSSI por MAC
static BLEScan*                      _pBLEScan = nullptr;

// --- Callback de BLE ----------------------------------------
class MyAdvertisedDeviceCallbacks : public BLEAdvertisedDeviceCallbacks {
    void onResult(BLEAdvertisedDevice advertisedDevice) override {
        String mac = String(advertisedDevice.getAddress().toString().c_str());
        mac.toLowerCase();

        // Filtrar por dispositivos conocidos
        if (!isKnownDevice(mac)) return;

        // Filtrar por RSSI mínimo
        int rssiRaw = advertisedDevice.getRSSI();
        if (rssiRaw < RSSI_MIN_THRESHOLD) return;

        // Obtener o crear filtro para esta MAC
        int rssiFiltered = _filters[mac].update(rssiRaw);

        // Obtener nombre: primero de KNOWN_DEVICES, luego del beacon BLE
        const char* knownName = findKnownDevice(mac);
        String name = knownName ? String(knownName)
                                : (advertisedDevice.haveName()
                                   ? String(advertisedDevice.getName().c_str())
                                   : mac);

        // Actualizar registro
        _devices[mac] = {
            .mac          = mac,
            .name         = name,
            .rssiRaw      = rssiRaw,
            .rssiFiltered = rssiFiltered,
            .lastSeen     = millis()
        };
    }
};

static MyAdvertisedDeviceCallbacks _callbacks;

// --- API pública --------------------------------------------

void bleScanner_init() {
    BLEDevice::init("");
    _pBLEScan = BLEDevice::getScan();
    _pBLEScan->setAdvertisedDeviceCallbacks(&_callbacks, true); // true = keep duplicates
    _pBLEScan->setActiveScan(false);   // Passive scan: menos energía
    _pBLEScan->setInterval(100);
    _pBLEScan->setWindow(99);

    // Escaneo continuo en background (BLE_SCAN_DURATION segundos, luego repite)
    _pBLEScan->start(BLE_SCAN_DURATION, nullptr, false);

    Serial.printf("[BLE] Scanner iniciado (duración: %ds, umbral RSSI: %d dBm)\n",
                  BLE_SCAN_DURATION, RSSI_MIN_THRESHOLD);
}

const std::map<String, DeviceData>& bleScanner_getDevices() {
    // Reiniciar el scan si terminó
    if (!_pBLEScan->isScanning()) {
        _pBLEScan->start(BLE_SCAN_DURATION, nullptr, false);
    }
    return _devices;
}

void bleScanner_cleanup(unsigned long timeoutMs) {
    unsigned long now = millis();
    auto it = _devices.begin();
    while (it != _devices.end()) {
        if ((now - it->second.lastSeen) > timeoutMs) {
            _filters.erase(it->first);
            it = _devices.erase(it);
        } else {
            ++it;
        }
    }
}
