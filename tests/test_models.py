"""The per-model tables, checked with readings taken from a WD3S8043BB3 calibration and a wash and dry."""
import asyncio
import json
import os
import tempfile
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from hisense_local import app, calibrate, catalog, wire
from hisense_local import bridge as bridgelib
from tests import fakes
from tests.test_bridge import StubClient, StubGateway
from tools import capture_drive

MODEL = "WD3S8043BB3"
LABELS = ["Selected_program_ID=7", "Selected_program_ID=41", "temperature=6", "Spin_speed_rpm=14",
          "DelayEndTime=0", "DelayEndTime=3", "dry_time=0", "dry_time=2", "dry_time=180",
          "ExtraRinseNum=0", "ExtraRinseNum=1", "Extra_Rinse=0", "Extra_Rinse=1", "Steam=0", "Steam=1",
          "Time_Save=0", "Time_Save=1", "Prewash=0", "Prewash=1", "Actions=1", "Actions=2"]


def frame(state=35, program=7, options=0, end=0, dry=(0, 0), minutes=(0, 218), rinses=0, **at):
    """A status in the WD3S8043BB3 layout."""
    values = [0] * 107
    values[16], values[18], values[19], values[20] = state, program, 6, 14
    values[22], values[23], values[24:26], values[68] = options, end, dry, rinses
    values[28:30] = minutes
    for key, value in at.items():
        values[int(key[1:])] = value
    return values


def read(field, values):
    return wire.field_value(values, catalog.PROFILES[MODEL][field])


class WordSpecTest(unittest.TestCase):
    def test_reads_two_bytes_high_first(self):
        for pair, want in (((0, 15), 15), ((1, 43), 299), ((1, 0), 256), ((0, 254), 254), ((0, 0), 0)):
            self.assertEqual(wire.field_value(list(pair), {"word": 0}), want)

    def test_a_low_byte_of_255_is_part_of_the_number(self):
        self.assertEqual(wire.field_value([0, 255], {"word": 0}), 255)
        self.assertIsNone(wire.field_value([255, 255], {"word": 0}))

    def test_short_frame_and_valid_spec(self):
        self.assertIsNone(wire.field_value([0], {"word": 0}))
        self.assertTrue(wire.valid_spec({"word": 28}))
        for bad in ({"word": -1}, {"word": "28"}, {"word": None}, {"word": True}):
            self.assertFalse(wire.valid_spec(bad), bad)

    def test_sum_with_a_map(self):
        spec = {"sum": [[0, 1], [1, 100]], "map": {"236": 2}}
        self.assertTrue(wire.valid_spec(spec))
        self.assertEqual(wire.field_value([36, 2], spec), 2)
        self.assertEqual(wire.field_value([7, 0], spec), 7)  # no name: the number itself
        for bad in (5, {"236": []}):
            self.assertFalse(wire.valid_spec(dict(spec, map=bad)), bad)


class TablesTest(unittest.TestCase):
    def test_an_unlisted_model_gets_the_default_tables(self):
        for model in ("", "other", "WF5I1045BWQ"):
            self.assertIs(catalog.selects_for(model), catalog.SELECTS)

    def test_registered_config_controls_capture_and_calibration(self):
        base = catalog.config_for("WF3S8043BW3")
        model = replace(base, name="Test washer", quick_program=7, settings_program=11,
                        options_program=9, switches={"Steam": "Steam"},
                        selects={**base.selects, "NewSetting": ("dry", {0: "Off", 1: "On"})})
        with patch.dict(catalog.MODELS, {model.name: model}):
            steps = capture_drive.steps(True, model.name)
            self.assertIn(("NewSetting", 1), steps)
            self.assertIn(("NewSetting", 0), steps)
            self.assertNotIn(("Prewash", 1), steps)
            self.assertEqual(steps[-5], ("Selected_program_ID", 7))
            self.assertEqual(calibrate.plan(["Selected_program_ID=11", "Steam=1", "Prewash=1"], model.name),
                             ["Selected_program_ID=11", "Selected_program_ID=11", "Steam=1"])

    def test_every_table_is_usable(self):
        taken = {p.lower() for p in catalog.SWITCH_NAMES}
        for model, selects in catalog.MODEL_SELECTS.items():
            self.assertLessEqual({"Selected_program_ID", "temperature", "Spin_speed_rpm"}, set(selects))
            keys = [key for key, _ in selects.values()]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertFalse(taken & set(keys))  # a switch is keyed by its property in lower case
            for prop, (key, names) in selects.items():
                self.assertTrue(bridgelib.NAME.fullmatch(prop))
                self.assertIn(key, catalog.ENTITY_NAMES)
                self.assertEqual(len(names), len(set(names.values())), (model, prop))
                self.assertNotIn("None", names.values())

    def test_every_profile_is_valid_and_pins_only_its_own_readings(self):
        for model, profile in catalog.PROFILES.items():
            self.assertEqual([k for k, v in profile.items() if not wire.valid_spec(v)], [])
            self.assertLessEqual(set(catalog.PINNED.get(model, ())), set(profile))


class WasherActionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_wf3s_remote_control_uses_decoded_dial_flag(self):
        model = "WF3S8043BW3"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "status_offsets.json")
            with open(path, "w") as fh:
                json.dump({"offsets": {"temperature": 19}}, fh)
            offsets = app.pick_offsets(path, model)
        self.assertIn("Door_status", offsets)
        client = StubClient()
        bridge = bridgelib.Bridge(client, asyncio.get_running_loop(), StubGateway(None),
                                  model=model, offsets=offsets)
        self.assertEqual(bridge.components()["remote_control"]["p"], "binary_sensor")
        self.assertIsNone(bridge.state()["remote_control"])
        self.assertEqual(await bridge.command("remote_control", "1"), "not offered")

        values = [0] * 104
        for dial, lock, other_byte, expected in ((1, 24, 1, "OFF"), (3, 56, 3, "ON"),
                                                  (1, 56, 3, "OFF"), (255, 0, 0, None)):
            values[14], values[26], values[56] = dial, lock, other_byte
            bridge.on_status(values)
            self.assertEqual(client.last("hisense_local/state")["remote_control"], expected)

    async def test_wf3s_discovery_icons_and_door_lock(self):
        labels = ["Selected_program_ID=11", "temperature=4", "Spin_speed_rpm=14",
                  "DelayEndTime=1", "ExtraRinseNum=1", "Actions=1", "Actions=2", "Actions=3",
                  "Door_status=0", "Door_status=1"]
        gateway = StubGateway(fakes.FakeSession(labels).session())
        model = "WF3S8043BW3"
        client = StubClient()
        bridge = bridgelib.Bridge(client, asyncio.get_running_loop(), gateway, model=model,
                                  offsets=catalog.PROFILES[model], per_entity=True)
        components = bridge.components()
        select_icons = {"program": "tune", "temperature": "thermometer", "spin": "autorenew",
                        "delay_end": "timer-pause-outline", "extra_rinses": "water-plus-outline"}
        for key, icon in select_icons.items():
            self.assertEqual(components[key]["icon"], f"mdi:{icon}")
            self.assertEqual(components[f"current_{key}"]["icon"], f"mdi:{icon}")
        for key, icon in {"start": "play", "pause": "pause", "resume": "play-pause", "stop": "stop"}.items():
            self.assertEqual(components[key]["icon"], f"mdi:{icon}")
        door = components["Door_status"]
        self.assertEqual((door["p"], door["dev_cla"], door["icon"], door["pl_on"], door["pl_off"]),
                         ("binary_sensor", "lock", "mdi:lock", "0", "1"))
        self.assertNotIn("cmd_t", door)
        self.assertNotIn("door_status", components)
        bridge.publish_discovery()
        self.assertIn(("homeassistant/sensor/hisense_local/Door_status/config", "", True), client.published)
        self.assertIsNone(bridge.state()["Door_status"])
        values = [0] * 104
        values[14] = 3
        for raw, lock in ((24, 0), (56, 1), (255, None)):
            values[26] = raw
            bridge.on_status(values)
            self.assertEqual(client.last("hisense_local/state")["Door_status"], lock)
        self.assertEqual(await bridge.command("Door_status", "1"), "not offered")

    async def test_wf3s_only_offers_supported_switches_and_delay_end(self):
        model = "WF3S8043BW3"
        switches = ("Prewash", "Steam", "Time_Save", "mute")
        scheduled = ("DelayEndTime", "DelayStartTime")
        extras = ("DownLight", "Child_lock", "OtherOption")
        steps = capture_drive.steps(False, model)
        self.assertEqual({(prop, value) for prop, value in steps if prop not in catalog.selects_for(model)},
                         {(prop, value) for prop in switches for value in (1, 0)})
        self.assertEqual([value for prop, value in steps if prop == "mute"], [0, 1, 0])
        self.assertIn(("DelayEndTime", 1), steps)

        labels = [f"{prop}={value}" for prop in switches + scheduled + extras for value in (0, 1)]
        gateway = StubGateway(fakes.FakeSession(labels).session())
        bridge = bridgelib.Bridge(StubClient(), asyncio.get_running_loop(), gateway,
                                  model=model, offsets=catalog.PROFILES[model])
        values = [0] * 104
        values[14] = 3
        bridge.on_status(values)
        components = bridge.components()
        self.assertEqual({key for key, component in components.items() if component["p"] == "switch"},
                         {"prewash", "steam", "time_save", "mute"})
        for key, icon in {"prewash": "mdi:washing-machine", "steam": "mdi:heat-wave",
                          "time_save": "mdi:clock-fast", "mute": "mdi:volume-off"}.items():
            self.assertEqual(components[key]["icon"], icon)
            self.assertEqual(components[f"current_{key}"]["icon"], icon)
        self.assertEqual(components["delay_end"]["p"], "select")
        self.assertEqual(await bridge.command("DelayStartTime", "1"), "not offered")
        self.assertEqual(await bridge.command("DownLight", "1"), "not offered")
        self.assertEqual(await bridge.command("DelayEndTime", "1"), "ok")
        self.assertEqual(gateway.sent, ["DelayEndTime=1"])
        self.assertEqual(set(calibrate.plan(labels, model)),
                         {f"{prop}={value}" for prop in switches + ("DelayEndTime",) for value in (0, 1)})

    async def test_wf3s_mute_switch_reports_and_sends_the_mute_value(self):
        model = "WF3S8043BW3"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "status_offsets.json")
            with open(path, "w") as fh:
                json.dump({"offsets": {"sound_enabled": 22, "Sound_setting": 22}}, fh)
            offsets = app.pick_offsets(path, model)
        self.assertNotIn("sound_enabled", offsets)
        self.assertNotIn("Sound_setting", offsets)

        loop = asyncio.get_running_loop()
        labels = ["mute=0", "mute=1", "Sound_setting=0", "Sound_setting=1"]
        gateway = StubGateway(fakes.FakeSession(labels).session())
        bridge = bridgelib.Bridge(StubClient(), loop, gateway, model=model, offsets=offsets)
        switch = bridge.components()["mute"]
        self.assertEqual((switch["name"], switch["p"], switch["cmd_t"], switch["pl_off"], switch["pl_on"]),
                         ("Mute", "switch", "hisense_local/set/mute", "0", "1"))
        values = [0] * 104
        values[14] = 3
        bridge.on_status(values)
        self.assertEqual(bridge.state()["mute"], "OFF")
        self.assertEqual(await bridge.command("mute", "ON"), "ok")
        values[22] = 0x04
        bridge.on_status(values)
        self.assertEqual(bridge.state()["settings"]["mute"], "ON")
        self.assertEqual(await bridge.command("mute", "OFF"), "ok")
        self.assertEqual(await bridge.command("Sound_setting", "0"), "not offered")
        self.assertEqual(await bridge.command("mute", "2"), "not offered")
        self.assertEqual(gateway.sent, ["mute=1", "mute=0"])

        partial = StubGateway(fakes.FakeSession(labels[:1]).session())
        bridge = bridgelib.Bridge(StubClient(), loop, partial, model=model, offsets=offsets)
        self.assertEqual(bridge.components()["mute"]["p"], "sensor")
        self.assertEqual(await bridge.command("mute", "OFF"), "not offered")

    def test_capture_cycle_uses_the_model_actions(self):
        model = "WF3S8043BW3"
        settings = capture_drive.steps(False, model)
        self.assertEqual(capture_drive.steps(True, model), settings + [
            ("Selected_program_ID", 11), ("Actions", 2), ("Actions", 3), ("Actions", 2), ("Actions", 1),
        ])
        self.assertEqual(capture_drive.steps(True, MODEL)[-4:], [
            ("Actions", 2), ("Remote_hold", 1), ("Remote_hold", 0), ("Actions", 1),
        ])

    async def test_wf3s_cycle_waits_for_each_state_and_skips_resume_if_pause_is_refused(self):
        events = []

        async def send(prop, value, *, stage):
            events.append((stage, f"{prop}={value}"))
            if stage in ("pause", "pause_retry"):
                return {"stage": stage, "error": "code=160003 description='Command status mutex'"}
            return {"stage": stage, "seq": 10}

        async def confirm(record, expected, *, program=None):
            events.append((record["stage"], expected, program))
            return True

        self.assertFalse(await capture_drive.verified_cycle("WF3S8043BW3", send, confirm))
        self.assertEqual(events, [
            ("quick", "Selected_program_ID=11"), ("quick", (1,), 11),
            ("start", "Actions=2"), ("start", (2,), None),
            ("pause", "Actions=3"), ("pause", (2,), None),
            ("pause_retry", "Actions=3"), ("stop", "Actions=1"), ("stop", (0, 1), None),
        ])

    async def test_wf3s_cycle_checks_that_the_washer_stopped_after_a_stored_frame(self):
        send = AsyncMock(side_effect=lambda prop, value, *, stage: {"stage": stage, "seq": 10})
        confirm = AsyncMock(side_effect=[True, True, True, True, False])
        self.assertFalse(await capture_drive.verified_cycle("WF3S8043BW3", send, confirm))
        self.assertEqual([call.kwargs["stage"] for call in send.await_args_list],
                         ["quick", "start", "pause", "resume", "stop"])

    async def test_cloud_state_poll_waits_for_the_selected_washer_and_program(self):
        wrong_washer = SimpleNamespace(puid="other", offline_state=1,
                                       status_list={"machine_status": 1, "Selected_program_ID": 11})
        wrong_program = SimpleNamespace(puid="target", offline_state=1,
                                        status_list={"machine_status": 1, "Selected_program_ID": 8})
        right_program = SimpleNamespace(puid="target", offline_state=1,
                                        status_list={"machine_status": "1", "Selected_program_ID": "11"})
        api = SimpleNamespace(get_appliances=AsyncMock(side_effect=[
            [wrong_washer, wrong_program], [wrong_washer, right_program],
        ]))
        with patch.object(capture_drive, "CYCLE_POLL_INTERVAL", 0):
            status = await capture_drive.wait_for_state(api, "target", (1,), program=11)
        self.assertEqual(status, "1")
        self.assertEqual(api.get_appliances.await_count, 2)

    async def test_wf3s_buttons_use_captured_actions(self):
        labels = ["Actions=1", "Actions=2", "Actions=3", "Actions=4", "Remote_hold=0", "Remote_hold=1"]
        gateway = StubGateway(fakes.FakeSession(labels).session())
        model = "WF3S8043BW3"
        bridge = bridgelib.Bridge(StubClient(), asyncio.get_running_loop(), gateway,
                                  model=model, offsets=catalog.PROFILES[model])
        values = [0] * 104
        values[14] = 3
        bridge.on_status(values)
        components = bridge.components()
        self.assertEqual({key: (component["cmd_t"], component["pl_prs"])
                          for key, component in components.items() if component["p"] == "button"},
                         {key: ("hisense_local/set/Actions", value)
                          for key, value in {"start": "2", "pause": "3", "resume": "2", "stop": "1"}.items()})
        self.assertNotIn("remote_hold", components)
        self.assertEqual(await bridge.command("Actions", "4"), "not offered")
        bridge.gate.set_inhibit("on")
        self.assertEqual(await bridge.command("Actions", "2"), "refused inhibit")
        self.assertEqual(await bridge.command("Actions", "3"), "ok")
        self.assertEqual(await bridge.command("Actions", "1"), "ok")
        self.assertEqual(gateway.sent, ["Actions=3", "Actions=1"])

    async def test_wf3s_controls_require_remote_on_current_link(self):
        labels = ["Actions=1", "Actions=2", "Actions=3", "Steam=0", "Steam=1", "temperature=4"]
        gateway = StubGateway(fakes.FakeSession(labels).session())
        model = "WF3S8043BW3"
        bridge = bridgelib.Bridge(StubClient(), asyncio.get_running_loop(), gateway,
                                  model=model, offsets=catalog.PROFILES[model])
        components = bridge.components()
        for key in ("start", "resume", "stop", "pause", "steam", "temperature"):
            self.assertEqual(components[key]["avty"][-1], {
                "t": "hisense_local/state",
                "value_template": "{{ 'online' if value_json.remote_control == 'ON' else 'offline' }}",
            })
            self.assertEqual(components[key]["avty_mode"], "all")
        self.assertEqual(components["remote_control"]["avty"],
                         [{"t": "hisense_local/alive"}, {"t": "hisense_local/washer"}])
        for key, platform in (("current_temperature", "sensor"), ("current_steam", "binary_sensor")):
            self.assertEqual(components[key]["p"], platform)
            self.assertEqual(components[key]["avty"], components["remote_control"]["avty"])
            self.assertNotIn("cmd_t", components[key])
        bridge.per_entity = True
        discovery = dict(bridge.discovery())
        self.assertEqual(discovery["homeassistant/switch/hisense_local/steam/config"]["avty"],
                         components["steam"]["avty"])

        values = [0] * 104
        self.assertEqual(await bridge.command("Actions", "2"), "refused remote control inactive")
        values[14] = 1
        bridge.on_status(values)
        for prop, payload in (("Actions", "1"), ("Actions", "3"), ("Steam", "ON"), ("temperature", "4")):
            self.assertEqual(await bridge.command(prop, payload), "refused remote control inactive")
        self.assertEqual(gateway.sent, [])
        self.assertEqual(bridge.state()["Steam"], "OFF")
        # A local setting can be visible even when the session lacks a command for that value.
        values[19], values[22] = 6, 0x80
        bridge.on_status(values)
        self.assertIsNone(bridge.state()["temperature"])
        self.assertEqual(bridge.state()["settings"], {"temperature": "60 °C", "steam": "ON"})

        values[14] = 3
        bridge.on_status(values)
        self.assertEqual(await bridge.command("Steam", "ON"), "ok")
        gateway.ready = False
        bridge.on_link(False)
        gateway.ready = True
        bridge.on_link(True)
        self.assertIsNone(bridge.state()["remote_control"])
        self.assertEqual(bridge.state()["settings"], {"temperature": None, "steam": None})
        self.assertEqual(await bridge.command("Actions", "2"), "refused remote control inactive")
        self.assertEqual(gateway.sent, ["Steam=1"])

    async def test_wf3s_reports_state_99_as_paused_and_keeps_the_cycle(self):
        model = "WF3S8043BW3"
        client = StubClient()
        bridge = bridgelib.Bridge(client, asyncio.get_running_loop(), StubGateway(None),
                                  model=model, offsets=catalog.PROFILES[model])
        values = [0] * 104
        values[18], values[29] = 11, 15
        values[16] = 35
        bridge.on_status(values)
        values[16] = 67
        bridge.on_status(values)
        cycle = bridge.cycle
        self.assertIsNotNone(cycle)
        values[16] = 99
        bridge.on_status(values)
        self.assertEqual(client.last("hisense_local/state")["machine_status"], "paused")
        values[16] = 67
        bridge.on_status(values)
        self.assertEqual(client.last("hisense_local/state")["machine_status"], "running")
        self.assertIs(bridge.cycle, cycle)


