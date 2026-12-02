## 📤 OPC UA server (`--opc-ua`)

The `--opc-ua` option starts an **OPC UA server in a separate thread**, alongside the polling. It exposes the channels defined in the [map files](map_mastro.md) so that any OPC UA client can browse and read them.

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
