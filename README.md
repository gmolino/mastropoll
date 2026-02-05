# MastroPoll & Sensor API Ecosystem

This project consists of a high-performance FastAPI backend and MastroPoll, a custom Modbus TCP tool designed for Radxa and Linux-based industrial environments. It enables real-time data acquisition, semantic labeling, and persistent storage with precise timezone management.

## 🛠 MastroPoll - Custom Modbus TCP Tool

MastroPoll is the CLI component responsible for polling data from Modbus devices and forwarding it to the API.

### Usage & Options

| Option | Argument | Description
|--------|----------| ------------
|-a, --device_id |int | Modbus Unit ID / Device ID (Default: 1).
|-r, --register | int | Required. Starting register address.
| -c, --count | int | Number of registers to read.
| -t, --type | 3\|4 | Function code: 3 = Holding Register, 4 = Input Register.
| -s, --scale | float | Scale factor (multiplier) applied to the raw value.
| --signed | flag | Interpret registers as signed 16-bit integers.
| --float | flag | Interpret 32-bit registers as IEEE 754 Floating Point.
| -b, --bits | 16\|32 | Word length: 16 (2 bytes) or 32 (4 bytes).
 |--swap-words | flag | Swap register order before combining (Endianness Swap).
| -i, --interval | float | Refresh interval in seconds (0 for single shot)
| -f, --formula | str | Python-style formula, use 'x' as variable. Ej: (x-32767.5)/10.
| --min / --max | float | Alert thresholds (Yellow/Red) for console output.
| --no-color | flag | Disable ANSI colors in the terminal.
| -o, --output | str | CSV filename to save local results.
| --api-tag | str | Collection Tag used to group data in the API.
| ip | str | Required. Target device IP address.

## 🚀 API Features

* Smart Mapping & Filtering

    The API uses a decoupled REGISTER_MAP to translate raw Modbus addresses into human-readable labels (e.g., 2048 → temperature_ext). It automatically filters out undefined registers to keep the database clean

* Runtime Session Management
    -   Fast Lookup: Uses an in-memory GlobalSessionState to map device_source and api_tag to the active *config_id* in $O(1)$ time.
    -   Automatic Closing: Records end_time using TIMESTAMPTZ and timezone.utc when a process stops, ensuring data integrity across different time zones.
    
* Database Integrity

    SQLModel & PostgreSQL: Leveraging timestamptz for all temporal fields.Get or Create: Logic to prevent duplicate configuration entries when nodes restart.


## 💻 Quick Start

```sh
# MASTROPOLL EXECUTE
$mastropoll -r 2048 -c 16 192.168.2.88 --max 200 -b32 --api-tag nuevo45 --signed -s0.1

# API-REST EXECUTE
$poetry run uvicorn api_rest:app --reload

# UPDATE DATABASE WITH ALEMBIC
$poetry run alembic revision --autogenerate -m "comment"
$poetry run alembic upgrade head