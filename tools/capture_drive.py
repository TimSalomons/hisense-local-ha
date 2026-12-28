"""Drive a capture session: set each property through the vendor cloud API and label its frame.

Before running: the add-on has capture_date set to today, the washer is on with the
panel on, drum empty, door closed. When the cloud pushes a 201 frame, the add-on
stores it under the label announced on capture/next.

Needs the `connectlife` and `paho-mqtt` packages. Credentials come from the
environment: CL_USER, CL_PASSWORD, MQTT_URL, MQTT_USER, MQTT_PASSWORD.

  python tools/capture_drive.py --out ~/private/capture-run.json [--model WD3S8043BB3] [--with-cycle]
"""
import argparse
import asyncio
import json
import os
import queue
import sys
import time
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addon"))
from hisense_local import catalog  # noqa: E402

BASE = "hisense_local"
# ConnectLife type-025 machine_status values differ from the add-on's status bytes.
STANDBY, READY, RUNNING, PAUSED = 0, 1, 2, 3
CYCLE_STATE_TIMEOUT = 30
CYCLE_POLL_INTERVAL = 2


def steps(with_cycle, model=""):
    config = catalog.config_for(model)
    names = {prop: table for prop, (_, table) in config.selects.items()}
    programs = names["Selected_program_ID"]
    out = [("Selected_program_ID", p) for p in programs]
    if config.settings_program in programs:
        out.append(("Selected_program_ID", config.settings_program))
    out += [("temperature", t) for t in names["temperature"]]
    out += [("Spin_speed_rpm", s) for s in sorted(names["Spin_speed_rpm"])]
    for prop, values in names.items():
        if prop in ("Selected_program_ID", "temperature", "Spin_speed_rpm"):
            continue
        if prop == "dry_time" and config.drying_setup_program in programs:
            out.append(("Selected_program_ID", config.drying_setup_program))
        out.extend((prop, value) for value in sorted(values, key=lambda value: (value == 0, value)))
    if config.options_program in programs:
        out.append(("Selected_program_ID", config.options_program))
    switches = catalog.SWITCH_NAMES if config.switches is None else config.switches
    for prop in switches:
        values = config.capture_switch_values.get(prop, (1, 0))
        out += [(prop, value) for value in values]
    if with_cycle:
        out += catalog.cycle_steps(model)
    return out


def mqtt_listener():
    import paho.mqtt.client as mqtt

    url = urlparse(os.environ.get("MQTT_URL", "mqtt://localhost:1883"))
    extra = {"callback_api_version": mqtt.CallbackAPIVersion.VERSION2} if hasattr(mqtt, "CallbackAPIVersion") else {}
    client = mqtt.Client(client_id="hisense_local_drive", clean_session=True, **extra)
    if os.environ.get("MQTT_USER"):
        client.username_pw_set(os.environ["MQTT_USER"], os.environ.get("MQTT_PASSWORD"))
    got = queue.Queue()
    client.on_connect = lambda c, u, f, rc, p=None: c.subscribe(f"{BASE}/capture/got", qos=0)
    client.on_message = lambda c, u, m: got.put(json.loads(m.payload))
    client.connect(url.hostname, url.port or 1883)
    client.loop_start()
    return client, got


