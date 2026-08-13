# Hardwaremodell, Einheiten und Rollen

Jede Sensor-ID ist innerhalb des Gesamtkatalogs eindeutig, stabil und mit dem
Provider qualifiziert. `native_id` dokumentiert die Quellidentität, wird aber
nicht als plattformübergreifende Bindung behandelt. Gerätebeziehungen verwenden
`parent_id`; Sensoren verweisen ausschließlich über `device_id` auf Geräte.

## Kanonische Einheiten

| Sensorart | Einheit |
|---|---|
| Temperatur | `°C` |
| Lüfter | `RPM` |
| Spannung | `V` |
| Strom | `A` |
| Leistung | `W` |
| Energie | `J` |
| Takt | `MHz` |
| Last/Anteil | `%` |
| Speichergröße | `B` |

Provider normalisieren beim Lesen. Anzeigepräferenzen wie Fahrenheit oder GiB
werden erst in der Anwendungsschicht angewendet.

## Kanonische Rollen

`MetricRole` bezeichnet semantisch eindeutige Anwendungswerte, darunter CPU
Package Temperature, GPU Core/Hotspot/Memory Temperature, GPU Load, Core/Memory
Clock, Power, VRAM Used/Total und Storage Temperature. Unbekannte oder zusätzliche
Sensoren dürfen `role=None` besitzen und bleiben über den Sensor Explorer als
Custom Sensor verfügbar.

Fehlende Rollen bedeuten `unsupported`; sie erhalten keinen erfundenen Nullwert.
Ein lesbarer Sensor liefert einen Zahlenwert, ein fehlgeschlagener Leseversuch
einen `SensorReadError` mit Sensor-ID und Ursache.

## Cache-Regel

Nur Provider, die heuristische Zuordnungen benötigen, persistieren einen Cache.
Dieser trägt Cache-Version, Providername und Hardwarefingerprint. Der Windows-LHM-
Provider nutzt ihn für die Wiederzuordnung; Linux-Provider leiten stabile IDs
direkt aus sysfs-/PCI-/UUID-Identitäten ab und benötigen deshalb keinen
persistierten Sensor-Mapping-Cache.

Für reproduzierbare Diagnose- und Artefakt-Smokes kann die Provider-Factory mit
`HANLUKU_HARDWARE_PROVIDER=null` beziehungsweise `fake` gestartet werden. Ohne
diese explizite Variable wird immer der native Plattformprovider gewählt.