class WasherDryerReadingsTest(unittest.TestCase):
    def test_drying_needs_both_bytes(self):
        seen = {(0, 0): 0, (32, 1): 1, (36, 2): 2, (40, 3): 3, (6, 4): 30, (8, 4): 40, (12, 4): 60,
                (18, 4): 90, (24, 4): 120, (36, 4): 180, (48, 4): 240}
        for pair, want in seen.items():
            self.assertEqual(read("dry_time", frame(dry=pair)), want, pair)

    def test_a_drying_level_survives_the_machines_own_correction(self):
        self.assertEqual(read("dry_time", frame(state=72, dry=(30, 2))), 2)  # 180 cut to 150 minutes

    def test_program_steps(self):
        steps = ((35, "idle"), (43, "idle"), (3, "idle"), (65, "weighing"), (67, "washing"), (68, "rinsing"),
                 (71, "spinning"), (72, "drying"), (74, "finished"), (75, "waiting"))
        for raw, name in steps:
            self.assertEqual(read("phase", frame(state=raw)), name, raw)

    def test_options_that_share_a_byte(self):
        for options, on in ((0, set()), (1, {"Time_Save"}), (16, {"Prewash"}), (128, {"Steam"}),
                            (145, {"Time_Save", "Prewash", "Steam"})):
            got = {p for p in ("Time_Save", "Prewash", "Steam") if read(p, frame(options=options))}
            self.assertEqual(got, on, options)

    def test_program_index(self):
        for raw, program in ((7, 7), (22, 22), (25, 41), (26, 42)):
            self.assertEqual(read("Selected_program_ID", frame(program=raw)), program)

    def test_energy_past_one_kwh(self):
        self.assertEqual(read("cycle_energy", frame(b63=0, b64=99)), 0.99)
        self.assertEqual(read("cycle_energy", frame(b63=1, b64=1)), 1.01)

    def test_state_flags(self):
        for names, raws in (("ready", (34, 35, 36, 39, 43)), ("running", (65, 67, 68, 71, 72, 74)), ("stopped", (3,))):
            for raw in raws:
                self.assertEqual(read("machine_status", frame(state=raw)), names, raw)


