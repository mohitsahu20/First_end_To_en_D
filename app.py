import os
import platform
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil
from flask import Flask, jsonify, render_template

app = Flask(__name__)

# Local-only by default. When we containerize this app later, we can set HOST=0.0.0.0.
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5000"))


def read_os_release():
    """Read Linux distribution details from /etc/os-release, when available."""
    values = {}
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"').strip("'")
    except (OSError, UnicodeError):
        pass
    return values


def get_os_details():
    system = platform.system()
    release = read_os_release()

    if system == "Linux":
        name = release.get("PRETTY_NAME") or "Linux"
        distribution = release.get("NAME") or name
        version = release.get("VERSION") or release.get("VERSION_ID") or "Not reported"
    elif system == "Darwin":
        version = platform.mac_ver()[0] or "Not reported"
        name, distribution = f"macOS {version}", "macOS"
    elif system == "Windows":
        name, distribution = f"Windows {platform.release()}", "Windows"
        version = platform.version() or platform.release()
    else:
        name = platform.platform() or "Unknown OS"
        distribution = system or "Unknown"
        version = platform.release() or "Not reported"

    return {
        "name": name,
        "family": system or "Unknown",
        "distribution": distribution,
        "version": version,
        "kernel": platform.release() or "Not reported",
        "kernel_detail": platform.version() or "Not reported",
        "architecture": platform.machine() or "Not reported",
        "bits": platform.architecture()[0] or "Not reported",
        "hostname": socket.gethostname() or "Not reported",
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
    }


def get_cpu_model():
    """Best-effort CPU model lookup without adding an OS-specific dependency."""
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.lower().startswith(("model name", "hardware")) and ":" in line:
                model = line.split(":", 1)[1].strip()
                if model:
                    return model
    except OSError:
        pass
    return os.environ.get("PROCESSOR_IDENTIFIER") or platform.processor() or "Not reported by this OS"


def get_cpu_frequency():
    try:
        frequency = psutil.cpu_freq()
        if not frequency:
            return {"current_mhz": None, "min_mhz": None, "max_mhz": None}
        return {
            "current_mhz": round(frequency.current) if frequency.current else None,
            "min_mhz": round(frequency.min) if frequency.min else None,
            "max_mhz": round(frequency.max) if frequency.max else None,
        }
    except (AttributeError, NotImplementedError, OSError):
        return {"current_mhz": None, "min_mhz": None, "max_mhz": None}


def get_storage():
    volumes, seen = [], set()
    try:
        partitions = psutil.disk_partitions(all=False)
    except (OSError, PermissionError):
        partitions = []

    for partition in partitions:
        mountpoint = partition.mountpoint
        if not mountpoint or mountpoint in seen:
            continue
        seen.add(mountpoint)
        try:
            usage = psutil.disk_usage(mountpoint)
        except (PermissionError, FileNotFoundError, OSError):
            continue
        volumes.append({
            "device": partition.device or "Volume",
            "mountpoint": mountpoint,
            "filesystem": partition.fstype or "Unknown",
            "total": usage.total,
            "used": usage.used,
            "free": usage.free,
            "percent": usage.percent,
        })

    if not volumes:
        try:
            usage = psutil.disk_usage(os.path.abspath(os.sep))
            volumes.append({
                "device": "Main filesystem", "mountpoint": os.path.abspath(os.sep),
                "filesystem": "Unknown", "total": usage.total, "used": usage.used,
                "free": usage.free, "percent": usage.percent,
            })
        except OSError:
            pass
    return volumes[:12]


def get_network_interfaces():
    """Show interface names and link state; intentionally omit IP and MAC addresses."""
    try:
        stats = psutil.net_if_stats()
        counters = psutil.net_io_counters(pernic=True) or {}
    except (OSError, NotImplementedError):
        return []

    interfaces = []
    for name, details in stats.items():
        counter = counters.get(name)
        interfaces.append({
            "name": name,
            "is_up": bool(details.isup),
            "speed_mbps": details.speed or 0,
            "mtu": details.mtu or 0,
            "bytes_sent": counter.bytes_sent if counter else 0,
            "bytes_received": counter.bytes_recv if counter else 0,
        })
    interfaces.sort(key=lambda item: (not item["is_up"], item["name"].lower()))
    return interfaces[:12]


def get_optional_hardware():
    battery_info, temperatures = None, []
    try:
        battery = psutil.sensors_battery()
        if battery:
            battery_info = {
                "percent": round(battery.percent, 1) if battery.percent is not None else None,
                "plugged_in": battery.power_plugged,
            }
    except (AttributeError, NotImplementedError, OSError):
        pass

    try:
        sensor_groups = psutil.sensors_temperatures(fahrenheit=False) or {}
        for sensor_name, readings in sensor_groups.items():
            for reading in readings[:3]:
                if reading.current is not None:
                    temperatures.append({
                        "sensor": sensor_name,
                        "label": reading.label or "Temperature sensor",
                        "celsius": round(reading.current, 1),
                    })
    except (AttributeError, NotImplementedError, OSError):
        pass
    return {"battery": battery_info, "temperatures": temperatures[:8]}


def collect_stats():
    # The short interval gives a fresh per-core CPU reading without delaying the page much.
    per_core = psutil.cpu_percent(interval=0.15, percpu=True)
    aggregate_cpu = round(sum(per_core) / len(per_core), 1) if per_core else psutil.cpu_percent(interval=None)
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    network = psutil.net_io_counters()
    boot_time = psutil.boot_time()
    now = time.time()

    try:
        process_count = len(psutil.pids())
    except (OSError, PermissionError):
        process_count = None

    return {
        "system": get_os_details(),
        "cpu": {
            "model": get_cpu_model(),
            "physical_cores": psutil.cpu_count(logical=False),
            "logical_cores": psutil.cpu_count(logical=True),
            "usage_percent": aggregate_cpu,
            "per_core_percent": per_core,
            "frequency": get_cpu_frequency(),
        },
        "memory": {
            "total": memory.total, "used": memory.used, "available": memory.available,
            "free": memory.free, "percent": memory.percent,
            "swap_total": swap.total, "swap_used": swap.used, "swap_percent": swap.percent,
        },
        "storage": get_storage(),
        "network": {
            "bytes_sent": network.bytes_sent if network else 0,
            "bytes_received": network.bytes_recv if network else 0,
            "packets_sent": network.packets_sent if network else 0,
            "packets_received": network.packets_recv if network else 0,
            "interfaces": get_network_interfaces(),
        },
        "runtime": {
            "boot_time": datetime.fromtimestamp(boot_time).astimezone().isoformat(timespec="seconds"),
            "uptime_seconds": max(0, int(now - boot_time)),
            "process_count": process_count,
        },
        "optional": get_optional_hardware(),
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/stats")
def api_stats():
    try:
        return jsonify(collect_stats())
    except Exception:
        app.logger.exception("Unable to collect system statistics")
        return jsonify({"error": "Unable to collect system statistics. Check the terminal log."}), 500


@app.get("/healthz")
def health_check():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host=HOST, port=PORT, debug=False)
