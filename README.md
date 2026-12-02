# MastroPoll & Sensor API Ecosystem

This project consists of a high-performance API backend and MastroPoll, a custom Modbus TCP tool designed for Linux-based industrial environments. It enables real-time data acquisition, semantic labeling, and persistent storage with precise timezone management.

## 🛠 MastroPoll - Custom Modbus TCP Tool

MastroPoll is the CLI component responsible for polling data from Modbus devices and forwarding it to the API.

#MastroPoll: Custom Modbus TCP Tool

```text
main.py [-h] [-a DEVICE_ID] [-r REGISTER] [-c COUNT] [-t {1,2,3,4}] [-s SCALE]
        [--signed] [--float] [-b {16,32}] [--swap-words] [-i INTERVAL]
        [-f FORMULA] [-m MAP [MAP ...]] [--min MIN] [--max MAX] [--no-color]
        [-o OUTPUT] [--api-tag API_TAG] [--opc-ua] [ip]
```

## Positional argument

| Argument | Description |
|---|---|
| `ip` | Target device IP address. Not required if `--map` is used. |

## Options

### Connection and reading

| Option | Description |
|---|---|
| `-h`, `--help` | Show the help message and exit. |
| `-a`, `--device_id DEVICE_ID` | Modbus Unit ID / Device ID. |
| `-r`, `--register REGISTER` | Starting register address. |
| `-c`, `--count COUNT` | Number of registers to read. |
| `-t`, `--type {1,2,3,4}` | Function code: `1` = Coil, `2` = Discrete, `3` = Holding, `4` = Input. |
| `-i`, `--interval INTERVAL` | Refresh interval in seconds (`0` = single shot). |
| `-m`, `--map MAP [MAP ...]` | List of YAML files (e.g. `-m file1.yaml file2.yaml`). |

### Data interpretation

| Option | Description |
|---|---|
| `-s`, `--scale SCALE` | Scale factor (multiplier). |
| `--signed` | Interpret registers as signed 16-bit integers. |
| `--float` | Interpret 32-bit registers as IEEE 754 floats. |
| `-b`, `--bits {16,32}` | Word length: `16` (2 bytes) or `32` (4 bytes). |
| `--swap-words` | Swap register order before combining (endianness swap). |
| `-f`, `--formula FORMULA` | Formula to apply, using `x` as the variable. E.g. `"(x-32767.5)/32767.5*150"`. |

### Alerts and display

| Option | Description |
|---|---|
| `--min MIN` | Minimum expected value (yellow alert). |
| `--max MAX` | Maximum expected value (red alert). |
| `--no-color` | Disable colors. |

### Output and integration

| Option | Description |
|---|---|
| `-o`, `--output OUTPUT` | CSV filename to save the results (e.g. `sensor_log.csv`). |
| `--api-tag API_TAG` | Collection tag. |
| `--opc-ua` | OPC UA server. |

## Examples

```bash
# Single read of 10 Holding registers starting at register 100
python main.py 192.168.1.50 -a 1 -r 100 -c 10 -t 3

# Continuous read every 2 s, 32-bit floats, with alerts and CSV logging
python main.py 192.168.1.50 -r 0 -c 2 --float -b 32 -i 2 --min 10 --max 90 -o sensor_log.csv

# Apply a conversion formula
python main.py 192.168.1.50 -r 0 -c 1 -f "(x-32767.5)/32767.5*150"

# Use YAML map files (no IP required)
python main.py -m file1.yaml file2.yaml
```

> The examples are illustrative: adjust addresses and values to your setup.

---

## 📄 Map files (`--map`)

The `-m` / `--map` option replaces the command-line parameters with one or more **YAML configuration files**. This lets you describe several devices, register groups and channels once, and poll them all in a single run. When `--map` is used, the `ip` positional argument is not required, because each device declares its own `gateway`.

```bash
python main.py -m devices.yaml
python main.py -m plant_a.yaml plant_b.yaml
```

## File structure

The file is validated against a fixed schema with four nesting levels:

```text
RootConfig
└── devices[]            (one entry per device / gateway)
    └── registers[]      (one entry per block of consecutive registers)
        └── channels[]   (one entry per value read from that block)
```

### Root (`RootConfig`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `devices` | list of devices | Yes | | List of devices to poll. |
| `checksum` | string | No | none | Optional checksum metadata for the file. |
| `file_name` | string | No | `"N/A"` | Optional file name metadata. |

### Device (`devices[]`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string | Yes | | Name used to identify the device (e.g. `adam6017`). |
| `gateway` | string | Yes | | IP address of the Modbus TCP device or gateway. Equivalent to the `ip` argument. |
| `loop` | integer | No | `0` | Polling loop setting for this device. |
| `registers` | list of register groups | Yes | | Register blocks to read from this device. |

