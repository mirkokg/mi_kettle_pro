"""Config flow for Mi Kettle Pro integration."""

from __future__ import annotations

import asyncio
import base64
import logging
import re
import secrets
from typing import Any

import aiohttp
import voluptuous as vol
import homeassistant.helpers.selector as selector

from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .cloud import (
    CaptchaRequired,
    CloudDevice,
    CloudError,
    VerificationRequired,
    XiaomiCloud,
    normalize_mac,
)
from .coordinator import _create_device
from .miio import MiioClient, MiioError
from .models import (
    DEFAULT_MODEL,
    FAMILY_LEGACY,
    FAMILY_WIFI,
    MODELS,
    KettleModel,
    get_model,
    is_supported,
    is_wifi,
    model_from_advertisement,
)
from .register import RegisterError, Registration, register
from .const import (
    DOMAIN,
    CONF_DEVICE_MODEL,
    CONF_DEVICE_NAME,
    CONF_DEVICE_TOKEN,
    CONF_POLL_INTERVAL,
    DEFAULT_DEVICE_NAME,
    DEFAULT_POLL_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_CODE = "code"
CONF_DEVICE = "device"
CONF_QR = "qr"
CONF_ADDRESS = "address"
MODEL_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            selector.SelectOptionDict(value=m.model, label=f"{m.model} ({m.name})")
            for m in MODELS.values()
            if m.family != FAMILY_WIFI
        ],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)

STEP_MANUAL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_MAC): str,
        vol.Required(CONF_DEVICE_TOKEN): str,
        vol.Required(CONF_DEVICE_MODEL, default=DEFAULT_MODEL): MODEL_SELECTOR,
        vol.Required(CONF_DEVICE_NAME, default=DEFAULT_DEVICE_NAME): str,
    }
)

STEP_MANUAL_WIFI_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_DEVICE_TOKEN): str,
        vol.Required(CONF_DEVICE_NAME, default=DEFAULT_DEVICE_NAME): str,
    }
)

STEP_CLOUD_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): selector.TextSelector(
            selector.TextSelectorConfig(
                type=selector.TextSelectorType.PASSWORD, autocomplete="current-password"
            )
        ),
    }
)

STEP_CODE_SCHEMA = vol.Schema({vol.Required(CONF_CODE): str})


def validate_device_token(token: str, wifi: bool = False) -> bool:
    """A Bluetooth token is 24 hexadecimal characters, a Wi-Fi token 32."""
    return bool(re.fullmatch(r"[0-9a-fA-F]{%d}" % (32 if wifi else 24), token))


def _image_markdown(image: bytes) -> str:
    mime = "image/png" if image[:4] == b"\x89PNG" else "image/jpeg"
    return f"![captcha](data:{mime};base64,{base64.b64encode(image).decode()})"


class MiKettleProConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Mi Kettle Pro."""

    VERSION = 1

    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None
        self._cloud: XiaomiCloud | None = None
        self._captcha = ""
        self._verify_target = ""
        self._qr_url = ""
        self._qr_task: asyncio.Task | None = None
        self._kettles: dict[str, CloudDevice] = {}
        # Set when the flow started from Bluetooth discovery or the address was chosen.
        self._address: str | None = None
        self._name = DEFAULT_DEVICE_NAME
        self._bind_task: asyncio.Task | None = None
        self._bind_error = ""
        self._registration: Registration | None = None
        # Model recognised from the advertisement or chosen from the account.
        self._model: KettleModel | None = None

    # --- entry point ------------------------------------------------------

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """A kettle was found by Home Assistant's Bluetooth."""
        model = model_from_advertisement(discovery_info.name, discovery_info.service_data)
        if model is None:
            return self.async_abort(reason="not_supported")
        mac = normalize_mac(discovery_info.address) or discovery_info.address
        await self.async_set_unique_id(mac.replace(":", ""))
        self._abort_if_unique_id_configured()
        self._address = mac
        self._model = model
        self.context["title_placeholders"] = {"name": f"{model.name} ({mac})"}
        return await self.async_step_user()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how to get the token."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["cloud", "qr", "ble", "manual", "manual_wifi"],
            description_placeholders={
                "found": (
                f"Found **{self._model.name if self._model else 'kettle'}** at **{self._address}**.\n\n"
                if self._address else ""
            )
            },
        )

    # --- manual -----------------------------------------------------------

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter the MAC and token by hand."""
        errors: dict[str, str] = {}
        if user_input is not None:
            mac = normalize_mac(user_input[CONF_MAC])
            token = user_input[CONF_DEVICE_TOKEN].strip()
            if mac is None:
                errors[CONF_MAC] = "invalid_mac_format"
            elif not validate_device_token(token):
                errors[CONF_DEVICE_TOKEN] = "invalid_device_token_format"
            else:
                return await self._create(
                    mac, token, user_input[CONF_DEVICE_NAME], user_input[CONF_DEVICE_MODEL]
                )

        return self.async_show_form(
            step_id="manual",
            # Keep what was typed when the form comes back with an error.
            data_schema=self.add_suggested_values_to_schema(
                STEP_MANUAL_SCHEMA,
                user_input or {
                    CONF_MAC: self._address or "",
                    CONF_DEVICE_MODEL: self._model.model if self._model else DEFAULT_MODEL,
                },
            ),
            errors=errors,
        )

    async def async_step_manual_wifi(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter the IP address and token of a Wi-Fi kettle by hand."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_DEVICE_TOKEN].strip()
            if not validate_device_token(token, wifi=True):
                errors[CONF_DEVICE_TOKEN] = "invalid_wifi_token_format"
            else:
                error = await self._create_wifi(host, token, user_input[CONF_DEVICE_NAME])
                if isinstance(error, str):
                    errors["base"] = error
                else:
                    return error

        return self.async_show_form(
            step_id="manual_wifi",
            data_schema=self.add_suggested_values_to_schema(STEP_MANUAL_WIFI_SCHEMA, user_input),
            errors=errors,
        )

    async def _create_wifi(self, host: str, token: str, name: str) -> ConfigFlowResult | str:
        """Ask the kettle for its model and MAC, then create the entry; an error key on failure."""
        try:
            info = await MiioClient(host, token).info()
        except (MiioError, OSError) as err:
            _LOGGER.debug("Wi-Fi kettle at %s did not answer: %r", host, err)
            return "wifi_no_answer"
        model = str(info.get("model") or "")
        mac = normalize_mac(str(info.get("mac") or ""))
        if not is_wifi(model) or not is_supported(model):
            return "wifi_unsupported"
        if mac is None:
            return "wifi_no_answer"
        await self.async_set_unique_id(mac.replace(":", ""), raise_on_progress=False)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        return self.async_create_entry(
            title=self.get_entry_name(),
            data={
                CONF_HOST: host,
                CONF_MAC: mac,
                CONF_DEVICE_TOKEN: token.lower(),
                CONF_DEVICE_NAME: name,
                CONF_DEVICE_MODEL: model,
            },
        )

    # --- Xiaomi account: password -----------------------------------------

    def _new_cloud(self) -> XiaomiCloud:
        if self._session is None:
            # Own session without a cookie jar: the client sends its cookies itself,
            # and Xiaomi's cookies must not leak into Home Assistant's shared session.
            self._session = async_create_clientsession(
                self.hass, auto_cleanup=False, cookie_jar=aiohttp.DummyCookieJar()
            )
        self._cloud = XiaomiCloud(self._session)
        return self._cloud

    async def _login_step(self, step_id: str, run, schema: vol.Schema, placeholders=None):
        """Run one login call and move to the next step it asks for."""
        errors: dict[str, str] = {}
        try:
            await run()
        except CaptchaRequired as err:
            self._captcha = _image_markdown(err.image)
            return await self.async_step_captcha()
        except VerificationRequired as err:
            self._verify_target = err.target
            return await self.async_step_verify()
        except CloudError as err:
            _LOGGER.debug("Xiaomi login failed: %s", err)
            errors["base"] = "login_failed"
            placeholders = {**(placeholders or {}), "error": str(err)}
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("Xiaomi login failed: %r", err)
            errors["base"] = "cannot_connect"
        else:
            return await self.async_step_pick()
        return self.async_show_form(
            step_id=step_id,
            data_schema=schema,
            errors=errors,
            description_placeholders={"error": "", **(placeholders or {})},
        )

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Log in with the Xiaomi account."""
        if user_input is None:
            return self.async_show_form(
                step_id="cloud", data_schema=STEP_CLOUD_SCHEMA, description_placeholders={"error": ""}
            )
        cloud = self._new_cloud()
        schema = self.add_suggested_values_to_schema(
            STEP_CLOUD_SCHEMA, {CONF_USERNAME: user_input[CONF_USERNAME]}
        )
        return await self._login_step(
            "cloud",
            lambda: cloud.login(user_input[CONF_USERNAME].strip(), user_input[CONF_PASSWORD]),
            schema,
        )

    async def async_step_captcha(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Type the characters from the captcha picture."""
        placeholders = {"captcha": self._captcha}
        if user_input is None or self._cloud is None:
            return self.async_show_form(
                step_id="captcha",
                data_schema=STEP_CODE_SCHEMA,
                description_placeholders={**placeholders, "error": ""},
            )
        cloud = self._cloud
        return await self._login_step(
            "captcha",
            lambda: cloud.login_with_captcha(user_input[CONF_CODE].strip()),
            STEP_CODE_SCHEMA,
            placeholders,
        )

    async def async_step_verify(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter the code Xiaomi sent by SMS or email."""
        placeholders = {"target": self._verify_target}
        if user_input is None or self._cloud is None:
            return self.async_show_form(
                step_id="verify",
                data_schema=STEP_CODE_SCHEMA,
                description_placeholders={**placeholders, "error": ""},
            )
        cloud = self._cloud
        return await self._login_step(
            "verify",
            lambda: cloud.login_with_verify(user_input[CONF_CODE].strip()),
            STEP_CODE_SCHEMA,
            placeholders,
        )

    # --- Xiaomi account: QR code ------------------------------------------

    async def _start_qr(self) -> None:
        cloud = self._new_cloud()
        self._qr_url, timeout = await cloud.start_qr_login()
        self._qr_task = self.hass.async_create_background_task(
            cloud.wait_qr_login(timeout), "mi_kettle_pro_qr_login"
        )

    async def async_step_qr(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Scan a QR code with the Xiaomi Home app."""
        errors: dict[str, str] = {}
        placeholders = {"error": ""}
        if user_input is not None and self._qr_task is not None:
            # The long poll returns as soon as the login is confirmed in the app.
            await asyncio.wait({self._qr_task}, timeout=10)
            if not self._qr_task.done():
                errors["base"] = "qr_not_confirmed"
            elif (err := self._qr_task.exception()) is not None:
                _LOGGER.debug("QR login failed: %r", err)
                errors["base"] = "login_failed"
                placeholders["error"] = str(err) or "QR code expired"
                self._qr_task = None
            else:
                return await self.async_step_pick()

        if self._qr_task is None:
            try:
                await self._start_qr()
            except (CloudError, aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.debug("Could not get a QR code: %r", err)
                return self.async_abort(reason="cannot_connect")

        return self.async_show_form(
            step_id="qr",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_QR): selector.QrCodeSelector(
                        selector.QrCodeSelectorConfig(
                            data=self._qr_url,
                            scale=6,
                            error_correction_level=selector.QrErrorCorrectionLevel.QUARTILE,
                        )
                    )
                }
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    # --- choose the kettle ------------------------------------------------

    async def async_step_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a kettle from the account."""
        if not self._kettles:
            assert self._cloud is not None
            try:
                kettles = await self._cloud.find_kettles()
            except (CloudError, aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.debug("Could not read the device list: %r", err)
                return self.async_abort(reason="cannot_connect")
            self._kettles = {k.did: k for k in kettles if is_supported(k.model)}
            if not self._kettles:
                others = sorted({k.model for k in kettles})
                if others:
                    return self.async_abort(
                        reason="unsupported_kettles",
                        description_placeholders={"models": ", ".join(others)},
                    )
                return self.async_abort(reason="no_kettles")

        errors: dict[str, str] = {}
        if user_input is not None:
            kettle = self._kettles[user_input[CONF_DEVICE]]
            mac = normalize_mac(kettle.mac)
            if is_wifi(kettle.model):
                if not kettle.ip or not validate_device_token(kettle.token, wifi=True):
                    errors["base"] = "incomplete_wifi_device"
                else:
                    result = await self._create_wifi(
                        kettle.ip, kettle.token, user_input[CONF_DEVICE_NAME]
                    )
                    if not isinstance(result, str):
                        return result
                    errors["base"] = result
            elif mac is None or not validate_device_token(kettle.token):
                errors["base"] = "incomplete_device"
            else:
                return await self._create(
                    mac, kettle.token.lower(), user_input[CONF_DEVICE_NAME], kettle.model
                )

        configured = {e.unique_id for e in self._async_current_entries()}
        options = []
        default = None
        for k in self._kettles.values():
            mac = normalize_mac(k.mac) or k.mac or "?"
            notes = [k.model, f"Wi-Fi {k.ip or '?'}" if is_wifi(k.model) else mac]
            if mac.replace(":", "") in configured:
                notes.append("already added")
            else:
                if self._address and normalize_mac(k.mac) == self._address:
                    default = k.did
                default = default or k.did
                if (
                    not is_wifi(k.model)
                    and normalize_mac(k.mac)
                    and bluetooth.async_address_present(self.hass, mac, True)
                ):
                    notes.append("in range")
            options.append(
                selector.SelectOptionDict(value=k.did, label=f"{k.name} ({', '.join(notes)})")
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_DEVICE, default=default or options[0]["value"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=options, mode=selector.SelectSelectorMode.LIST
                    )
                ),
                vol.Required(CONF_DEVICE_NAME, default=DEFAULT_DEVICE_NAME): str,
            }
        )
        return self.async_show_form(
            step_id="pick",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
            description_placeholders={"count": str(len(options))},
        )

    # --- without Xiaomi account: bind over Bluetooth -----------------------

    def _nearby_kettles(self) -> dict[str, tuple[KettleModel, str]]:
        """MAC -> (model, label) for kettles Home Assistant hears that aren't added yet."""
        configured = {e.unique_id for e in self._async_current_entries()}
        found: dict[str, tuple[KettleModel, str]] = {}
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            mac = normalize_mac(info.address)
            if not mac:
                continue
            model = model_from_advertisement(info.name, info.service_data)
            if model is None or mac.replace(":", "") in configured:
                continue
            found[mac] = (model, f"{model.name}, {model.model} ({mac}, {info.rssi} dBm)")
        return found

    async def async_step_ble(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the kettle to bind and confirm."""
        nearby = self._nearby_kettles() if self._address is None else {}
        if user_input is not None:
            self._address = self._address or user_input[CONF_ADDRESS]
            if self._model is None and self._address in nearby:
                self._model = nearby[self._address][0]
            self._name = user_input[CONF_DEVICE_NAME]
            await self.async_set_unique_id(self._address.replace(":", ""), raise_on_progress=False)
            self._abort_if_unique_id_configured()
            self._bind_task = None
            return await self.async_step_ble_bind()

        fields: dict[Any, Any] = {}
        if self._address is None:
            if not nearby:
                return self.async_abort(reason="no_kettles_nearby")
            fields[vol.Required(CONF_ADDRESS, default=next(iter(nearby)))] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[selector.SelectOptionDict(value=m, label=l) for m, (_, l) in nearby.items()],
                    mode=selector.SelectSelectorMode.LIST,
                )
            )
        fields[vol.Required(CONF_DEVICE_NAME, default=DEFAULT_DEVICE_NAME)] = str
        return self.async_show_form(
            step_id="ble",
            data_schema=vol.Schema(fields),
            description_placeholders={"kettle": self._address or "the kettle you choose"},
        )

    async def _bind(self) -> Registration:
        assert self._address is not None
        ble_device = bluetooth.async_ble_device_from_address(self.hass, self._address, connectable=True)
        if ble_device is None:
            raise RegisterError("Home Assistant doesn't hear the kettle. Put it on its base and try again.")
        client = await establish_connection(
            BleakClientWithServiceCache, ble_device, self._address, max_attempts=3
        )
        model = self._model or get_model(None)
        try:
            if model.family == FAMILY_LEGACY:
                # The old Mi login has no separate binding: the kettle keeps the
                # token of the first login, so a fresh random token is the binding.
                registration = Registration(token=secrets.token_hex(12), bind_key="", did="")
            else:
                registration = await register(client)
            # Prove the new token works before saving it.
            kettle = _create_device(model, client, registration.token, self._address)
            await kettle.connect()
            if not kettle.is_login:
                raise RegisterError("the kettle was bound, but the login with the new token failed")
            return registration
        finally:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Disconnect after binding failed", exc_info=True)

    async def async_step_ble_bind(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Bind and log in once, while showing a spinner."""
        if self._bind_task is None:
            self._bind_task = self.hass.async_create_background_task(
                self._bind(), "mi_kettle_pro_bind"
            )
        if not self._bind_task.done():
            return self.async_show_progress(
                step_id="ble_bind",
                progress_action="bind",
                progress_task=self._bind_task,
                description_placeholders={"kettle": self._address or ""},
            )
        try:
            self._registration = self._bind_task.result()
        except Exception as err:  # noqa: BLE001 - shown to the user, details in the log
            _LOGGER.debug("Binding %s failed", self._address, exc_info=True)
            self._bind_error = str(err) or type(err).__name__
            self._bind_task = None
            return self.async_show_progress_done(next_step_id="ble_failed")
        return self.async_show_progress_done(next_step_id="ble_done")

    async def async_step_ble_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show why binding failed; Submit tries again."""
        if user_input is not None:
            return await self.async_step_ble_bind()
        return self.async_show_form(
            step_id="ble_failed",
            data_schema=vol.Schema({}),
            description_placeholders={"error": self._bind_error},
        )

    async def async_step_ble_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._registration is not None and self._address is not None
        return await self._create(
            self._address, self._registration.token, self._name,
            (self._model or get_model(None)).model,
        )

    # --- shared -----------------------------------------------------------

    async def _create(self, mac: str, token: str, name: str, model: str) -> ConfigFlowResult:
        # raise_on_progress=False: a discovery flow for the same kettle may be open.
        await self.async_set_unique_id(mac.replace(":", ""), raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self.get_entry_name(),
            data={
                CONF_MAC: mac,
                CONF_DEVICE_TOKEN: token,
                CONF_DEVICE_NAME: name,
                CONF_DEVICE_MODEL: model,
            },
        )

    @callback
    def async_remove(self) -> None:
        """Stop the QR long poll and close the login session."""
        for task in (self._qr_task, self._bind_task):
            if task is not None:
                task.cancel()
        if self._session is not None:
            # Sessions from async_create_clientsession share HA's connector:
            # detach instead of close.
            self._session.detach()
            self._session = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> MiKettleProOptionsFlow:
        """Get the options flow for this handler."""
        return MiKettleProOptionsFlow()

    def get_entry_name(self):
        # Get current device count to generate default device name
        current_entries = self._async_current_entries()
        device_count = len(current_entries) + 1
        default_device_name = f"Kettle #{device_count}"
        return default_device_name


class MiKettleProOptionsFlow(OptionsFlow):
    """Handle options flow for Mi Kettle Pro."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        data = self.config_entry.data
        options = self.config_entry.options
        errors: dict[str, str] = {}
        wifi = is_wifi(data.get(CONF_DEVICE_MODEL))
        if wifi and user_input is not None:
            # Wi-Fi kettles are polled on a fixed schedule; only the address and token change.
            user_input = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}

        if user_input is not None:
            # Validate the input
            if not wifi and not 10 <= user_input[CONF_POLL_INTERVAL] <= 300:
                errors["base"] = "invalid_poll_interval"
            elif not validate_device_token(user_input[CONF_DEVICE_TOKEN], wifi=wifi):
                errors["base"] = (
                    "invalid_wifi_token_format" if wifi else "invalid_device_token_format"
                )
            else:
                new_data = {**self.config_entry.data, **user_input}
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data=new_data,
                )
                # Reconnect with the new token or address.
                self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)

                # Update the options
                return self.async_create_entry(data=options)

        if wifi:
            options_schema = vol.Schema(
                {
                    vol.Required(CONF_HOST, default=data.get(CONF_HOST, "")): str,
                    vol.Required(CONF_DEVICE_TOKEN, default=data.get(CONF_DEVICE_TOKEN, "")): str,
                }
            )
            return self.async_show_form(step_id="init", data_schema=options_schema, errors=errors)

        options_schema = vol.Schema(
            {
                vol.Required(
                    CONF_DEVICE_TOKEN,
                    default=data.get(CONF_DEVICE_TOKEN, ""),
                ): str,
                vol.Optional(
                    CONF_POLL_INTERVAL,
                    default=data.get(
                        CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
                    ),
                ): vol.All(vol.Coerce(int), vol.Range(min=10, max=300)),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=options_schema,
            errors=errors,
        )
