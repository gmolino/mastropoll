# MastroPoll & Sensor API Ecosystem

## 🛠 MastroPoll - Custom Modbus TCP Tool

This project consists of a high-performance API backend and MastroPoll, a custom Modbus TCP tool designed for Linux-based industrial environments. It enables real-time data acquisition, semantic labeling, and persistent storage with precise timezone management.

#### *MastroPoll* repository project lives in [github.com](https://github.com/gmolino/mastropoll)

## Positional argument

```text
main.py [-h] [-a DEVICE_ID] [-r REGISTER] [-c COUNT] [-t {1,2,3,4}] [-s SCALE]
        [--signed] [--float] [-b {16,32}] [--swap-words] [-i INTERVAL]
        [-f FORMULA] [-m MAP [MAP ...]] [--min MIN] [--max MAX] [--no-color]
        [-o OUTPUT] [--api-tag API_TAG] [--opc-ua] [ip]
```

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