### Register group (`registers[]`)

| Field | Type | Required | Default | CLI equivalent | Description |
|---|---|---|---|---|---|
| `device_id` | integer | No | `1` | `-a` | Modbus Unit ID. |
| `address` | integer | Yes | | `-r` | Starting register address. |
| `type` | integer | No | `4` | `-t` | Function code: `1` = Coil, `2` = Discrete, `3` = Holding, `4` = Input. |
| `count` | integer | No | `1` | `-c` | Number of registers to read. |
| `channels` | list of channels | Yes | | | Values to extract from the block. |

### Channel (`channels[]`)

| Field | Type | Required | Default | CLI equivalent | Description |
|---|---|---|---|---|---|
| `channel` | integer | Yes | | | Channel index within the register group. |
| `item` | string | Yes | | | Label for the value (e.g. `"AI0"`). |
| `bits` | integer | No | `16` | `-b` | Word length: `16` or `32`. |
| `float` | boolean | No | `false` | `--float` | Interpret 32-bit registers as IEEE 754 float. |
| `signed` | boolean | No | `false` | `--signed` | Interpret the value as signed. |
| `swap_words` | boolean | No | `false` | `--swap-words` | Swap register order before combining. |
| `scale` | number | No | `1.0` | `-s` | Scale factor (multiplier). |
| `formula` | string | No | none | `-f` | Formula using `x` as the variable. |
| `unit` | string | No | none | | Unit shown next to the value (e.g. `"ºC"`). |
| `min` | integer | No | none | `--min` | Minimum expected value (yellow alert). |
| `max` | integer | No | none | `--max` | Maximum expected value (red alert). |
| `no_color` | boolean | No | `false` | `--no-color` | Disable colors for this channel. |
| `writable` | boolean | No | `false` | | Marks the channel as a writable coil. Requires `type: 1`. |
| `do_base` | integer | No | `16` | | Base address of the digital coil associated with the channel. |

### Example

```yaml
devices:
  # Device with 32-bit signed values and a scale factor
  - reference: meter01
    gateway: 192.168.2.100
    registers:
      - address: 2056
        type: 4
        count: 8
        channels:
          - channel: 4
            item: "ch34"
            bits: 32
            signed: true
            scale: 0.1
            unit: "ºC"

  # ADAM-6017: analog inputs converted with a formula, plus writable outputs
  - reference: adam6017
    gateway: 192.168.2.125
    loop: 10
    registers:
      - address: 0
        type: 3
        count: 7
        channels:
          - channel: 0
            item: "AI0"
            formula: "(x-(65535/2))/(65535/2)*150"
          - channel: 1
            item: "AI1"
            formula: "(x-(65535/2))/(65535/2)*150"
          - channel: 2
            item: "AI2"
            formula: "(x-(65535/2))/(65535/2)*150"

      - address: 16
        type: 1
        count: 2
        channels:
          - channel: 0
            item: "DO0"
            writable: true
          - channel: 1
            item: "DO1"
            writable: true
```

## Notes

- **Required nesting.** `address`, `type` and `count` belong inside an entry of `registers`, not directly under a device. Every device needs `reference`, `gateway` and `registers`.
- **`float` keyword.** In YAML the key is `float`, not `float_type`.
- **Writable coils.** `writable: true` only makes sense with `type: 1` (coils).
- **Quote formulas.** Wrap `formula` values in double quotes so YAML does not misinterpret characters such as `:` or `#`.
- **Several files.** Pass multiple files after `-m` to load them together.


## 🚀 API Features Documentation: Trials & Devices Integration

This document complements the main system documentation by detailing the REST API option for interacting with the platform, scheduling trials, managing device configurations, and inserting telemetry/operational data directly into the database.

MastroPoll can send what it reads to a backend API, which inserts the values into the database and manages configurations, trials and coil commands. The `--api-tag` option sets the collection tag used when sending data.

### Configuration (`.env`)

To use the API, a `.env` file must be created with the following values:

```dotenv
NODE_SOURCE=node_01
API_URL=http://localhost:8000

PGSQL_USER=postgres
PGSQL_PASSWORD=pass
PGSQL_HOST=172.21.0.x
PGSQL_PORT=5432
PGSQL_DATABASE=db

DATA_TABLE=table_sensor

SECRET_KEY=_secret_
```

