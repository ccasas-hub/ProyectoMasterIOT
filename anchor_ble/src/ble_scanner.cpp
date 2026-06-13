#include "ble_scanner.h"
#include "api_client.h"
#include "rssi_filter.h"

#include <BLEDevice.h>
#include <BLEScan.h>
#include <BLEAdvertisedDevice.h>
#include <map>

// ============================================================
//  ble_scanner.cpp
// ============================================================

static std::map<String, DeviceData>  _devices;
static std::map<String, RssiFilter>  _filters;
static BLEScan*                      _pBLEScan = nullptr;

class MyAdvertisedDeviceCallbacks : public BLEAdvertisedDeviceCallbacks {
    void onResult(BLEAdvertisedDevice advertisedDevice) override {
        String mac = String(advertisedDevice.getAddress().toString().c_str());
        mac.toLowerCase();

        // Filtrar por MACs descargadas de la API
        if (!apiClient_isKnownMac(mac)) return;

        int rssiRaw = advertisedDevice.getRSSI();
        if (rssiRaw < RSSI_MIN_THRESHOLD) return;

        int rssiFiltered = _filters[mac].update(rssiRaw);

        // Obtener nombre desde la API
        String name = apiClient_getTagName(mac);
        if (name.isEmpty()) name = mac;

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

void bleScanner_init() {
    BLEDevice::init("");
    _pBLEScan = BLEDevice::getScan();
    _pBLEScan->setAdvertisedDeviceCallbacks(&_callbacks, true);
    _pBLEScan->setActiveScan(false);
    _pBLEScan->setInterval(100);
    _pBLEScan->setWindow(99);
    _pBLEScan->start(BLE_SCAN_DURATION, nullptr, false);

    Serial.printf("[BLE] Scanner iniciado (duración: %ds, umbral RSSI: %d dBm)\n",
                  BLE_SCAN_DURATION, RSSI_MIN_THRESHOLD);
}

const std::map<String, DeviceData>& bleScanner_getDevices() {
    _pBLEScan->start(BLE_SCAN_DURATION, nullptr, false);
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