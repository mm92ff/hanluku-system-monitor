# Hanluku System Monitor

A highly customizable system-monitor overlay for Windows and Linux, built with Python and PySide6. It features movable and groupable widgets, custom layouts, themes, historical data graphs and provider-based hardware sensors.

The project deliberately uses one repository and one shared application core. Windows hardware data comes from LibreHardwareMonitor; Linux combines kernel `hwmon`, NVIDIA NVML and AMD `amdgpu` sysfs data. Unsupported metrics are hidden according to detected capabilities.

## Development setup (Linux)

Python 3.11 or 3.12 is required. X11 is the primary supported overlay environment; XWayland is recommended when the desktop session itself uses Wayland.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
scripts/run-dev-linux.sh
```

Die GUI kann auch direkt per Doppelklick auf
`start-hanluku-system-monitor.desktop` im Projekt-Root gestartet werden. Fehlt
`.venv`, erstellt der Starter die Umgebung automatisch mit Python 3.11 oder
neuer und installiert das Projekt samt Laufzeitabhängigkeiten. Beim Start über
die Desktop-Datei werden fehlende Testwerkzeuge (`pytest` und `pytest-qt`)
ebenfalls in `.venv` installiert. Fortschritt und Fehler werden per
Desktop-Benachrichtigung gemeldet; Details stehen unter
`~/.cache/Hanluku-system-monitor/launcher.log`. Je nach Desktop-Umgebung muss die
Datei beim ersten Start als vertrauenswürdig markiert beziehungsweise „Start
erlauben“ gewählt werden.

Eine vollständige, ungefilterte Projektsicherung ohne Build-Ausgaben, Caches und
lokale virtuelle Umgebung erstellt `create-project-backup.desktop`. Das dahinter
liegende Skript kann auch direkt ausgeführt werden:

```bash
./create-project-backup.sh
```

Das unverschlüsselte `.tar.gz`-Archiv wird im Projekt-Root abgelegt und nach der
Erstellung geprüft. Es enthält auch `.git` und nicht committete Änderungen.

Run the test suite with:

```bash
env -u LD_LIBRARY_PATH .venv/bin/python -m pytest -q
```

Build the portable Linux directory and a Debian package with:

```bash
scripts/build-linux.sh
scripts/build-deb.sh
```

Outputs are written to `dist/`. The Linux bundle uses `~/.config/Hanluku-system-monitor` by default and honors `XDG_CONFIG_HOME`.

Linux sensor notes:

- CPU, motherboard and storage temperatures require readable kernel `hwmon` entries.
- NVIDIA metrics use NVML through `nvidia-ml-py` and require a working NVIDIA driver.
- AMD GPU metrics use the `amdgpu` DRM/sysfs interface.
- Native Wayland cannot guarantee global widget positioning. The application reports this limitation; use an X11 session or launch Qt through XWayland (`QT_QPA_PLATFORM=xcb`) for the full overlay behavior.

## Development setup (Windows)

Python 3.11 and the Windows Python Launcher (`py`) are required.

1. Run `start-hanluku-system-monitor.bat` from the project directory.
2. On the first run, the launcher creates `.venv` with Python 3.11 and installs the runtime dependencies.
3. Later runs reuse the same environment and start `main.py` without a console window.

To prepare the environment without opening the GUI, run:

```bat
start-hanluku-system-monitor.bat --setup-only
```

For tests and EXE builds, install the development dependencies once:

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

The Windows PyInstaller definition is `packaging/windows.spec`; the existing `__bat_scripts/build_exe.bat` launcher uses it.

## Autostart (Linux and Windows)

Autostart is never enabled silently. Toggle it from the tray menu under
`Configuration -> Start automatically at login` (German:
`Konfiguration -> Beim Anmelden automatisch starten`). The checked state comes
from the operating system's real per-user entry:

- Linux: `${XDG_CONFIG_HOME:-~/.config}/autostart/hanluku-system-monitor.desktop`
- Windows: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Hanluku System Monitor.lnk`

The project launchers remain responsible for creating a missing `.venv` and
installing runtime dependencies. OS autostart entries use an absolute target
because a login session has no reliable working directory; the launchers resolve
everything else relative to the project root. After moving the project folder,
disable and enable the option once to refresh that target. Disabling removes only
Hanluku's own current-user entry and does not require administrator privileges.


<img width="491" height="407" alt="testing" src="https://github.com/user-attachments/assets/30c8d946-c591-47b1-bbce-89031daf36a8" />
<img width="366" height="342" alt="dfsdfsdf" src="https://github.com/user-attachments/assets/e4130c3e-6e52-44f3-a113-161c9d59f6ae" />
<img width="809" height="459" alt="fdffsffdsfdf" src="https://github.com/user-attachments/assets/0882c586-0702-44fd-97ab-32a67ee6203d" />


--- Features & Usage ---

