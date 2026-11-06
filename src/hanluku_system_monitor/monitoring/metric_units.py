"""Raw history units and labels; conversions happen only at display/export."""
UNITS = {
    'cpu': '%', 'cpu_load_max': '%', 'gpu_load': '%', 'ram': '%', 'disk': '%', 'gpu_vram': '%',
    'cpu_freq': 'MHz', 'cpu_freq_max': 'MHz', 'gpu_core_clock': 'MHz', 'gpu_memory_clock': 'MHz',
    'cpu_power': 'W', 'gpu_power': 'W', 'cpu_throttle': 'status',
    'cpu_temp': '°C', 'ram_temp': '°C', 'gpu': '°C', 'gpu_hotspot': '°C', 'gpu_memory_temp': '°C',
    'disk_read': 'MB/s', 'disk_write': 'MB/s', 'net_upload': 'MBit/s', 'net_download': 'MBit/s',
}
LABEL_KEYS = {
    'disk': 'widget_metric_disk', 'gpu_hotspot': 'widget_metric_gpu_hotspot',
    'gpu_memory_temp': 'widget_metric_gpu_memory_temp', 'gpu_vram': 'widget_metric_vram',
    'gpu_core_clock': 'widget_metric_gpu_core_clock', 'gpu_memory_clock': 'widget_metric_gpu_memory_clock',
    'cpu': 'widget_metric_cpu', 'cpu_freq': 'widget_metric_cpu_freq',
    'cpu_freq_max': 'widget_metric_cpu_freq_max', 'cpu_load_max': 'widget_metric_cpu_load_max',
    'cpu_temp': 'widget_metric_cpu_temp', 'cpu_power': 'widget_metric_cpu_power',
    'cpu_throttle': 'widget_metric_cpu_throttle', 'ram': 'widget_metric_ram',
    'ram_temp': 'widget_metric_ram_temp', 'gpu': 'widget_metric_gpu_core_temp',
    'gpu_load': 'widget_metric_gpu_load', 'gpu_power': 'widget_metric_gpu_power',
}
# Maxima refer to samples observed during this recording interval.
PEAK_METRICS = {'cpu_freq_max', 'cpu_load_max', 'cpu_throttle'}
