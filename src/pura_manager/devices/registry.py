from typing import TYPE_CHECKING

from pura_manager.devices.shanling_m0_pura import ShanlingM0Pura

if TYPE_CHECKING:
    from pura_manager.devices.device import Device

DEVICES: tuple[type[Device], ...] = (ShanlingM0Pura,)


def known_models() -> list[str]:
    return [device.model for device in DEVICES]


def find_device(model: str) -> type[Device] | None:
    return next((device for device in DEVICES if device.model == model), None)


def device_for(model: str) -> Device:
    """Return the device of ``model``, which config validation has checked."""
    device = find_device(model)
    if device is None:
        message = f"unknown device model {model}"
        raise LookupError(message)
    return device()
