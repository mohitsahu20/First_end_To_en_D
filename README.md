# SysWatch

A local system-information dashboard built with Python, Flask, psutil, HTML and CSS.

It displays best-effort information about the operating system, CPU, memory, mounted storage, network interfaces, uptime and optional hardware sensors.

## Run locally

Requires Python 3.9 or newer.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

On Windows PowerShell, activate the environment with:

```powershell
.\venv\Scripts\Activate.ps1
```

Open http://127.0.0.1:5000

## Endpoints

- `/` — dashboard
- `/api/stats` — system information as JSON
- `/healthz` — simple health check

## What it reads

- OS family, distribution, version, kernel, architecture and hostname
- CPU model (best effort), core counts, usage and frequency (when supported)
- RAM and swap usage
- Mounted disk/volume usage
- Network interface names, link state, speed, MTU and aggregate byte/packet counters
- System boot time, uptime and visible process count
- Battery and temperature sensors when the OS exposes them

## Disclaimer

SysWatch is a local educational project, not a professional monitoring, benchmarking, security or diagnostic product. Values are best-effort readings supplied by the operating system and may be incomplete or unavailable depending on hardware, permissions, virtual machines and platform support.

When run inside Docker, readings may describe the container's view of resources rather than the full host. GPU details, exact hardware inventories, IP addresses and MAC addresses are intentionally not collected. The app does not intentionally send metrics to an external service.

The app has no authentication. It binds to `127.0.0.1` by default. Keep it on a trusted machine and do not expose it directly to the public internet.
