# Development

Back to the [README](../README.md). How the add-on works is in the [guide](GUIDE.md).

## Tests

From the root of the repository:

```sh
python3 -m unittest
```

Standard library only: no network, no broker. A fake washer client logs in over TLS on localhost
(skipped if `openssl` is missing), and a fake cloud covers the capture relay. CI runs the tests and
`tools/check_clean.sh`.

## Tools

| Script | What it does |
| --- | --- |
| `tools/check_clean.sh` | Fails on secret-shaped strings in the tree and its history |
| `tools/pack_addon.sh` | Writes `dist/hisense_local.tar.gz` for an install by hand ([guide](GUIDE.md#install-by-hand)) |
| `tools/capture_drive.py` | Drives a capture session ([capture guide](capture-guide.md)) |
| `tools/unifi-redirect.sh` | Sets up the washer redirect on a UniFi gateway and keeps it across reboots |

## Layout

| Path | What it holds |
| --- | --- |
| `addon/` | The add-on: `config.yaml`, `Dockerfile`, `run.sh`, `translations/` |
| `addon/hisense_local/` | The Python package: `gateway.py` (TLS endpoint), `wire.py` (line protocol and status block), `session.py`, `bridge.py` (MQTT), `calibrate.py`, `capture.py`, `learn.py`, `web.py` (Ingress panel) |
| `addon/hisense_local/catalog.py` | Shared property names, icons and sensor metadata, and the registry of supported models |
| `addon/hisense_local/models/` | One configuration per model, with shared tables and defaults in `common.py` |
| `tests/` | The test suite, with `fakes.py` |
| `docs/` | Capture guide, limits, this file and the guide |

## Adding a model

Define a `ModelConfig` in a new file under `addon/hisense_local/models/`. Put its program IDs,
supported settings and status offsets there. Reuse tables from `models/common.py` where values
match across machines. The configuration also sets model-specific button commands, capture
programs, and which readings take precedence over a saved calibration.

Register the configuration in `catalog.MODELS` and add its model name to the `model` choices in
`addon/config.yaml`. The capture driver reads its choices from the registry.