class WasherDryerPickOffsetsTest(unittest.TestCase):
    def test_pinned_readings_win_over_a_calibration(self):
        profile = catalog.PROFILES[MODEL]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "status_offsets.json")
            self.assertEqual(app.pick_offsets(path, MODEL), profile)
            self.assertIn("phase", catalog.UNCALIBRATED)
            found = {"temperature": 7, "Time_Save": 22, "minutes_left": 29,
                     "machine_status": {"at": 16, "map": {"3": "stopped", "35": "ready", "67": "running"}}}
            with open(path, "w") as fh:
                json.dump({"offsets": found, "candidates": {"minutes_left": [29, 31, 33]}}, fh)
            got = app.pick_offsets(path, MODEL)
            self.assertEqual(got["temperature"], 7)
            self.assertEqual(got["phase"], profile["phase"])
            for field in catalog.PINNED[MODEL]:
                self.assertEqual(got[field], profile[field], field)
            self.assertIsNotNone(app.open_learner(path, tmp, {}))
            self.assertIsNone(app.open_learner(path, tmp, got, catalog.PINNED[MODEL]))  # nothing to settle


class WasherDryerBridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client, self.now = StubClient(), 1_000_000.0
        self.gw = StubGateway(fakes.FakeSession(LABELS).session())
        self.bridge = bridgelib.Bridge(self.client, asyncio.get_running_loop(), self.gw, model=MODEL,
                                       offsets=dict(catalog.PROFILES[MODEL]), clock=lambda: self.now)

    def state(self, values):
        self.bridge.on_status(values)
        return self.client.last("hisense_local/state")

    def events(self):
        return [t for t, _, _ in self.client.published if t == "hisense_local/event/cycle_done"]

    def test_discovery_offers_the_models_own_settings(self):
        (_, payload), = self.bridge.discovery()
        self.assertEqual(payload["dev"]["mdl"], MODEL)
        cmps = payload["cmps"]
        self.assertEqual(cmps["program"]["options"], ["Cotton", "Power 49'"])
        self.assertEqual(cmps["delay_end"]["options"], ["Off", "3 h"])
        self.assertEqual(cmps["dry"]["options"], ["Off", "Cupboard dry", "180 min"])
        self.assertEqual((cmps["extra_rinses"]["p"], cmps["extra_rinse"]["p"]), ("select", "switch"))
        self.assertNotIn("delay", cmps)
        self.assertNotIn("current_temperature", cmps)

    async def test_a_setting_is_sent_by_name(self):
        await self.bridge.command("dry_time", "Cupboard dry")
        await self.bridge.command("Selected_program_ID", "Power 49'")
        self.assertEqual(self.gw.sent, ["dry_time=2", "Selected_program_ID=41"])

    async def test_state_names(self):
        state = self.state(frame(program=25, end=3, dry=(36, 4), rinses=1, minutes=(1, 63)))
        self.assertEqual(state["Selected_program_ID"], "Power 49'")
        self.assertEqual((state["DelayEndTime"], state["dry_time"], state["ExtraRinseNum"]), ("3 h", "180 min", "+1"))
        self.assertEqual((state["minutes_left"], state["machine_status"]), (319, "ready"))

    async def test_phase_sensor(self):
        (_, payload), = self.bridge.discovery()
        self.assertEqual((payload["cmps"]["phase"]["p"], payload["cmps"]["phase"]["name"]), ("sensor", "Phase"))
        self.assertEqual(self.state(frame(state=72, dry=(30, 2)))["phase"], "drying")
        self.assertEqual(self.client.last("hisense_local/state")["dry_time"], "Cupboard dry")
        self.assertIsNone(self.state(frame(state=0x4F))["phase"])  # a step nobody has named
        self.state(frame(state=74, minutes=(0, 0)))
        self.bridge.no_ack_at, self.now = self.now, self.now + bridgelib.ASLEEP_AFTER
        state = self.bridge.state()
        self.assertEqual((state["machine_status"], state["phase"]), ("off", "idle"))

    async def test_a_long_wash_and_dry_is_done_once_at_the_end(self):
        self.state(frame(minutes=(1, 1)))
        for left in (257, 256, 255, 254, 1):  # 255 sits in the low byte alone
            self.now += 60
            state = self.state(frame(state=67, dry=(36, 2), minutes=divmod(left, 256)))
            self.assertEqual((state["machine_status"], state["minutes_left"]), ("running", left))
        self.assertEqual(self.events(), [])
        state = self.state(frame(state=74, minutes=(0, 0), b63=1, b64=54, b65=52, b66=12))
        self.assertEqual(state["machine_status"], "done")
        self.assertEqual(len(self.events()), 1)
        last = self.client.last("hisense_local/last_cycle")
        self.assertEqual((last["program"], last["spin"], last["kwh"], last["water_l"]),
                         ("Cotton", "1400 rpm", 1.54, 52.12))


class CalibrationPlanTest(unittest.TestCase):
    def test_steps_through_the_settings_that_were_recorded(self):
        steps = calibrate.plan(LABELS)
        self.assertEqual([s for s in steps if s.startswith(("DelayEnd", "dry_", "ExtraRinseNum"))],
                         ["DelayEndTime=3", "DelayEndTime=0", "dry_time=2", "dry_time=0",
                          "ExtraRinseNum=1", "ExtraRinseNum=0"])
        self.assertNotIn("DelayStartTime=0", steps)


if __name__ == "__main__":
    unittest.main()