| Variable | Description |
|---|---|
| `NODE_SOURCE` | Identifier of this node. It is the `node_source` used in the API endpoints. |
| `API_URL` | Base URL of the API (e.g. `http://localhost:8000`). |
| `PGSQL_USER` | PostgreSQL user. |
| `PGSQL_PASSWORD` | PostgreSQL password. |
| `PGSQL_HOST` | PostgreSQL server address. |
| `PGSQL_PORT` | PostgreSQL port (`5432` by default). |
| `PGSQL_DATABASE` | Name of the PostgreSQL database. |
| `DATA_TABLE` | Table where the readings are stored. |
| `SECRET_KEY` | Secret key used for authentication. |

The values above are examples: replace them with those of your environment.

> The `.env` file contains credentials. Do not commit it to the repository: add it to `.gitignore` and, if you want to share a template, publish a `.env.example` with dummy values.

The API is organized in two routers:

| Router | Prefix | Purpose |
|---|---|---|
| Trials | `/trial` | Scheduling trials and tracking their status. |
| Devices | `/devices` | Authentication, configurations, readings and coil commands. |

Replace `<host>:<port>` in the examples with the address of your server. `node_source` is the identifier of the node (data source) the request refers to.

### Authentication

Most endpoints require Bearer Token authentication (`Depends(auth_scheme)`). 
To authenticate, first obtain an access token via the `POST /devices/token` endpoint and include it in the `Authorization` header of subsequent requests:

```http
Authorization: Bearer <your_access_token>
```

---

## Trials (`/trial`)

### `POST /trial/schedule/{node_source}`

Schedules a trial for the given node.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |
| body | body | `ScheduleTrialsForm` | Trial definition (JSON). |

### `POST /trial/update/{trial_id}`

Updates the status of a trial.

| Parameter | In | Type | Description |
|---|---|---|---|
| `trial_id` | path | UUID | Trial identifier. |
| `status` | body | `TrialStatus` | New status. |

The body is a JSON object with a single `status` key:

```json
{ "status": "<TrialStatus value>" }
```

### `GET /trial/pending/{node_source}` 🔒

Returns the pending trials of a node.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |

### `GET /trial/cancelled/{node_source}/{trial_id}` 🔒

Returns the cancelled information of a trial for a node.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |
| `trial_id` | path | UUID | Trial identifier. |

## Devices (`/devices`)

### `POST /devices/token`

Returns an access token for a node.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | query | string | Node identifier. |
| `secret` | query | string | Node secret. |

### `POST /devices/config` 🔒

Sends a node configuration.

| Parameter | In | Type | Description |
|---|---|---|---|
| body | body | JSON object | Configuration payload. |

### `POST /devices/data/{node_source}` 🔒

Sends readings; the API inserts them into the database.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |
| body | body | JSON object | Readings payload. |

### `POST /devices/stop_reading/{node_source}` 🔒

Stops the readings of a node.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |
| body | body | JSON object | Request payload. |

### `POST /devices/coil_command/{node_source}` 🔒

Sends a command to a coil. The request body follows `CommandIn` and the response follows `CommandOut`.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |
| body | body | `CommandIn` | Command definition. |

### `GET /devices/get_configs/{node_source}` 🔒

Returns the configurations stored for a node.

| Parameter | In | Type | Description |
|---|---|---|---|
| `node_source` | path | string | Node identifier. |

### `DELETE /devices/delete_config/{config_id}` 🔒

Deletes a stored configuration.

| Parameter | In | Type | Description |
|---|---|---|---|
| `config_id` | path | UUID | Configuration identifier. |


## 📤 OPC UA server (`--opc-ua`)