Layout Management:
With the layout function, you can save and load the arrangement, size, and settings of your widgets.
  - Create New Layout: Saves the current arrangement of all widgets and their settings under a new name.
  - Load Layout: Loads a previously saved layout and restores all widgets and settings.
  - Manage Layouts: Allows you to delete layouts that are no longer needed.
  - Reset Positions Only: Resets all widgets to the default stack without changing your color, font, or other settings.
  - Reset Everything: Completely resets the application to its factory state. All settings and layouts will be deleted.

Showing and recovering widgets:
  - Open **Show widgets** in the tray menu. Standard widgets and custom sensors are grouped by category, each with a checkbox reflecting its current visibility.
  - **Show all widgets** restores individually hidden widgets as well as temporarily hidden widgets. Only available sensors are included.
  - After hiding a widget, an **Undo** notice appears on the primary monitor for eight seconds. **Undo last hide** remains available in the menu for the last hidden widget during this session.
  - **Bring back to primary monitor** moves active widgets onto the primary monitor and shows them. Individually hidden widgets remain hidden; use their checkbox or **Show all widgets** first if needed.
  - Groups stay together when they fit. Oversized groups are separated to bring each widget into view. If the screen is too small for all widgets, some may overlap.

Grouping Widgets:
You can group widgets together so they move and behave as a single unit.
  - Stack Group (Vertical): Drag a widget directly below another until it docks magnetically. Both widgets will then always have the same width and move together.
  - Horizontal Group: Drag a widget to the side of another.
  - Leave Group: Right-click on a widget in a group and select 'Leave Stack'.

Custom Sensors:
The application can only display a selection of the most important sensors directly. With Custom Sensors, you can add any sensor your hardware offers as its own widget.
  1. Open Configuration -> Sensor Diagnosis from the menu.
  2. Switch to the 'Sensor Explorer' tab. Here you will see all devices and sensors detected by the application.
  3. Expand the tree structure until you find the desired sensor (e.g., a case fan or a motherboard voltage).
  4. Right-click on the sensor and select 'Add as Custom Sensor'.
  5. Give it a descriptive name (e.g., 'Top Case Fan') and a unit (e.g., 'RPM') and save.
  6. The new sensor will now appear under 'Show widgets -> Custom Sensors'. Use 'Custom Sensors -> Manage' to edit sensor definitions.

Monitoring & History:
The application can record sensor data over a longer period to analyze trends.
  - Opening the Window: Open the window via the menu 'Configuration -> Monitoring History...'.
  - Controlling Recording: Check the 'Enable data recording' checkbox to start collecting data. You can configure the interval, maximum storage duration, and file size.
  - Viewing & Exporting Data: Select one or more sensors from the list to view their history in the graph. You can save the collected data as a CSV file using the 'Export Data' button.

Tray Icon:
The icon in the system tray can be customized.
  - Shape & Color: You can change the shape and the default color of the icon.
  - Text: You can display a short text (e.g., 'CPU') in the icon and adjust its font size.
  - Blink on Alarm: If this option is enabled, the icon will switch to the alarm color when a threshold you have defined (see 'Alarm Values') is exceeded. You can set the blink rate (interval) and the duration of the blink.

Detailed Configuration:
In the 'Configuration' menu, you will find many more customization options:
  - Hardware Selection: If you have multiple graphics cards, hard drives, or network adapters, you can select which one to display here.
  - Display Settings: Change fonts, label texts, bar graph appearance, and the inner padding of the widgets.
  - Import & Export: Back up all your settings to a file or load a configuration from someone else.
  - Diagnostic Tools: 'Sensor Diagnosis' helps with hardware detection issues. 'System Health' provides information about the performance of the application itself.

General Window Controls:
  - Always on Top: Keeps the widgets above all other windows.
  - Lock Position: Locks the widgets in their current position to prevent accidental moving.
  - Alarm Values: Here you define the thresholds at which a sensor is considered to be in an 'alarm state' (e.g., CPU temperature > 90°C).
  - Color Management: Customize the color for each individual sensor in its normal and alarm state.

--------------------------------------------------

--- Third-Party Libraries ---

  - On Windows, this project uses LibreHardwareMonitorLib.dll from the Libre Hardware Monitor project.
    Source: https://github.com/LibreHardwareMonitor/LibreHardwareMonitor
    License: Mozilla Public License 2.0.

  - Additionally, HidSharp.dll is used. This is a dependency of LibreHardwareMonitor required for communicating with certain USB devices.
    Source: https://github.com/a-j-m/HidSharp
    License: Apache License 2.0.

  - The application uses the Fira Code font.
    Source: https://github.com/tonsky/FiraCode
    License: SIL Open Font License 1.1.


--- License ---

This project is licensed under the Mozilla Public License 2.0.

--------------------------------------------------

--- Notes ---

- When the font is switched for Retina displays, or when many widgets are frequently updated, memory usage increases to 250 MB. To reduce alerts from the Performance Manager, set a new baseline in Configuration ► Performance Settings... or deactivate it.
  
- For HDD temperatures, the program must be started with administrator rights.
- On Linux, administrator/root execution is neither required nor recommended. Sensor availability follows the permissions exported by the kernel and drivers.
