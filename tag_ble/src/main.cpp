#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEAdvertising.h>
#include <BLEUtils.h>

#define TAG_ID    "TAG_01"
#define TX_POWER  ESP_PWR_LVL_P9

BLEAdvertising* pAdvertising = nullptr;

void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.printf("\n[TAG] Iniciando %s...\n", TAG_ID);

    BLEDevice::init(TAG_ID);
    
    // Ahora sí es seguro leer la MAC
    Serial.printf("[TAG] MAC: %s\n", 
                  BLEDevice::getAddress().toString().c_str());

    BLEDevice::setPower(TX_POWER);

    pAdvertising = BLEDevice::getAdvertising();
    pAdvertising->setScanResponse(true);
    pAdvertising->setMinPreferred(0x06);

    BLEAdvertisementData advData;
    advData.setFlags(0x06);
    advData.setName(TAG_ID);
    pAdvertising->setAdvertisementData(advData);

    pAdvertising->start();
    Serial.println("[TAG] Beacon activo, emitiendo...");
}

void loop() {
    Serial.printf("[TAG] Emitiendo... (heap: %d)\n", esp_get_free_heap_size());
    delay(3000);
}