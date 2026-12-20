"""Xiaomi account login and device list, used to fetch the kettle's token and MAC.

Python port of the cloud client in homebridge-xiaomi-camera
(packages/xiaomi-client-api/cloud.ts), itself a port of go2rtc pkg/xiaomi.

The password is only used for the login request and never stored. The device
list contains each device's token: never log it.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import string
import time
from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlparse

import aiohttp

_LOGGER = logging.getLogger(__name__)

ACCOUNT = "https://account.xiaomi.com"
SID = "xiaomiio"
REGIONS = ["cn", "de", "i2", "in", "ru", "sg", "tw", "us"]
TIMEOUT = aiohttp.ClientTimeout(total=15)
LOGIN_PREFIX = "&&&START&&&"


class CloudError(Exception):
    """Login or API call failed."""


class CaptchaRequired(CloudError):
    """Xiaomi wants a captcha. `image` is the picture to show."""

    def __init__(self, image: bytes) -> None:
        super().__init__("captcha required")
        self.image = image


class VerificationRequired(CloudError):
    """Xiaomi sent a code by SMS or email. `target` is the masked address."""

    def __init__(self, target: str) -> None:
        super().__init__("verification code required")
        self.target = target


class _MissingServiceToken(CloudError):
    pass


@dataclass
class CloudDevice:
    """A device from the account's device list."""

    did: str
    name: str
    model: str
    mac: str
    token: str
    region: str
    # Wi-Fi devices only: the address on the home network.
    ip: str = ""


# --- signing --------------------------------------------------------------


def rc4(key: bytes, data: bytes, drop: int = 1024) -> bytes:
    """RC4 that drops the first `drop` keystream bytes (Xiaomi "rc4_hash")."""
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) & 0xFF
        s[i], s[j] = s[j], s[i]
    i = j = 0
    out = bytearray()
    for n in range(drop + len(data)):
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        if n >= drop:
            out.append(data[n - drop] ^ s[(s[i] + s[j]) & 0xFF])
    return bytes(out)


