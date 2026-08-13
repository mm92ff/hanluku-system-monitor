#!/usr/bin/env python3
"""Run repeatable real- or fake-hardware smoke/soak validation."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

import psutil

from hanluku_system_monitor.hardware.service import HardwareService
from hanluku_system_monitor.utils.desktop_session import detect_desktop_session


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def identity_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:12]


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * fraction)))
    return ordered[index]


def open_handle_count(process: psutil.Process) -> int | None:
    for method_name in ("num_fds", "num_handles"):
        method = getattr(process, method_name, None)
        if method is None:
            continue
        try:
            return int(method())
        except (OSError, psutil.Error):
            continue
    return None


def driver_versions(provider_diagnostics: object) -> dict[str, str]:
    versions: dict[str, str] = {}
    for line in getattr(provider_diagnostics, "lines", ()):
        if line.lower().startswith("driver:"):
            versions["provider"] = line.split(":", 1)[1].strip()
    for driver in ("nvidia", "amdgpu", "i915", "xe"):
        try:
            completed = subprocess.run(
                ["modinfo", "-F", "version", driver],
                text=True,
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        value = completed.stdout.strip().splitlines()
        if completed.returncode == 0 and value and value[0]:
            versions[driver] = value[0]
    return versions


def resource_sample(process: psutil.Process, started: float) -> dict[str, float | int | None]:
    cpu = process.cpu_times()
    return {
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "rss_mb": round(process.memory_info().rss / (1024 * 1024), 3),
        "cpu_total_seconds": round(cpu.user + cpu.system, 4),
        "open_handles": open_handle_count(process),
    }


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--duration-seconds", type=float, default=1800.0)
    result.add_argument("--profile", default="unclassified")
    result.add_argument("--iterations", type=int)
    result.add_argument("--interval-seconds", type=float, default=1.0)
    result.add_argument("--refresh-interval-seconds", type=float, default=60.0)
    result.add_argument("--minimum-success-rate", type=float, default=0.98)
    result.add_argument("--max-rss-growth-mb", type=float, default=64.0)
    result.add_argument("--max-open-handle-growth", type=int, default=32)
    result.add_argument("--require-role", action="append", default=[])
    result.add_argument("--allow-empty", action="store_true")
    result.add_argument(
        "--output",
        type=Path,
        default=Path("test-results/hardware-validation.json"),
    )
    return result


def main() -> int:
    args = parser().parse_args()
    if args.iterations is not None and args.iterations < 1:
        raise SystemExit("--iterations must be positive")
    if args.duration_seconds < 0 or args.interval_seconds < 0:
        raise SystemExit("duration and interval must not be negative")
    if not 0 <= args.minimum_success_rate <= 1:
        raise SystemExit("--minimum-success-rate must be between 0 and 1")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    started_at = utc_now()
    started = time.monotonic()
    process = psutil.Process()
    rss_start = process.memory_info().rss
    rss_peak = rss_start
    cpu_start = process.cpu_times()
    handles_start = open_handle_count(process)
    handles_peak = handles_start
    latencies_ms: list[float] = []
    read_count = 0
    value_count = 0
    error_count = 0
    exception_count = 0
    refresh_count = 0
    fatal_error = ""
    service: HardwareService | None = None
    catalog_roles: set[str] = set()
    devices: list[dict[str, str]] = []
    provider_name = "uninitialized"
    provider_summary = ""
    detected_driver_versions: dict[str, str] = {}
    resource_samples = [resource_sample(process, started)]

    try:
        service = HardwareService()
        provider_name = service.provider_name
        provider_diagnostics = service.provider.diagnostics()
        provider_summary = provider_diagnostics.summary
        detected_driver_versions = driver_versions(provider_diagnostics)
        catalog_roles = {
            sensor.role.value
            for sensor in service.catalog.sensors
            if sensor.role is not None
        }
        devices = [
            {
                "name": device.name,
                "kind": device.kind.value,
                "provider": device.provider,
                "identity_hash": identity_hash(device.native_id),
            }
            for device in service.catalog.devices
        ]
        if not service.catalog.sensors and not args.allow_empty:
            fatal_error = "No hardware sensors were discovered"

        next_refresh = started + args.refresh_interval_seconds
        while not fatal_error:
            now = time.monotonic()
            if args.iterations is not None:
                if read_count >= args.iterations:
                    break
            elif now - started >= args.duration_seconds:
                break

            read_started = time.perf_counter()
            try:
                snapshot = service.read_snapshot()
                value_count += len(snapshot.values)
                error_count += len(snapshot.errors)
            except Exception:
                exception_count += 1
            latencies_ms.append((time.perf_counter() - read_started) * 1000)
            read_count += 1
            rss_peak = max(rss_peak, process.memory_info().rss)
            current_handles = open_handle_count(process)
            if current_handles is not None:
                handles_peak = max(handles_peak or current_handles, current_handles)

            now = time.monotonic()
            if args.refresh_interval_seconds > 0 and now >= next_refresh:
                result = service.redetect_hardware()
                refresh_count += 1
                if not result.success:
                    exception_count += 1
                resource_samples.append(resource_sample(process, started))
                next_refresh = now + args.refresh_interval_seconds

            if args.interval_seconds > 0:
                time.sleep(args.interval_seconds)
    except KeyboardInterrupt:
        fatal_error = "Validation was interrupted"
    except Exception as exc:
        fatal_error = f"Validation failed: {type(exc).__name__}: {exc}"
    finally:
        if service is not None:
            try:
                service.close()
            except Exception as exc:
                fatal_error = fatal_error or f"Provider close failed: {exc}"

    rss_end = process.memory_info().rss
    cpu_end = process.cpu_times()
    handles_end = open_handle_count(process)
    final_sample = resource_sample(process, started)
    if final_sample != resource_samples[-1]:
        resource_samples.append(final_sample)
    attempts = value_count + error_count
    success_rate = value_count / attempts if attempts else (1.0 if args.allow_empty else 0.0)
    missing_roles = sorted(set(args.require_role) - catalog_roles)
    rss_growth_mb = (rss_end - rss_start) / (1024 * 1024)
    cpu_user_seconds = max(0.0, cpu_end.user - cpu_start.user)
    cpu_system_seconds = max(0.0, cpu_end.system - cpu_start.system)
    handle_growth = (
        handles_end - handles_start
        if handles_start is not None and handles_end is not None
        else None
    )
    passed = not any((
        fatal_error,
        exception_count,
        missing_roles,
        success_rate < args.minimum_success_rate,
        rss_growth_mb > args.max_rss_growth_mb,
        handle_growth is not None and handle_growth > args.max_open_handle_growth,
    ))
    session = detect_desktop_session()
    report = {
        "schema_version": 1,
        "started_at": started_at,
        "finished_at": utc_now(),
        "duration_seconds": round(time.monotonic() - started, 3),
        "passed": passed,
        "fatal_error": fatal_error,
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "desktop_mode": session.mode,
            "desktop": session.desktop,
            "session_type": session.session_type,
        },
        "provider": provider_name,
        "hardware_profile": args.profile,
        "provider_summary": provider_summary,
        "driver_versions": detected_driver_versions,
        "devices": devices,
        "roles": sorted(catalog_roles),
        "required_roles": sorted(set(args.require_role)),
        "missing_roles": missing_roles,
        "metrics": {
            "reads": read_count,
            "refreshes": refresh_count,
            "values": value_count,
            "sensor_errors": error_count,
            "exceptions": exception_count,
            "success_rate": round(success_rate, 6),
            "latency_ms_mean": round(statistics.fmean(latencies_ms), 4) if latencies_ms else 0,
            "latency_ms_p95": round(percentile(latencies_ms, 0.95), 4),
            "latency_ms_max": round(max(latencies_ms), 4) if latencies_ms else 0,
            "rss_start_mb": round(rss_start / (1024 * 1024), 3),
            "rss_end_mb": round(rss_end / (1024 * 1024), 3),
            "rss_peak_mb": round(rss_peak / (1024 * 1024), 3),
            "rss_growth_mb": round(rss_growth_mb, 3),
            "cpu_user_seconds": round(cpu_user_seconds, 4),
            "cpu_system_seconds": round(cpu_system_seconds, 4),
            "cpu_total_seconds": round(cpu_user_seconds + cpu_system_seconds, 4),
            "open_handles_start": handles_start,
            "open_handles_end": handles_end,
            "open_handles_peak": handles_peak,
            "open_handle_growth": handle_growth,
        },
        "resource_samples": resource_samples,
    }
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Hardware validation report: {args.output}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
