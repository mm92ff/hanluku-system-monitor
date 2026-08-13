from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable

from hanluku_system_monitor.hardware.provider import HardwareProvider
from hanluku_system_monitor.hardware.providers.null import NullHardwareProvider


def create_hardware_provider(
    status_callback: Callable[[str], None] | None = None,
) -> HardwareProvider:
    provider_override = os.environ.get("HANLUKU_HARDWARE_PROVIDER", "auto").strip().lower()
    if provider_override == "null":
        return NullHardwareProvider("Null provider explicitly selected")
    if provider_override == "fake":
        from hanluku_system_monitor.hardware.providers.fake import FakeHardwareProvider

        return FakeHardwareProvider()
    if provider_override not in {"", "auto"}:
        logging.warning(
            "Unknown HANLUKU_HARDWARE_PROVIDER value '%s'; using platform default",
            provider_override,
        )

    if sys.platform == "win32":
        try:
            from hanluku_system_monitor.hardware.providers.windows_lhm import (
                WindowsLhmProvider,
            )

            return WindowsLhmProvider(status_callback=status_callback)
        except Exception as exc:
            logging.exception("Windows hardware provider could not be created")
            return NullHardwareProvider(f"LibreHardwareMonitor initialization failed: {exc}")

    # The Linux composite provider is imported lazily so packaging and unit
    # tests can still run on platforms where its optional native sources do
    # not exist.
    if sys.platform.startswith("linux"):
        try:
            from hanluku_system_monitor.hardware.providers.linux_composite import (
                LinuxCompositeProvider,
            )

            return LinuxCompositeProvider(status_callback=status_callback)
        except ImportError:
            logging.debug("Linux hardware provider is not installed yet", exc_info=True)

    return NullHardwareProvider(f"No advanced hardware provider for {sys.platform}")