async def wait_for_state(api, puid, expected, *, program=None):
    """Wait for a cloud status update, independent of the capture acknowledgement."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + CYCLE_STATE_TIMEOUT
    expected_statuses = {str(value) for value in expected}
    status = program_id = None
    while (remaining := deadline - loop.time()) > CYCLE_POLL_INTERVAL:
        await asyncio.sleep(CYCLE_POLL_INTERVAL)
        try:
            appliances = await asyncio.wait_for(api.get_appliances(), remaining - CYCLE_POLL_INTERVAL)
        except asyncio.TimeoutError:
            break
        washer = next((appliance for appliance in appliances if appliance.puid == puid), None)
        if washer is None or washer.offline_state != 1:
            continue
        status = washer.status_list.get("machine_status")
        program_id = washer.status_list.get("Selected_program_ID")
        if str(status) in expected_statuses and (program is None or str(program_id) == str(program)):
            return status
    detail = f"last machine_status={status}"
    if program is not None:
        detail += f", Selected_program_ID={program_id}"
    raise TimeoutError(f"washer did not report the expected state within {CYCLE_STATE_TIMEOUT}s ({detail})")


async def verified_cycle(model, send, confirm):
    """Use physical state transitions to sequence the documented 025 cycle."""
    quick, start, pause, resume, stop = catalog.cycle_steps(model)
    if not await confirm(await send(*quick, stage="quick"), (READY,), program=quick[1]):
        return False
    completed = False
    try:
        started = await send(*start, stage="start")
        if not await confirm(started, (RUNNING,)) or "error" in started:
            return False
        paused = await send(*pause, stage="pause")
        if "code=160003" in paused.get("error", "") and await confirm(paused, (RUNNING,)):
            paused = await send(*pause, stage="pause_retry")
        if "error" in paused or not await confirm(paused, (PAUSED,)):
            return False
        resumed = await send(*resume, stage="resume")
        completed = await confirm(resumed, (RUNNING,)) and "error" not in resumed
    finally:
        stopped = await send(*stop, stage="stop")
        stop_confirmed = await confirm(stopped, (STANDBY, READY))
        if not stop_confirmed:
            print("Stop was not confirmed. Check the washer and stop it at the panel if it is still running.",
                  file=sys.stderr)
    return completed and stop_confirmed and "error" not in stopped


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="results file, keep it outside the repo")
    parser.add_argument("--model", default="", choices=["", "other", *catalog.MODELS],
                        help="step through this model's programs and settings (default: the WF5I1045BWQ's)")
    parser.add_argument("--with-cycle", action="store_true", help="also START/PAUSE/RESUME/STOP")
    parser.add_argument("--wait", type=float, default=10.0)
    args = parser.parse_args()

    from connectlife.api import ConnectLifeApi

    client, got = mqtt_listener()
    api = ConnectLifeApi(os.environ["CL_USER"], os.environ["CL_PASSWORD"])
    await api.login()
    washer = next(a for a in await api.get_appliances() if a.device_type_code == "025")
    for _ in range(120):
        if washer.offline_state == 1 and washer.status_list.get("machine_status") == READY:
            break
        print("waiting for the washer to be on and ready...")
        await asyncio.sleep(5)
        washer = next(a for a in await api.get_appliances() if a.puid == washer.puid)
    else:
        raise SystemExit("washer never became ready")

    results = []

    def save():
        with open(args.out, "w") as fh:
            json.dump(results, fh, indent=1)
        os.chmod(args.out, 0o600)

    async def send(prop, value, *, stage=None):
        label = f"{prop}={value}"
        client.publish(f"{BASE}/capture/next", label, qos=0, retain=False)
        await asyncio.sleep(0.3)
        record = {"label": label, "t": time.time()}
        if stage:
            record["stage"] = stage
        try:
            await api.update_appliance(washer.puid, {prop: str(value)})
            answer = await asyncio.to_thread(got.get, True, args.wait)
            record["seq"] = answer.get("seq")
            if answer.get("label") != label:
                raise SystemExit(f"frame stored as {answer.get('label')} while expecting {label}: stop")
        except queue.Empty:
            record["error"] = "no frame (refused or no-op)"
        except Exception as exc:  # API refusals carry the reason in the message
            record["error"] = str(exc)[-120:]
        results.append(record)
        print(label, record.get("error", "stored"))
        save()
        return record

    async def confirm(record, expected, *, program=None):
        try:
            record["machine_status"] = await wait_for_state(api, washer.puid, expected, program=program)
        except Exception as exc:
            record["state_error"] = str(exc)
            print(f"{record['stage']}: {exc}", file=sys.stderr)
        else:
            print(f"{record['stage']}: confirmed machine_status={record['machine_status']}")
        save()
        return "state_error" not in record

    try:
        verified = args.with_cycle and catalog.config_for(args.model).verify_capture_cycle
        for prop, value in steps(args.with_cycle and not verified, args.model):
            await send(prop, value)
        if verified and not await verified_cycle(args.model, send, confirm):
            raise SystemExit("Cycle capture incomplete. See the saved capture results.")
    finally:
        client.loop_stop()


if __name__ == "__main__":
    asyncio.run(main())
