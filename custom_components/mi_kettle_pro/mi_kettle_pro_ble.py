import asyncio
import logging
import hashlib
import hmac
import os
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from bleak import BleakClient

from .const import (
    UUID_AUTH_INIT,
    UUID_AUTH,
    UUID_WARM_STATUS,
    UUID_READ_MODE_CONFIG,
    UUID_WRITE_MODE_CONFIG,
    UUID_WARM_SETTING_1,
    UUID_WARM_SETTING_2,
    OP_AUTH_INIT_1,
    OP_AUTH_INIT_2,
    OP_PREPARE_RAND,
    OP_PREPARE_TOKEN,
    OP_SUCCESS,
    OP_ALREADY_LOGIN,
    OP_DEV_PREPARE_RAND,
    OP_DEV_PREPARE_TOKEN,
    ACK_READY,
    ACK_SUCCESS,
    MI_ACTION_MAP,
    MI_ERROR_MAP,
    WARM_MODE_MAP,
    PRESET_COUNT,
    PRESET_CONFIG_LEN,
    DURATION_UNITS_PER_HOUR,
)

from .kettle_base import (
    CAP_DONE,
    CAP_ERROR,
    CAP_MEMORY,
    CAP_PRESET_SELECT,
    CAP_PRESETS,
    CAP_REBOIL,
    CAP_REMOTE_BUTTONS,
    CAP_WARM_AFTER_BOIL,
    CAP_WARM_ELAPSED,
    CAP_WARM_MODE_RAW,
    KettleDevice,
    MiKettlePreset,
    MiKettleStatus,
)
from .remote_buttons import (
    BUTTON_BOIL,
    BUTTON_KEEP_WARM,
    CMD_BOIL,
    CMD_KEEP_WARM,
    CMD_STOP,
    SELECTION_WINDOW_S,
    SETTLE_TIMEOUT_S,
    STATUS_IDLE,
    STOP_GAP_S,
    STOP_TIMEOUT_S,
    ButtonError,
    plan_boil,
    KEEP_WARM_HEAT_MAX,
    plan_heat,
    plan_keep_warm,
    supported_commands,
    tagged_write,
)

_LOGGER = logging.getLogger(__name__)

# Characteristics we subscribe to for notifications.
_NOTIFY_UUIDS = [UUID_AUTH, UUID_AUTH_INIT, UUID_WARM_STATUS, UUID_READ_MODE_CONFIG]
# Identical auth frames closer together than this are one frame delivered twice.
_DUP_WINDOW_S = 0.2


