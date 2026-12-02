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