The `--opc-ua` option starts an **OPC UA server in a separate thread**, alongside the polling. It exposes the channels defined in the [map files](#map-files---map) so that any OPC UA client can browse and read them.

## Address space

The server builds the address space from the map file:

| Map file element | OPC UA node |
|---|---|
| (root) | `register_map` object |
| Device `reference` | Child object of `register_map` |
| Channel `item` | Variable node under its device |

A channel is **read-only** by default. Channels defined with `writable: true` in the YAML file are exposed as **writable**, so clients can write to them.

Node IDs use namespace `2` (`ns=2`) and are assigned sequentially, depth first, in the order the devices and channels appear in the map file.

### Example

For a map file with the devices `moxa1` and `adam6017`, the server exposes:

```text
register_map  [ns=2;i=2]
    moxa1  [ns=2;i=3]
        ch0  [ns=2;i=4]  (read-only)
        ch1  [ns=2;i=5]  (read-only)
        ch34  [ns=2;i=6]  (read-only)
    adam6017  [ns=2;i=7]
        AI0  [ns=2;i=8]  (read-only)
        AI1  [ns=2;i=9]  (read-only)
        AI2  [ns=2;i=10]  (read-only)
        DO0  [ns=2;i=11]  (writable)
        DO1  [ns=2;i=12]  (writable)
```

`DO0` and `DO1` are writable because they are declared with `writable: true` in the map file:

```yaml
      - address: 16
        type: 1
        count: 2
        channels:
          - channel: 0
            item: "DO0"
            writable: true
          - channel: 1
            item: "DO1"
            writable: true
```

### Notes

- **Browse by name.** Node IDs depend on the order of the definitions, so adding or reordering devices or channels in the map file shifts them. Clients should locate nodes through the `register_map` > device > channel path instead of hard-coding IDs.
- **Writable channels** should be coils (`type: 1`), as described in the map file section.


## 💻 MastroPoll: deployment and services

This document complements [MastroPoll.md](MastroPoll.md) and describes the different ways of running MastroPoll and the services included in the repository.

## Overview

| Mode | What it does | How it runs |
|---|---|---|
| Standalone command | Reads one device, or the devices of a map file, from the command line. | `main.py` with or without Poetry. |
| `mastropoll` script | Shortcut for `poetry run python main.py`. | Shell script installed on the system. |
| API service | REST API that stores readings and manages configurations and trials. | Docker container (`uvicorn`). |
| `schedule_trial` script | Schedules a trial from the command line. | Bash script. |
| `trial_schedule.service` | Background watchdog that listens to the API for newly scheduled trials. | Service in the background. |

## 1. Standalone execution

MastroPoll can be run directly against a single device, or against all the devices described in a map file. No server or container is needed.

**Single device**

```bash
poetry run python main.py 192.168.2.88 -r 2048 -c 7 -i 10
```

Reads 7 registers starting at address 2048 from `192.168.2.88`, refreshing every 10 seconds.

**Map file with the OPC UA server**

```bash
poetry run python main.py -m src/core/register_map.yml --opc-ua
```

Polls every device defined in the map file and exposes the channels through an OPC UA server (see the map file and OPC UA sections in [MastroPoll.md](MastroPoll.md)).

**Without Poetry**

Poetry is a convenience, not a requirement. With the project dependencies installed in your Python environment, the same commands work without it:

```bash
python main.py 192.168.2.88 -r 2048 -c 7 -i 10
python main.py -m src/core/register_map.yml --opc-ua
```

## 2. API in Docker

The API service can be containerized. The container starts it with `uvicorn` as the last instruction of the Dockerfile:

```dockerfile
CMD ["poetry", "run", "uvicorn", "api_rest:app", "--host=0.0.0.0", "--port=5050", "--reload"]
```

| Argument | Meaning |
|---|---|
| `api_rest:app` | Application object `app` in the `api_rest` module. |
| `--host=0.0.0.0` | Listen on all network interfaces, so the API is reachable from outside the container. |
| `--port=5050` | Port the API listens on inside the container. |
| `--reload` | Restart on code changes (development mode). |

Example of building and running the container (adjust names and paths to your setup):

```bash
docker build -t mastropoll-api .
docker run -d --name mastropoll-api -p 5050:5050 --env-file .env mastropoll-api
```

The API reads its configuration from the `.env` file described in the API section of [MastroPoll.md](MastroPoll.md).

## 3. Scripts and services included in the repository

### `mastropoll`

Shell script that replaces `poetry run python main.py`. Placed on the system path, it lets you run MastroPoll from any directory, without typing the Poetry command:

```bash
mastropoll 192.168.2.88 -r 2048 -c 7 -i 10
mastropoll -m src/core/register_map.yml --opc-ua
```

For example, copy it to a directory in your `PATH` and make it executable:

```bash
sudo cp mastropoll /usr/local/bin/mastropoll
sudo chmod +x /usr/local/bin/mastropoll
```

### `schedule_trial`

Bash script that schedules a trial from the command line. It is the command-line counterpart of the `POST /trial/schedule/{node_source}` endpoint described in the API section of [MastroPoll.md](MastroPoll.md).

### `trial_schedule.service`

Service that runs in the background as a **watchdog**. It listens to the API and handles the scheduling of new trials, so scheduled trials are picked up without manual intervention.

If it is a systemd unit, it is typically installed like this (adjust paths to your setup):

```bash
sudo cp trial_schedule.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now trial_schedule.service
systemctl status trial_schedule.service
```

## Notes

- **Reload in production.** `--reload` is meant for development. For production, remove it from the `CMD` line.
- **Ports.** The container listens on port `5050`. The `API_URL` value in the `.env` file must point to the port the API is actually published on.
- **Database access.** The container must be able to reach the PostgreSQL host defined in `PGSQL_HOST`.
- **Zeniscal** `$poetry run zensical serve`
