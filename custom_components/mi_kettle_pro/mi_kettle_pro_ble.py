import asyncio
import logging
import hashlib
import hmac
import os
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from bleak import BleakClient

from .const import (
    UUID_AUTH_INIT,
    UUID_AUTH,
    UUID_WARM_STATUS,
    UUID_READ_MODE_CONFIG,
    UUID_WRITE_MODE_CONFIG,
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
    CUSTOME_MODE_ACTION_MAP,
    WARM_INDEX,
    HEAT_INDEX,
    WARM_KEEP_DURATION,
    HEAT_MAINTENANCE_DURATION,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class MiKettleStatus:
    action: str
    mode: int
    mode_desc: str
    current_temperature: int
    warm_after_boil: bool
    warm_after_take_off: bool


class MiKettleProDevice:

    def __init__(self, ble_client: BleakClient, token: str):
        self._client = ble_client
        self._token_str = token
        self._token = bytes.fromhex(token)
        self._callbacks: list[Callable[[MiKettleStatus], None]] = []
        
        self.is_login = False
        self._dev_key = None
        self._app_key = None
        self._dev_iv = None
        self._app_iv = None
        self._app_random = None
        self._dev_random = None
        self._received_data = {}
        self._notify_events = {}

    @property
    def is_connected(self) -> bool:
        return self._client.is_connected

    async def connect(self):
        for uuid in [UUID_AUTH, UUID_AUTH_INIT, UUID_WARM_STATUS]:
            await self._client.start_notify(uuid, self._handle_notification)
        await self._authenticate()

    async def disconnect(self):
        self.is_login = False
        self._callbacks.clear()

    def register_callback(self, callback: Callable[[MiKettleStatus], None]):
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def unregister_callback(self, callback: Callable[[MiKettleStatus], None]):
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    async def _authenticate(self):
        _LOGGER.debug("Starting authentication handshake")
        
        await self._write(UUID_AUTH_INIT, OP_AUTH_INIT_1)
        await self._write(UUID_AUTH_INIT, OP_AUTH_INIT_2)
        
        data = await self._wait_for_data(UUID_AUTH_INIT)
        if OP_ALREADY_LOGIN in data:
            _LOGGER.debug("Already logged in")
            self.is_login = True
            return

        await self._write(UUID_AUTH, OP_PREPARE_RAND, expect_in_response=ACK_READY)
        
        self._app_random = os.urandom(16)
        rand_payload = b"\x01\x00" + self._app_random
        await self._write(UUID_AUTH, rand_payload, expect_in_response=ACK_SUCCESS)
        
        await self._wait_for_handle_response(UUID_AUTH, OP_DEV_PREPARE_RAND, self._handle_dev_random)
        await self._wait_for_handle_response(UUID_AUTH, OP_DEV_PREPARE_TOKEN, self._handle_dev_token)
        
        await self._write(UUID_AUTH, OP_PREPARE_TOKEN, expect_in_response=ACK_READY)
        await self._send_app_token()
        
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

    async def refresh_status(self):
        if not self.is_login:
            return

    async def set_mode(self, warm_temp=None, heat_temp=None):
        if not self.is_login:
            raise ConnectionError("Not authenticated")

        data = await self._client.read_gatt_char(UUID_READ_MODE_CONFIG)
        if not data or len(data) != 10:
            raise ValueError("Invalid mode config data")

        current_data = bytearray(data)

        if warm_temp is not None:
            idx = WARM_INDEX * 2
            current_data[idx] = int(warm_temp)
            current_data[idx + 1] = WARM_KEEP_DURATION

        if heat_temp is not None:
            idx = HEAT_INDEX * 2
            current_data[idx] = int(heat_temp)
            current_data[idx + 1] = HEAT_MAINTENANCE_DURATION

        await self._client.write_gatt_char(UUID_WRITE_MODE_CONFIG, current_data, response=False)

    def _handle_notification(self, sender, data):
        matched_uuid = None
        for known_uuid in [UUID_AUTH, UUID_AUTH_INIT, UUID_WARM_STATUS]:
            if str(sender.uuid).lower() == known_uuid.lower():
                matched_uuid = known_uuid
                break
        
        if matched_uuid == UUID_WARM_STATUS:
            status = self._parse_status(data)
            if status:
                for cb in self._callbacks:
                    cb(status)
        
        if matched_uuid in [UUID_AUTH, UUID_AUTH_INIT]:
            if matched_uuid not in self._received_data:
                self._received_data[matched_uuid] = []
            self._received_data[matched_uuid].append(data)
            
            if matched_uuid in self._notify_events:
                self._notify_events[matched_uuid].set()

    def _parse_status(self, data: bytes) -> MiKettleStatus | None:
        if len(data) < 11:
            return None
        
        action_id = int(data[0])
        mode_id = int(data[4])
        
        return MiKettleStatus(
            action=MI_ACTION_MAP.get(action_id, "unknown"),
            mode=mode_id,
            mode_desc=CUSTOME_MODE_ACTION_MAP.get(mode_id, "unknown"),
            current_temperature=int(data[5]),
            warm_after_boil=bool(data[6]),
            warm_after_take_off=bool(data[10])
        )

    async def _write(self, uuid, data, expect_in_response=None, wait_single=True):
        await self._client.write_gatt_char(uuid, data, response=False)
        await asyncio.sleep(0.05)
        
        if expect_in_response:
            resp = await self._wait_for_data(uuid, single=wait_single)
            if expect_in_response not in resp:
                raise ValueError(f"Expected response {expect_in_response.hex()} not received")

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
            raise ValueError(f"Expected {expect_val.hex()} but got {[d.hex() for d in data]}")

    def _extract_key_from_chunks(self, chunks: list[bytes]) -> bytes:
        key = b""
        for chunk in chunks:
            if chunk.startswith(b"\x01\x00") or chunk.startswith(b"\x02\x00"):
                key += chunk[2:]
        return key