class MiKettleProDevice(KettleDevice):
    """Mi Smart Kettle Pro gen 1 (yunmi.kettle.v9-v12)."""

    capabilities = frozenset({
        CAP_PRESETS, CAP_PRESET_SELECT, CAP_WARM_AFTER_BOIL, CAP_MEMORY, CAP_REBOIL,
        CAP_WARM_MODE_RAW, CAP_DONE, CAP_ERROR, CAP_WARM_ELAPSED, CAP_REMOTE_BUTTONS,
    })
    # The Xiaomi Home app stops at 12 h; the firmware does not. The AA04 write
    # handler (same code in v9-v12 4.1.0_0003) copies the table unchecked and
    # sets the keep-warm limit to half-hours x 30 minutes, compared as a 32-bit
    # count of seconds. The byte allows up to 127.5 h; 24 h matches newer kettles.
    preset_hours_max = 24

    def __init__(self, ble_client: BleakClient, token: str):
        super().__init__(ble_client, token)

        # reboil (AA05 byte1) is write-only: AA02 byte 9 is never refreshed by
        # firmware, so we cannot read it back — track the last written value.
        self._reboil: int = 0

        self._dev_key = None
        self._app_key = None
        self._dev_iv = None
        self._app_iv = None
        self._app_random = None
        self._dev_random = None
        self._received_data = {}
        self._notify_events = {}
        # Last auth frame per characteristic, to drop duplicate deliveries.
        self._last_auth_rx: dict[str, tuple[bytes, float]] = {}
        self._step = "not started"
        # Boil / Keep warm buttons (patched firmware): one press at a time, and
        # when we last started keep warm (the kettle then reports idle for ~2 s).
        self._button_lock = asyncio.Lock()
        self._keep_warm_sent: float | None = None

    async def connect(self):
        for uuid in _NOTIFY_UUIDS:
            # The kettle drops the link without a clean unsubscribe when it is
            # lifted, and some BLE stacks then keep the old subscription and
            # deliver every notification twice. Clear it before subscribing.
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001 - nothing to clear is fine
                pass
            await self._client.start_notify(uuid, self._handle_notification)
        await self._authenticate()
        # Pull static + current settings once authenticated.
        await self._read_device_info()
        await self._read_presets()

    async def disconnect(self):
        """Gracefully tear down: stop notifications and drop the link."""
        self.is_login = False
        for uuid in _NOTIFY_UUIDS:
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001 - best-effort cleanup
                pass
        await super().disconnect()

    # ------------------------------------------------------------------ reads

    async def _read_presets(self):
        """Read the 10-byte gear table (AA03) and decode the 5 presets."""
        try:
            raw = await self._client.read_gatt_char(UUID_READ_MODE_CONFIG)
            presets = self._parse_presets(bytes(raw))
            if presets:
                self.presets = presets
                self._notify_listeners()
        except Exception as e:  # noqa: BLE001
            _LOGGER.debug("Could not read presets: %s", e)

    # ----------------------------------------------------------------- writes

    async def set_preset(self, index: int, temperature: int | None = None,
                         hours: float | None = None):
        """Modify one preset's temperature and/or keep-warm time (AA04).

        Read-modify-write of the whole 10-byte gear table so the other four
        presets are preserved.
        """
        if not self.is_login:
            raise ConnectionError("Not authenticated")
        if not 0 <= index < PRESET_COUNT:
            raise ValueError(f"preset index out of range: {index}")

        raw = await self._client.read_gatt_char(UUID_READ_MODE_CONFIG)
        data = bytearray(raw)
        if len(data) != PRESET_CONFIG_LEN:
            raise ValueError(f"Invalid gear-table length: {len(data)}")

        if temperature is not None:
            data[index * 2] = int(temperature)
        if hours is not None:
            data[index * 2 + 1] = int(round(hours * DURATION_UNITS_PER_HOUR))

        # AA04 is a WRITE (with response) characteristic — write-without-response
        # is silently dropped by the firmware (verified over the air).
        await self._client.write_gatt_char(UUID_WRITE_MODE_CONFIG, data, response=True)
        # Optimistically refresh local copy.
        self.presets = self._parse_presets(bytes(data))
        self._notify_listeners()

    async def set_gear(self, gear: int):
        """Select the active preset (AA01 byte 0)."""
        await self._write_mode(gear=gear)

    async def set_warm_mode(self, warm_mode: int):
        """Set the keep-warm mode (AA01 byte 1 / warmMode)."""
        await self._write_mode(warm_mode=warm_mode)

    async def _write_mode(self, gear: int | None = None, warm_mode: int | None = None):
        """Write AA01 = [gear, warmMode], preserving whichever isn't given."""
        if not self.is_login:
            raise ConnectionError("Not authenticated")
        cur_gear = self.status.gear if self.status else 0
        cur_warm = self.status.warm_mode if self.status else 0
        g = cur_gear if gear is None else int(gear)
        w = cur_warm if warm_mode is None else int(warm_mode)
        # AA01 is WRITE-with-response; response=False is dropped (verified OTA).
        await self._client.write_gatt_char(UUID_WARM_SETTING_1, bytes([g & 0xFF, w & 0xFF]),
                                           response=True)

    async def set_memory(self, memory: bool):
        await self._write_flags(memory=1 if memory else 0)

    async def set_reboil(self, reboil: bool):
        await self._write_flags(reboil=1 if reboil else 0)

    async def _write_flags(self, memory: int | None = None, reboil: int | None = None):
        """Write AA05 = [memory, reboil]. reboil is tracked locally (not readable)."""
        if not self.is_login:
            raise ConnectionError("Not authenticated")
        cur_mem = int(self.status.memory) if self.status else 0
        m = cur_mem if memory is None else int(memory)
        r = self._reboil if reboil is None else int(reboil)
        # AA05 is WRITE-with-response; response=False is dropped (verified OTA).
        await self._client.write_gatt_char(UUID_WARM_SETTING_2, bytes([m & 0xFF, r & 0xFF]),
                                           response=True)
        self._reboil = r

    @property
    def reboil(self) -> bool:
        return bool(self._reboil)

    # ------------------------------------- Boil / Keep warm (patched firmware)

    @property
    def remote_commands(self) -> frozenset[str]:
        return supported_commands(self.sw_version)

    async def press_button(self, button: str):
        """Press Boil or Keep warm the way the kettle's own button would act.

        See remote_buttons.py. Raises ButtonError with a user-facing message.
        """
        if button not in (BUTTON_BOIL, BUTTON_KEEP_WARM):
            raise ValueError(f"unknown button: {button}")
        await self._run_plan(button, plan_boil if button == BUTTON_BOIL else plan_keep_warm)

    async def start_heat(self, target: int) -> tuple[int, int] | None:
        """Start a one-time heat to ``target``; water_heater.py stops it there.

        Below 100 this is keep warm with the active preset set to the target,
        so the kettle eases off near the end instead of boiling on. (The app
        stops presets at 90; the firmware takes any value.) Returns (preset,
        original temperature) to give back to finish_heat, or None if no
        preset was changed. 100 is a boil, which never stops a running boil.
        """
        if target > KEEP_WARM_HEAT_MAX or CMD_KEEP_WARM not in self.remote_commands:
            await self._run_plan("heat", plan_heat)
            return None
        async with self._button_lock:
            if not self.is_login:
                raise ButtonError("The kettle is not connected")
            if CMD_STOP not in self.remote_commands:
                raise ButtonError("This needs the patched firmware 4.1.0_P004")
            status = self.status
            code = status.status_code if status else None
            selecting = (
                code == STATUS_IDLE
                and self._keep_warm_sent is not None
                and time.monotonic() - self._keep_warm_sent < SELECTION_WINDOW_S
            )
            plan_keep_warm(code, status.error_code if status else None, selecting)  # refuses on fault
            if code != STATUS_IDLE or selecting:
                # Something runs already: stop it so keep warm starts afresh
                # at the new temperature.
                await self._send_remote(CMD_STOP)
                self._keep_warm_sent = None
                if not await self._wait_status(lambda c: c == STATUS_IDLE, STOP_TIMEOUT_S):
                    raise ButtonError("The kettle did not stop, so heating was not started")
                await asyncio.sleep(STOP_GAP_S)
            gear = self.status.gear
            if gear is None or not 0 <= gear < PRESET_COUNT:
                raise ButtonError("No active preset reported by the kettle yet")
            raw = bytes(await self._client.read_gatt_char(UUID_READ_MODE_CONFIG))
            if len(raw) != PRESET_CONFIG_LEN:
                raise ButtonError("Could not read the presets")
            original = raw[gear * 2]
            restore = None
            if original != target:
                await self.set_preset(gear, temperature=target)
                restore = (gear, original)
            try:
                await self._send_remote(CMD_KEEP_WARM)
            except Exception:
                if restore:
                    await self.set_preset(gear, temperature=original)
                raise
            _LOGGER.debug("heat to %s: keep warm on preset %s (was %s)", target, gear, original)
            return restore

    async def finish_heat(self, restore: tuple[int, int] | None, stop: bool = True) -> bool:
        """End a one-time heat: stop the kettle (if ``stop``), then put the
        preset temperature back. True if the kettle is idle (or not stopped)."""
        stopped = await self.stop_heat() if stop else True
        if restore is not None:
            gear, temperature = restore
            await self.set_preset(gear, temperature=temperature)
        return stopped

    async def stop_heat(self) -> bool:
        """Stop heating or keeping warm. A stop that lands in the same firmware
        loop pass as a state change can be lost, so it is sent once more if the
        kettle doesn't go idle. True if the kettle reports idle afterwards."""
        async with self._button_lock:
            if not self.is_login:
                raise ButtonError("The kettle is not connected")
            if CMD_STOP not in self.remote_commands:
                raise ButtonError("This needs the patched firmware 4.1.0_P004")
            for _ in range(2):
                if self.status and self.status.status_code == STATUS_IDLE:
                    return True
                await self._send_remote(CMD_STOP)
                self._keep_warm_sent = None
                if await self._wait_status(lambda c: c == STATUS_IDLE, STOP_TIMEOUT_S):
                    return True
            return False

    async def _run_plan(self, what: str, planner):
        async with self._button_lock:
            if not self.is_login:
                raise ButtonError("The kettle is not connected")
            status = self.status
            code = status.status_code if status else None
            selecting = (
                code == STATUS_IDLE
                and self._keep_warm_sent is not None
                and time.monotonic() - self._keep_warm_sent < SELECTION_WINDOW_S
            )
            err = status.error_code if status else None
            plan = planner(code, err, selecting)
            missing = set(plan) - self.remote_commands
            if missing:
                raise ButtonError(
                    f"Firmware {self.sw_version or 'unknown'} can't {' / '.join(sorted(missing))}; "
                    "this needs the patched firmware 4.1.0_P004"
                )
            _LOGGER.debug("%s at status %s: sending %s", what, code, plan or "nothing")
            for i, cmd in enumerate(plan):
                await self._send_remote(cmd)
                # Wait until the status shows the change (the kettle needs ~0.3-1 s),
                # so a quick second press sees the new state like the real button.
                more = i + 1 < len(plan)
                if cmd == CMD_STOP:
                    self._keep_warm_sent = None
                    stopped = await self._wait_status(
                        lambda c: c == STATUS_IDLE, STOP_TIMEOUT_S if more else SETTLE_TIMEOUT_S)
                    if more:
                        if not stopped:
                            what = "boiling" if plan[i + 1] == CMD_BOIL else "keep warm"
                            raise ButtonError(f"The kettle did not stop, so {what} was not started")
                        await asyncio.sleep(STOP_GAP_S)
                elif cmd == CMD_BOIL:
                    await self._wait_status(lambda c: c != STATUS_IDLE, SETTLE_TIMEOUT_S)

    async def _send_remote(self, cmd: str):
        status = self.status
        if not status or status.gear is None or status.warm_mode is None:
            raise ButtonError("No status from the kettle yet")
        # The active preset and warmMode go back unchanged; only the tag is new.
        data = tagged_write(cmd, status.gear, status.warm_mode)
        # AA01 is WRITE-with-response; response=False is dropped (verified OTA).
        await self._client.write_gatt_char(UUID_WARM_SETTING_1, data, response=True)
        if cmd == CMD_KEEP_WARM:
            self._keep_warm_sent = time.monotonic()

    async def _wait_status(self, done, timeout: float) -> bool:
        """Wait until done(status_code) holds; False if it didn't within timeout."""
        deadline = time.monotonic() + timeout
        while True:
            if self.status and done(self.status.status_code):
                return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(0.1)

    # --------------------------------------------------------- auth handshake

    async def _authenticate(self):
        _LOGGER.debug("Starting authentication handshake")

        await self._write(UUID_AUTH_INIT, OP_AUTH_INIT_1)
        await self._write(UUID_AUTH_INIT, OP_AUTH_INIT_2)

        self._step = "login request (a4 / 24000000)"
        data = await self._wait_for_data(UUID_AUTH_INIT)
        _LOGGER.debug("Login request reply on 0010: %s", [d.hex() for d in data] or "NONE")
        if any(OP_ALREADY_LOGIN in bytes(d) for d in data):
            _LOGGER.debug("Already logged in (e2000000 shortcut)")
            self.is_login = True
            return
        if not data:
            _LOGGER.warning("No reply to the login request on 0010 within 2.5 s; continuing anyway")

        self._step = "app random: prepare (0b)"
        await self._write(UUID_AUTH, OP_PREPARE_RAND, expect_in_response=ACK_READY)

        self._step = "app random: frame"
        self._app_random = os.urandom(16)
        rand_payload = b"\x01\x00" + self._app_random
        await self._write(UUID_AUTH, rand_payload, expect_in_response=ACK_SUCCESS)

        self._step = "device random (0d)"
        await self._wait_for_handle_response(UUID_AUTH, OP_DEV_PREPARE_RAND, self._handle_dev_random)
        self._step = "device signature (0c)"
        await self._wait_for_handle_response(UUID_AUTH, OP_DEV_PREPARE_TOKEN, self._handle_dev_token)

        self._step = "app signature: prepare (0a)"
        await self._write(UUID_AUTH, OP_PREPARE_TOKEN, expect_in_response=ACK_READY)
        self._step = "app signature: frames"
        await self._send_app_token()

        self._step = "login result (21000000)"
        await self._wait_for_handle_response(UUID_AUTH_INIT, OP_SUCCESS, self._handle_login_success)

    async def _handle_dev_random(self):
        await self._write(UUID_AUTH, ACK_READY)
        data = await self._wait_for_data(UUID_AUTH)
        key = self._extract_key_from_chunks(data)
        if not key or len(key) != 16:
            raise ValueError("Failed to receive valid device random number")

        self._dev_random = key
        await self._write(UUID_AUTH, ACK_SUCCESS)
        self._derive_keys()

    async def _handle_dev_token(self):
        await self._write(UUID_AUTH, ACK_READY)

        chunks = []
        for _ in range(5):
            new_chunks = await self._wait_for_data(UUID_AUTH, timeout=1.0, single=False)
            if new_chunks:
                chunks.extend(new_chunks)

            current_payload = self._extract_key_from_chunks(chunks)
            if len(current_payload) >= 32:
                break

        dev_token_sig = self._extract_key_from_chunks(chunks)

        if len(dev_token_sig) != 32:
            raise ValueError(f"Invalid device signature length: expected 32, got {len(dev_token_sig)}")

        if not self._verify_device_signature(dev_token_sig):
            raise ValueError("Device signature verification failed")

        await self._write(UUID_AUTH, ACK_SUCCESS)

    async def _send_app_token(self):
        salt = self._app_random + self._dev_random
        app_sig = hmac.new(self._app_key, salt, hashlib.sha256).digest()

        part1 = b"\x01\x00" + app_sig[:18]
        part2 = b"\x02\x00" + app_sig[18:]

        await self._write(UUID_AUTH, part1)
        await self._write(UUID_AUTH, part2, expect_in_response=ACK_SUCCESS, wait_single=False)

    async def _handle_login_success(self):
        self.is_login = True
        _LOGGER.info("Authentication successful")

    def _derive_keys(self):
        salt = self._app_random + self._dev_random

        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=64,
            salt=salt,
            info=b"mible-login-info"
        )
        derived = hkdf.derive(self._token)

        self._dev_key = derived[:16]
        self._app_key = derived[16:32]
        self._dev_iv = derived[32:36]
        self._app_iv = derived[36:40]

    def _verify_device_signature(self, sig):
        if not self._app_random or not self._dev_random or not self._dev_key:
            return False

        salt_inv = self._dev_random + self._app_random
        expected_sig = hmac.new(self._dev_key, salt_inv, hashlib.sha256).digest()

        if hmac.compare_digest(sig, expected_sig):
            _LOGGER.info("Device signature verified")
            return True

        _LOGGER.warning("Standard verification failed, trying alternatives...")

        tokens_to_try = [self._token, self._token_str.encode("utf-8")]
        salts_to_try = [self._app_random + self._dev_random, self._dev_random + self._app_random]
        info_strings = [b"mible-login-info", b"mible-setup-info"]
        key_indices = [(0, 16), (16, 32)]

        for token_bytes in tokens_to_try:
            for hkdf_salt in salts_to_try:
                for info_bytes in info_strings:
                    hkdf = HKDF(
                        algorithm=hashes.SHA256(),
                        length=64,
                        salt=hkdf_salt,
                        info=info_bytes
                    )
                    try:
                        derived = hkdf.derive(token_bytes)
                    except Exception:
                        continue

                    for key_start, key_end in key_indices:
                        verify_key = derived[key_start:key_end]

                        for hmac_input in [self._dev_random + self._app_random, self._app_random + self._dev_random]:
                            expected = hmac.new(verify_key, hmac_input, hashlib.sha256).digest()

                            if hmac.compare_digest(sig, expected):
                                _LOGGER.info("Device signature verified with alternative params")
                                self._dev_key = derived[:16]
                                self._app_key = derived[16:32]
                                self._dev_iv = derived[32:36]
                                self._app_iv = derived[36:40]
                                self._token = token_bytes
                                return True

        _LOGGER.error("Device signature verification failed for all combinations")
        return False

    # -------------------------------------------------------- notify handling

    def _handle_notification(self, sender, data):
        uuid = str(sender.uuid).lower()

        if uuid == UUID_WARM_STATUS.lower():
            status = self._parse_status(bytes(data))
            if status:
                self.status = status
                self._notify_listeners()
            return

        if uuid == UUID_READ_MODE_CONFIG.lower():
            presets = self._parse_presets(bytes(data))
            if presets:
                self.presets = presets
                self._notify_listeners()
            return

        if uuid in (UUID_AUTH.lower(), UUID_AUTH_INIT.lower()):
            key = UUID_AUTH if uuid == UUID_AUTH.lower() else UUID_AUTH_INIT
            frame = bytes(data)
            now = time.monotonic()
            last = self._last_auth_rx.get(key)
            self._last_auth_rx[key] = (frame, now)
            if last and last[0] == frame and now - last[1] < _DUP_WINDOW_S:
                # The handshake never sends the same frame twice in a row;
                # this is a duplicate delivery from the BLE stack.
                _LOGGER.debug("auth RX %s: %s (duplicate delivery, dropped)", key[4:8], frame.hex())
                return
            _LOGGER.debug("auth RX %s: %s", key[4:8], frame.hex())
            self._received_data.setdefault(key, []).append(data)
            if key in self._notify_events:
                self._notify_events[key].set()

    def _parse_status(self, data: bytes) -> MiKettleStatus | None:
        if len(data) < 11:
            return None

        status_code = int(data[0])
        error_code = int(data[3])
        warm_mode = int(data[6])

        return MiKettleStatus(
            status_code=status_code,
            action=MI_ACTION_MAP.get(status_code, "unknown"),
            error_code=error_code,
            error=MI_ERROR_MAP.get(error_code, "unknown"),
            gear=int(data[4]),
            current_temperature=int(data[5]),
            warm_mode=warm_mode,
            warm_mode_desc=WARM_MODE_MAP.get(warm_mode, "unknown"),
            warm_minutes=int.from_bytes(data[7:9], "little"),
            reboil=bool(data[9]),
            memory=bool(data[10]),
            done=bool(data[2]),
        )

    def _parse_presets(self, data: bytes) -> list[MiKettlePreset] | None:
        if len(data) < PRESET_CONFIG_LEN:
            return None
        return [
            MiKettlePreset(
                index=i,
                temperature=int(data[i * 2]),
                hours=int(data[i * 2 + 1]) / DURATION_UNITS_PER_HOUR,
            )
            for i in range(PRESET_COUNT)
        ]

    # --------------------------------------------------------- low-level I/O

    async def _write(self, uuid, data, expect_in_response=None, wait_single=True):
        _LOGGER.debug("auth TX %s: %s", uuid[4:8], bytes(data).hex())
        await self._client.write_gatt_char(uuid, data, response=False)
        await asyncio.sleep(0.05)

        if expect_in_response:
            resp = await self._wait_for_data(uuid, single=wait_single)
            if expect_in_response not in resp:
                raise ValueError(
                    f"Expected response {expect_in_response.hex()} not received "
                    f"at step '{self._step}' (got {[bytes(r).hex() for r in resp] or 'nothing'}"
                    f"; still queued: {self._queued_hex()})"
                )

    async def _wait_for_data(self, uuid, timeout=2.5, single=True) -> list[bytes]:
        if not (uuid in self._received_data and self._received_data[uuid]):
            evt = self._notify_events.setdefault(uuid, asyncio.Event())
            evt.clear()
            try:
                await asyncio.wait_for(evt.wait(), timeout)
            except asyncio.TimeoutError:
                pass

        result = []
        if uuid in self._received_data:
            while self._received_data[uuid]:
                item = self._received_data[uuid].pop(0)
                result.append(item)
                if single:
                    break
        return result

    async def _wait_for_handle_response(self, uuid, expect_val, func):
        data = await self._wait_for_data(uuid)
        if expect_val in data:
            await func()
        else:
            raise ValueError(
                f"Expected {expect_val.hex()} at step '{self._step}' but got "
                f"{[bytes(d).hex() for d in data] or 'nothing'}"
            )

    def _queued_hex(self) -> dict:
        return {k[4:8]: [bytes(x).hex() for x in v] for k, v in self._received_data.items() if v}

    def _extract_key_from_chunks(self, chunks: list[bytes]) -> bytes:
        key = b""
        for chunk in chunks:
            if chunk.startswith(b"\x01\x00") or chunk.startswith(b"\x02\x00"):
                key += chunk[2:]
        return key
