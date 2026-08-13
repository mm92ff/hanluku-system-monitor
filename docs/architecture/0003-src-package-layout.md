# ADR 0003: Installierbares `src`-Paket

Status: akzeptiert

Datum: 2026-08-13

## Kontext

Imports aus dem Repository-Root können versehentlich funktionieren, obwohl ein
gebautes Paket unvollständig ist. Plattform-Builds benötigen außerdem genau eine
kanonische Einstiegspunkt- und Ressourcenstruktur.

## Entscheidung

Der Anwendungscode liegt ausschließlich im installierbaren Paket
`src/hanluku_system_monitor`. `pyproject.toml` definiert Abhängigkeiten,
Paketdaten und den GUI-Einstiegspunkt. Der Root-Launcher ist nur eine
Kompatibilitätshülle. Ressourcen werden relativ zum installierten Paket
aufgelöst. CI baut ein Wheel, installiert es und importiert es aus einem
Verzeichnis außerhalb des Checkouts.

## Konsequenzen

- Tests und Builds verwenden dieselben Paketimporte.
- PyInstaller-Specs referenzieren den Paket-Einstiegspunkt.
- Neue Ressourcen müssen als Paketdaten und in den nativen Specs erfasst werden.
- Manipulationen von `sys.path` im Anwendungscode sind nicht zulässig.