def gen_nonce(now: float | None = None) -> bytes:
    minutes = int((time.time() if now is None else now) // 60) & 0xFFFFFFFF
    return os.urandom(8) + minutes.to_bytes(4, "big")


def signed_nonce(ssecurity: bytes, nonce: bytes) -> bytes:
    return hashlib.sha256(ssecurity + nonce).digest()


def _signature(method: str, path: str, values: dict[str, str], snonce: bytes) -> str:
    s = f"{method}&{path}&data={values['data']}"
    if "rc4_hash__" in values:
        s += f"&rc4_hash__={values['rc4_hash__']}"
    s += "&" + base64.b64encode(snonce).decode()
    return base64.b64encode(hashlib.sha1(s.encode()).digest()).decode()


def encode_values(
    method: str, path: str, params: str, ssecurity: bytes, nonce: bytes | None = None
) -> tuple[bytes, dict[str, str]]:
    """Encrypt and sign a request. Returns (signed nonce, form values)."""
    nonce = nonce or gen_nonce()
    snonce = signed_nonce(ssecurity, nonce)
    values = {"data": params}
    values["rc4_hash__"] = _signature(method, path, values, snonce)
    values["data"] = base64.b64encode(rc4(snonce, values["data"].encode())).decode()
    values["rc4_hash__"] = base64.b64encode(
        rc4(snonce, values["rc4_hash__"].encode())
    ).decode()
    return snonce, {
        "data": values["data"],
        "rc4_hash__": values["rc4_hash__"],
        "signature": _signature(method, path, values, snonce),
        "_nonce": base64.b64encode(nonce).decode(),
    }


def decode_response(body: str, snonce: bytes) -> Any:
    res = json.loads(rc4(snonce, base64.b64decode(body.strip())))
    if res.get("code") != 0:
        raise CloudError(res.get("message") or str(res.get("code")))
    return res.get("result")


def base_url(region: str) -> str:
    if region in ("de", "i2", "in", "ru", "sg", "tw", "us"):
        return f"https://{region}.api.io.mi.com/app"
    return "https://api.io.mi.com/app"


def normalize_mac(mac: str) -> str | None:
    """`a4c138123456` or `a4-c1-…` -> `A4:C1:38:12:34:56`; None if invalid."""
    hexs = "".join(c for c in mac if c not in ":-. ").upper()
    if len(hexs) != 12 or any(c not in string.hexdigits for c in hexs):
        return None
    return ":".join(hexs[i : i + 2] for i in range(0, 12, 2))


# Models that speak this integration's protocol (Standard Auth login and the
# AA01-AA05 settings/status service). Checked against the Mi Home plugins and
# firmware: v9-v12 share one plugin and firmware family (Telink TLSR8269).
# v1-v7 use the older RC4 login, v13-v16 (Telink 8251) use MIoT spec
# properties instead of AA0x, v19-v21 and ym3pro are Wi-Fi (local miIO).
# yunmi.kettle.r* and xiaomi.kettle.mek* are water dispensers.
# Supported models live in models.py; re-exported here for older imports.
from .models import SUPPORTED_MODELS, is_supported  # noqa: E402,F401


def is_kettle(model: str) -> bool:
    """Any Viomi/Mi kettle, supported or not (not the water dispensers)."""
    return model.startswith("yunmi.kettle.v") or (
        model.startswith("xiaomi.kettle.") and not model.startswith("xiaomi.kettle.mek")
    )


# --- HTTP -----------------------------------------------------------------


@dataclass
class _Response:
    status: int
    url: str
    headers: Any
    cookies: dict[str, str]
    body: bytes


def _read_login(body: bytes) -> dict[str, Any]:
    text = body.decode(errors="replace")
    if not text.startswith(LOGIN_PREFIX):
        raise CloudError(text[:200])
    return json.loads(text[len(LOGIN_PREFIX) :])


def _captcha_url(v: dict[str, Any]) -> str:
    # Xiaomi sends "captchaUrl"; go2rtc's Go JSON decoding matches it case-insensitively.
    return v.get("captchaUrl") or v.get("captchaURL") or ""


def _login_error(v: dict[str, Any], default: str) -> str:
    if v.get("code") == 70016:
        return "Wrong account or password"
    return v.get("desc") or v.get("description") or default


def _rand(n: int) -> str:
    chars = string.digits + string.ascii_letters
    return "".join(secrets.choice(chars) for _ in range(n))


class XiaomiCloud:
    """One login session. Not thread-safe; use one per config flow."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        # The session must not keep cookies (DummyCookieJar): every request
        # sends exactly the cookies given here, like the TypeScript client.
        self._session = session
        self._auth: dict[str, str] = {}
        self._ssecurity = b""
        self._service_token = ""
        self._cookies = ""
        self.user_id = ""
        self.pass_token = ""

    async def _once(
        self,
        method: str,
        url: str,
        *,
        body: dict[str, str] | None = None,
        cookies: str = "",
        timeout: aiohttp.ClientTimeout = TIMEOUT,
    ) -> _Response:
        headers = {}
        if cookies:
            headers["Cookie"] = cookies
        data = None
        if body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            data = urlencode(body)
        async with self._session.request(
            method, url, data=data, headers=headers, allow_redirects=False, timeout=timeout
        ) as res:
            jar: dict[str, str] = {}
            for line in res.headers.getall("Set-Cookie", []):
                pair = line.split(";", 1)[0]
                if "=" in pair:
                    name, value = pair.split("=", 1)
                    if name.strip():
                        jar[name.strip()] = value.strip()
            return _Response(res.status, url, res.headers, jar, await res.read())

    async def _follow(self, url: str, cookies: str = "") -> list[_Response]:
        hops = [await self._once("GET", url, cookies=cookies)]
        host = urlparse(url).hostname or ""
        for _ in range(10):
            res = hops[-1]
            location = res.headers.get("Location")
            if not 300 <= res.status < 400 or not location:
                break
            nxt = urljoin(res.url, location)
            keep = cookies if (urlparse(nxt).hostname or "").endswith(host) else ""
            hops.append(await self._once("GET", nxt, cookies=keep))
        return hops

    # --- login ------------------------------------------------------------

    async def login(self, username: str, password: str) -> None:
        """Password login. Raises CaptchaRequired or VerificationRequired."""
        v1 = _read_login(
            (await self._once("GET", f"{ACCOUNT}/pass/serviceLogin?_json=true&sid={SID}")).body
        )
        values = {
            "_json": "true",
            "hash": hashlib.md5(password.encode()).hexdigest().upper(),
            "sid": v1["sid"],
            "callback": v1["callback"],
            "_sign": v1["_sign"],
            "qs": v1["qs"],
            "user": username,
        }
        cookies = "deviceId=" + _rand(16)
        if self._auth.get("captcha_code"):
            values["captCode"] = self._auth["captcha_code"]
            cookies += "; ick=" + self._auth.get("ick", "")

        res = await self._once(
            "POST", f"{ACCOUNT}/pass/serviceLoginAuth2", body=values, cookies=cookies
        )
        v2 = _read_login(res.body)
        self._auth = {"username": username, "password": password}

        if _captcha_url(v2):
            await self._get_captcha(_captcha_url(v2))
        if v2.get("notificationUrl"):
            await self._auth_start(v2["notificationUrl"])
        if not v2.get("location"):
            raise CloudError(_login_error(v2, "login failed"))

        self._auth = {}
        self._ssecurity = base64.b64decode(v2.get("ssecurity") or "")
        self.pass_token = v2.get("passToken") or ""
        await self._finish(v2["location"], True)

    async def login_with_captcha(self, code: str) -> None:
        if "ick" not in self._auth:
            raise CloudError("wrong login step")
        self._auth["captcha_code"] = code
        if self._auth.get("flag"):
            await self._send_ticket()
        await self.login(self._auth["username"], self._auth["password"])

    async def login_with_verify(self, ticket: str) -> None:
        if not self._auth.get("flag"):
            raise CloudError("wrong login step")
        url = (
            f"{ACCOUNT}/identity/auth/verify{self._verify_name()}?_flag={self._auth['flag']}"
            f"&ticket={quote(ticket)}&trust=false&_json=true"
        )
        res = await self._once(
            "POST", url, cookies="identity_session=" + self._auth.get("identity_session", "")
        )
        value = _read_login(res.body)
        if not value.get("location"):
            raise CloudError(_login_error(value, "wrong code"))
        try:
            await self._finish(value["location"], True)
        except _MissingServiceToken:
            await self.login_with_token(self.user_id, self.pass_token)

    async def _get_captcha(self, captcha_url: str) -> None:
        res = await self._once("GET", ACCOUNT + captcha_url)
        self._auth["ick"] = res.cookies.get("ick", "")
        raise CaptchaRequired(res.body)

    async def _auth_start(self, notification_url: str) -> None:
        url = notification_url.replace("/fe/service/identity/authStart", "/identity/list")
        hops = await self._follow(url)
        v1 = _read_login(hops[-1].body)
        if v1.get("flag") not in (4, 8):
            raise CloudError(f"unsupported verification method {v1.get('flag')}")
        session = ""
        for hop in hops:
            session = hop.cookies.get("identity_session", session)
        self._auth["flag"] = str(v1["flag"])
        self._auth["identity_session"] = session
        await self._send_ticket()

    def _verify_name(self) -> str:
        return {"4": "Phone", "8": "Email"}.get(self._auth.get("flag", ""), "")

    async def _send_ticket(self) -> None:
        name = self._verify_name()
        cookies = "identity_session=" + self._auth.get("identity_session", "")
        v1 = _read_login(
            (
                await self._once(
                    "GET",
                    f"{ACCOUNT}/identity/auth/verify{name}?_flag={self._auth['flag']}&_json=true",
                    cookies=cookies,
                )
            ).body
        )
        capt = self._auth.get("captcha_code", "")
        if capt:
            cookies += "; ick=" + self._auth.get("ick", "")
        v2 = _read_login(
            (
                await self._once(
                    "POST",
                    f"{ACCOUNT}/identity/auth/send{name}Ticket",
                    body={"_json": "true", "icode": capt, "retry": "0"},
                    cookies=cookies,
                )
            ).body
        )
        if _captcha_url(v2):
            await self._get_captcha(_captcha_url(v2))
        if v2.get("code") != 0:
            raise CloudError(_login_error(v2, "could not send the verification code"))
        raise VerificationRequired(
            v1.get("maskedPhone") or v1.get("maskedEmail") or "your phone or email"
        )

    async def _finish(self, location: str, follow_skip: bool) -> None:
        hops = await self._follow(location)
        last = hops[-1]
        if last.status != 200:
            raise CloudError(f"HTTP {last.status}")
        c_user_id = service_token = ""
        for hop in hops:
            for name, value in hop.cookies.items():
                if name == "userId":
                    self.user_id = value
                elif name == "cUserId":
                    c_user_id = value
                elif name == "serviceToken":
                    service_token = value
                elif name == "passToken":
                    self.pass_token = value
            pragma = hop.headers.get("extension-pragma")
            if pragma:
                ssec = json.loads(pragma).get("ssecurity")
                if ssec:
                    self._ssecurity = base64.b64decode(ssec)

        skip = parse_qs(urlparse(last.url).query).get("skipUrl")
        if follow_skip and skip:
            await self._finish(urljoin(last.url, skip[0]), False)
            return
        if not self.user_id or not self.pass_token:
            raise CloudError("missing userId or passToken")
        if not service_token:
            raise _MissingServiceToken("missing serviceToken")
        if not self._ssecurity:
            raise CloudError("missing ssecurity")
        self._service_token = service_token
        self._cookies = f"userId={self.user_id}; cUserId={c_user_id}; serviceToken={service_token}"
        self._auth = {}

    async def login_with_token(self, user_id: str, pass_token: str) -> None:
        res = await self._once(
            "GET",
            f"{ACCOUNT}/pass/serviceLogin?_json=true&sid={SID}",
            cookies=f"userId={user_id}; passToken={pass_token}",
        )
        value = _read_login(res.body)
        if not value.get("location"):
            raise CloudError("session expired, log in again")
        self.user_id = user_id
        self._ssecurity = base64.b64decode(value.get("ssecurity") or "")
        self.pass_token = value.get("passToken") or pass_token
        await self._finish(value["location"], True)

    async def start_qr_login(self) -> tuple[str, int]:
        """Returns (text to show as a QR code, timeout in seconds). Then await `wait_qr_login`."""
        res = await self._once(
            "GET",
            f"{ACCOUNT}/longPolling/loginUrl?_json=true&_qrsize=240&sid={SID}"
            f"&callback={quote('https://sts.api.io.mi.com/sts', safe='')}",
        )
        value = _read_login(res.body)

        def xiaomi(u: str | None) -> bool:
            p = urlparse(u or "")
            host = p.hostname or ""
            return p.scheme == "https" and (host == "xiaomi.com" or host.endswith(".xiaomi.com"))

        # loginUrl is what the QR code encodes; "qr" is only a picture of it.
        if not xiaomi(value.get("loginUrl")) or not xiaomi(value.get("lp")):
            raise CloudError("no QR code in the reply")
        self._auth = {"lp": value["lp"]}
        return value["loginUrl"], int(value.get("timeout") or 300)

    async def wait_qr_login(self, timeout: int) -> None:
        lp = self._auth.get("lp")
        if not lp:
            raise CloudError("wrong login step")
        res = await self._once(
            "GET", lp, timeout=aiohttp.ClientTimeout(total=timeout + 10)
        )
        account = _read_login(res.body)
        if not account.get("userId") or not account.get("passToken"):
            raise CloudError("QR login was not confirmed")
        await self.login_with_token(str(account["userId"]), account["passToken"])

    # --- API --------------------------------------------------------------

    async def request(self, region: str, path: str, params: dict[str, Any]) -> Any:
        snonce, values = encode_values("POST", path, json.dumps(params), self._ssecurity)
        res = await self._once("POST", base_url(region) + path, body=values, cookies=self._cookies)
        if res.status != 200:
            raise CloudError(f"HTTP {res.status}")
        return decode_response(res.body.decode(), snonce)

    async def get_devices(self, region: str) -> list[CloudDevice]:
        found: dict[str, dict[str, Any]] = {}
        start = ""
        for _ in range(100):
            res = await self.request(
                region, "/v2/home/device_list_page", {"start_did": start, "limit": 200}
            ) or {}
            for d in res.get("list") or []:
                if d and d.get("did"):
                    found[d["did"]] = d
            nxt = res.get("next_start_did") or ""
            if not res.get("has_more") or not nxt or nxt == start:
                break
            start = nxt
        # Never log the list itself: it contains the device tokens.
        _LOGGER.debug("%d devices in region %s", len(found), region)
        return [
            CloudDevice(
                did=str(d["did"]),
                name=str(d.get("name") or ""),
                model=str(d.get("model") or ""),
                mac=str(d.get("mac") or ""),
                token=str(d.get("token") or ""),
                region=region,
                ip=str(d.get("localip") or ""),
            )
            for d in found.values()
        ]

    async def find_kettles(self) -> list[CloudDevice]:
        """Kettles in every region; most accounts use only one."""
        results = await asyncio.gather(
            *(self.get_devices(r) for r in REGIONS), return_exceptions=True
        )
        kettles: dict[str, CloudDevice] = {}
        errors = 0
        for region, res in zip(REGIONS, results):
            if isinstance(res, BaseException):
                errors += 1
                _LOGGER.debug("Device list for region %s failed: %s", region, res)
                continue
            for d in res:
                if is_kettle(d.model):
                    kettles.setdefault(d.did, d)
        if errors == len(REGIONS):
            raise CloudError("could not read the device list")
        return list(kettles.values())
