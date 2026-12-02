## 💻 MastroPoll: deployment and services

This document describes the different ways of running MastroPoll and the services included in the repository.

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

Polls every device defined in the map file and exposes the channels through an OPC UA server (see the map file and OPC UA sections in [OPC-UA Server](opcua_mastro.md)).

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

The API reads its configuration from the `.env` file described in the API section of [API MASTRO](api_mastro.md).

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

Bash script that schedules a trial from the command line. It is the command-line counterpart of the `POST /trial/schedule/{node_source}` endpoint described in the API section of [API MASTRO](api_mastro.md).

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
