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
