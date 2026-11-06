"""Native Windows GUI coverage with explicitly synthetic sensor values."""
import argparse
import json
import os
from pathlib import Path
import traceback
from common import check_job, identity, isolated_env, read_json, write_json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--job', required=True, type=Path)
args = parser.parse_args()
if os.name != 'nt': parser.error('Run inside Windows')
job = read_json(args.job); check_job(job)
ROOT = Path(job['guest_root'])
RESULTS = Path(job['guest_share'])
environment = isolated_env(ROOT, 'gui')
os.environ.update(environment)

from shiboken6 import isValid
from PySide6.QtCore import QPoint,Qt,QTimer
from PySide6.QtWidgets import QApplication
from hanluku_system_monitor.hardware.models import DeviceInfo,DeviceKind,SensorInfo,SensorKind,MetricRole,HardwareCatalog
from hanluku_system_monitor.hardware.providers.fake import FakeHardwareProvider
from hanluku_system_monitor.hardware.service import HardwareService
import hanluku_system_monitor.core.app_context as context_module
from hanluku_system_monitor.core.main_window import SystemMonitor
from hanluku_system_monitor.main import setup_dark_theme,load_fonts
from hanluku_system_monitor.ui.widgets.help_window import HelpWindow
from hanluku_system_monitor.ui.widgets.fan_settings_dialog import FanSettingsDialog
from hanluku_system_monitor.ui.widgets.monitoring_window import MonitoringWindow

report=identity(job, 'gui') | {'synthetic_sensors':True,'passed':False,'checks':{},'stages':{}}
application=QApplication([])
application.setQuitOnLastWindowClosed(False)
setup_dark_theme(application);load_fonts()
provider=FakeHardwareProvider()
old=provider._catalog
memory=DeviceInfo('memory','fake','memory','Test RAM',DeviceKind.MEMORY)
extra=[SensorInfo('ram-temp','fake','ram-temp','memory','RAM Temp',SensorKind.TEMPERATURE,'°C',MetricRole.RAM_TEMP),
 SensorInfo('clock1','fake','clock1','fake:cpu:0','CPU Core #1',SensorKind.CLOCK,'MHz',MetricRole.CPU_CORE_CLOCK),
 SensorInfo('clock2','fake','clock2','fake:cpu:0','CPU Core #2',SensorKind.CLOCK,'MHz',MetricRole.CPU_CORE_CLOCK),
 SensorInfo('case-fan','fake','case-fan','fake:cpu:0','Chassis Fan',SensorKind.FAN,'RPM')]
provider._catalog=HardwareCatalog.from_iterables([*old.devices,memory],[*old.sensors,*extra])
provider._values.update({'ram-temp':43,'clock1':2400,'clock2':4800,'case-fan':900})
context_module.HardwareManager=lambda **kwargs:HardwareService(provider=provider)
config=Path(environment['APPDATA'])/'Hanluku-system-monitor';config.mkdir(parents=True,exist_ok=True)
(config/'settings.json').write_text(json.dumps({'language':'german','monitoring_enabled':True,'monitoring_interval_sec':1,'update_interval_ms':500}))
context=context_module.AppContext(config)
monitor=SystemMonitor(context)
windows=[]


def snapshot(name,widget):
 application.processEvents()
 widget.grab().save(str(RESULTS/name))


def action(menu,text):
 return next(a for a in menu.actions() if a.text()==text)


def run_checks():
 try:
  root=monitor.tray_icon_manager.tray_icon.contextMenu()
  display=action(root,'Widgets anzeigen').menu()
  cpu=action(display,'CPU').menu()
  for label in ('CPU Ø','CPU Max','CPU Last Max'):
   control=action(cpu,label)
   if not control.isChecked():control.trigger()
  gpu=action(display,'GPU').menu();control=action(gpu,'GPU Last')
  if not control.isChecked():control.trigger()
  ram=action(display,'RAM').menu();control=action(ram,'RAM Temp')
  if not control.isChecked():control.trigger()
  report['checks']['menus']=True
  help_window=HelpWindow(monitor);windows.append(help_window);help_window.show()
  report['checks']['help']=all(word in help_window.text_edit.toPlainText() for word in ('CPU Last Max','Intervallmaxima','aggregation','Lüfter zuordnen'))
  report['displayed_version']=help_window.version_label.text()
  report['checks']['version']=report['displayed_version']=='Hanluku '+job['version']
  snapshot('windows-help.png',help_window)
  help_window.close()
  fans=FanSettingsDialog(monitor);windows.append(fans);fans.show()
  report['checks']['fan_mapping']=len(fans.rows)>=2
  snapshot('windows-fans.png',fans);fans.reject()
  history=MonitoringWindow(monitor);windows.append(history);history.show()
  for i in range(history.sensor_list_widget.count()):
   item=history.sensor_list_widget.item(i)
   if item.data(Qt.ItemDataRole.UserRole) in ('cpu_freq','cpu_freq_max'):item.setCheckState(Qt.CheckState.Checked)
  snapshot('windows-history.png',history);history.close()
  # Rebuilds are deferred; finish on a new event-loop turn before opening a menu.
  QTimer.singleShot(300,finish)
 except Exception:
  report['error']=traceback.format_exc();finish()


def finish():
 try:
  keys=('cpu_freq','cpu_freq_max','cpu_load_max','gpu_load','ram_temp')
  widgets=monitor.detachable_manager.active_widgets
  report['values']={key:widgets[key].value.text() for key in keys}
  report['checks']['values']=report['values']['cpu_freq_max']=='4.80 GHz' and report['values']['ram_temp'].startswith('43')
  root=monitor.tray_icon_manager.tray_icon.contextMenu()
  display=action(root,'Widgets anzeigen').menu()
  cpu=action(display,'CPU').menu()
  cpu.popup(QPoint(600,250));application.processEvents();snapshot('windows-cpu-menu.png',cpu);cpu.close()
  report['passed']=all(report['checks'].values())
 except Exception:report['error']=traceback.format_exc()
 finally:
  for window in windows:
   if isValid(window):window.close()
  monitor.quit_app()
  report['cleanup']=True

QTimer.singleShot(2500,run_checks)
def timed_out():
 report['error']='Native GUI watchdog expired'
 finish()
QTimer.singleShot(15000,timed_out)
application.exec()
report['passed']=report.get('cleanup') is True and not report.get('error') and bool(report['checks']) and all(report['checks'].values())
report['stages']={'native_windows':0 if report['passed'] else 1}
write_json(RESULTS/'gui.json',report)
raise SystemExit(0 if report['passed'] else 1)
