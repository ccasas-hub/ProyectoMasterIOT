#pragma once
#include <Arduino.h>

// ============================================================
//  rssi_filter.h
//  Filtro de media móvil para suavizar lecturas RSSI ruidosas.
//  El RSSI BLE fluctúa mucho; promediar las últimas N lecturas
//  da una estimación más estable de la distancia.
// ============================================================

#define RSSI_FILTER_SIZE 5   // Número de muestras a promediar

class RssiFilter {
public:
    RssiFilter() : _index(0), _count(0), _sum(0) {
        memset(_buffer, 0, sizeof(_buffer));
    }

    /**
     * Añade una nueva lectura RSSI al filtro.
     * Devuelve el RSSI promediado (media móvil).
     */
    int update(int rssi) {
        // Restar el valor antiguo que vamos a reemplazar
        _sum -= _buffer[_index];

        // Guardar el nuevo valor
        _buffer[_index] = rssi;
        _sum += rssi;

        // Avanzar índice circular
        _index = (_index + 1) % RSSI_FILTER_SIZE;
        if (_count < RSSI_FILTER_SIZE) _count++;

        return _sum / _count;
    }

    /** Devuelve el último promedio sin añadir muestra nueva. */
    int average() const {
        if (_count == 0) return 0;
        return _sum / _count;
    }

    /** Resetea el filtro (útil si el tag desaparece y reaparece). */
    void reset() {
        _index = 0;
        _count = 0;
        _sum   = 0;
        memset(_buffer, 0, sizeof(_buffer));
    }

    bool hasData() const { return _count > 0; }

private:
    int _buffer[RSSI_FILTER_SIZE];
    int _index;
    int _count;
    int _sum;
};
