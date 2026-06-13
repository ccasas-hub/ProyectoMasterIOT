#pragma once
#include <Arduino.h>
#include <vector>

// Estructura para almacenar un tag descargado de la API
struct RemoteTag {
    String mac;
    String name;
};

// Inicializa el cliente HTTP
void apiClient_init();

// Descarga la lista de tags activos desde el backend
// Devuelve true si la descarga fue exitosa
bool apiClient_fetchTags();

// Devuelve la lista de tags en memoria
const std::vector<RemoteTag>& apiClient_getTags();

// Devuelve true si la MAC está en la lista descargada
bool apiClient_isKnownMac(const String& mac);

// Devuelve el nombre del tag por MAC, o vacío si no existe
String apiClient_getTagName(const String& mac);