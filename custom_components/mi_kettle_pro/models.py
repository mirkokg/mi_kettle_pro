"""Kettle models, the Bluetooth protocol family each one speaks, and how to recognise them.

Three protocol families (see doc/models.md):

* ``legacy`` - Mi Kettle (yunmi.kettle.v1-v7): legacy Mi login (RC4 with the product
  ID), status on AA02, one keep-warm temperature.
* ``pro`` - Mi Smart Kettle Pro gen 1 (v9-v12): Standard Auth login, AA01-AA05
  data service with five presets.
* ``spec`` - Mi Smart Kettle Pro gen 2 (v13-v16): Standard Auth login, MIoT spec
  properties over the FE95 service.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

FAMILY_LEGACY: Final = "legacy"
FAMILY_PRO: Final = "pro"
FAMILY_SPEC: Final = "spec"

# The model every entry created before 0.9.0 is (the only family supported then).
DEFAULT_MODEL: Final = "yunmi.kettle.v12"


@dataclass(frozen=True)
class KettleModel:
    model: str
    family: str
    product_id: int
    name: str
    # Bluetooth name in advertisements, where known.
    adv_name: str | None = None


_MODELS: Final = (
    # All v1-v7 advertise as "MiKettle" (confirmed in the decrypted OTA firmware
    # of every model: an AD type 0x09 "MiKettle", v6/v7 Viomi included). The name
    # is shared, so it only marks the family; the FE95 product ID below tells the
    # models apart. Product IDs are from the MiBeacon template in that firmware.
    # v4 is the only gap: no firmware image exists and its product ID is unknown.
    KettleModel("yunmi.kettle.v1", FAMILY_LEGACY, 131, "Mi Kettle", "MiKettle"),
    KettleModel("yunmi.kettle.v2", FAMILY_LEGACY, 275, "Mi Kettle", "MiKettle"),
    KettleModel("yunmi.kettle.v3", FAMILY_LEGACY, 395, "Mi Kettle", "MiKettle"),
    KettleModel("yunmi.kettle.v5", FAMILY_LEGACY, 738, "Mi Kettle", "MiKettle"),
    KettleModel("yunmi.kettle.v6", FAMILY_LEGACY, 887, "Viomi Kettle", "MiKettle"),
    KettleModel("yunmi.kettle.v7", FAMILY_LEGACY, 1116, "Viomi Kettle", "MiKettle"),
    KettleModel("yunmi.kettle.v9", FAMILY_PRO, 1497, "Mi Smart Kettle Pro", "MiKetv9"),
    KettleModel("yunmi.kettle.v10", FAMILY_PRO, 2526, "Mi Smart Kettle Pro", "MiKetv10"),
    KettleModel("yunmi.kettle.v11", FAMILY_PRO, 2527, "Mi Smart Kettle Pro", "MiKetv11"),
    KettleModel("yunmi.kettle.v12", FAMILY_PRO, 2528, "Mi Smart Kettle Pro", "MiKetv12"),
    KettleModel("yunmi.kettle.v13", FAMILY_SPEC, 6153, "Mi Smart Kettle Pro", "MiKetv13"),
    KettleModel("yunmi.kettle.v14", FAMILY_SPEC, 6735, "Mi Smart Kettle Pro", "MiKetv13"),
    KettleModel("yunmi.kettle.v15", FAMILY_SPEC, 6736, "Mi Smart Kettle Pro", "MiKetv13"),
    KettleModel("yunmi.kettle.v16", FAMILY_SPEC, 6737, "Mi Smart Kettle Pro", "MiKetv13"),
)

MODELS: Final[dict[str, KettleModel]] = {m.model: m for m in _MODELS}
_BY_PRODUCT_ID: Final = {m.product_id: m for m in _MODELS}

SUPPORTED_MODELS: Final = tuple(MODELS)
# Names whose advertisement alone identifies a supported kettle family.
KETTLE_NAMES: Final = frozenset(m.adv_name for m in _MODELS if m.adv_name)

MIBEACON_UUID: Final = "0000fe95-0000-1000-8000-00805f9b34fb"


def get_model(model: str | None) -> KettleModel:
    """The model's description; entries without a model are v9-v12 kettles."""
    return MODELS.get(model or DEFAULT_MODEL) or MODELS[DEFAULT_MODEL]


def is_supported(model: str) -> bool:
    return model in MODELS


def model_from_product_id(product_id: int | None) -> KettleModel | None:
    return _BY_PRODUCT_ID.get(product_id) if product_id is not None else None


def product_id_from_service_data(service_data: dict[str, bytes]) -> int | None:
    """The product ID from a MiBeacon (FE95) advertisement: bytes 2-3, little endian."""
    data = service_data.get(MIBEACON_UUID)
    if not data or len(data) < 4:
        return None
    return int.from_bytes(data[2:4], "little")


def model_from_advertisement(name: str | None, service_data: dict[str, bytes]) -> KettleModel | None:
    """Recognise a supported kettle from its advertisement.

    The MiBeacon product ID is exact. The name is a fallback: v13-v16 all advertise
    MiKetv13, so a name alone only tells the family.
    """
    found = model_from_product_id(product_id_from_service_data(service_data))
    if found:
        return found
    if name:
        matches = [m for m in _MODELS if m.adv_name == name]
        if len(matches) == 1:
            return matches[0]
        # A shared name (MiKettle on v1-v5, MiKetv13 on v13-v16) can't pick the
        # exact model; only the product ID can. For spec kettles the login is the
        # same across the family, so the first is a safe stand-in. For legacy the
        # login needs the exact product ID, so a name alone must not guess.
        if matches and matches[0].family != FAMILY_LEGACY:
            return matches[0]
    return None
