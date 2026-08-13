"""Compatibility launcher for source checkouts.

Install the project first with ``python -m pip install -e .``. Packaged and
installed builds use the ``hanluku-system-monitor`` GUI entry point.
"""

from hanluku_system_monitor.main import main


if __name__ == "__main__":
    raise SystemExit(main())
