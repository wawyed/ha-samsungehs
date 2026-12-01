"""Samsung EHS helper functions."""

import asyncio
from collections.abc import Mapping
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from pysamsungnasa.device import NasaDevice
from pysamsungnasa.protocol.enum import (
    DataType,
    DhwReferenceTemp,
    InOperationMode,
    InOperationPower,
    InUseThermostat,
    SamsungEnum,
)
from pysamsungnasa.protocol.factory.messages.indoor import (
    DhwReferenceTemperatureMessage,
    InFsv2091UseThermostat1,
    InFsv2092UseThermostat2,
    InOperationModeMessage,
    InOperationPowerMessage,
    InTargetTemperature,
    InWaterLawOffsetTemperature,
    InWaterOutletTargetTemperature,
)
from pysamsungnasa.protocol.factory.types import BaseMessage

from .const import (
    LOGGER,
    WRITE_ATTEMPTS,
    WRITE_VERIFY_DELAY,
    WRITE_VERIFY_READ_TIMEOUT,
    WRITE_VERIFY_READS,
    WRITE_VERIFY_TOLERANCE,
)


def get_temperature_control_mode(device: NasaDevice) -> str | None:
    """
    Return the temperature control mode of the device.

    Modes: target water temperature, target room temperature, water law offset.
    """
    thermostat_settings = [
        device.attributes.get(message.MESSAGE_ID)
        for message in (InFsv2091UseThermostat1, InFsv2092UseThermostat2)
    ]
    operation = device.attributes.get(InOperationModeMessage.MESSAGE_ID)
    reference = device.attributes.get(DhwReferenceTemperatureMessage.MESSAGE_ID)

    if any(setting is None or setting.VALUE is None for setting in thermostat_settings):
        return None

    if any(
        setting.VALUE is not InUseThermostat.NOT_USED for setting in thermostat_settings
    ) or (operation is not None and operation.VALUE == InOperationMode.AUTO):
        return "water_law_offset"

    if operation is None or operation.VALUE not in (
        InOperationMode.HEAT,
        InOperationMode.COOL,
    ):
        return None

    if reference is None:
        return None

    return {
        DhwReferenceTemp.ROOM: "target_room_temperature",
        DhwReferenceTemp.WATER_OUT: "target_water_temperature",
    }.get(reference.VALUE)


async def async_set_space_heating_target_temperature(
    device: NasaDevice, temperature: float
) -> None:
    """Set the space heating target using the configured temperature control."""
    if get_temperature_control_mode(device) == "target_water_temperature":
        await async_write_verified(
            device, {InWaterOutletTargetTemperature: temperature}
        )
    elif get_temperature_control_mode(device) == "water_law_offset":
        await async_write_verified(device, {InWaterLawOffsetTemperature: temperature})
    elif get_temperature_control_mode(device) == "target_room_temperature":
        await async_write_verified(device, {InTargetTemperature: temperature})
    else:
        return


def get_dict_value(
    message: BaseMessage,
    key: str,
    default: Any = None,
) -> Any:
    """Get a value from a message attribute that is a dictionary."""
    if message.VALUE is None:
        return default
    value = message.VALUE
    if not isinstance(value, dict):
        return value
    return value.get(key, default)


def convert_enum_to_select_options(enum_class: type[SamsungEnum]) -> list[str]:
    """Convert a SamsungEnum class to a list of select options."""
    return [member.name.replace("_", " ").lower() for member in enum_class]


def _value_applied(message: type[BaseMessage], expected: Any, reported: Any) -> bool:
    """Return True when the unit reports the written value."""
    if message is InOperationPowerMessage:
        # The unit may report a different "on" state than the one written.
        return (reported == InOperationPower.OFF) == (expected == InOperationPower.OFF)
    numeric = (int, float)
    if (
        isinstance(expected, numeric)
        and isinstance(reported, numeric)
        and not isinstance(expected, bool)
        and not isinstance(reported, bool)
    ):
        return abs(float(reported) - float(expected)) <= WRITE_VERIFY_TOLERANCE
    return reported == expected


async def _async_read_back(
    device: NasaDevice, values: Mapping[type[BaseMessage], Any]
) -> bool | None:
    """Read every written message back: True if all applied, None if unreadable."""
    for message, expected in values.items():
        try:
            reported = await asyncio.wait_for(
                device.get_attribute(message, requires_read=True),
                timeout=WRITE_VERIFY_READ_TIMEOUT,
            )
        except TimeoutError:
            return None
        if not _value_applied(message, expected, reported.VALUE):
            return False
    return True


async def async_write_verified(
    device: NasaDevice, values: Mapping[type[BaseMessage], Any]
) -> None:
    """
    Send values as one NASA request and confirm the unit applied them.

    An ACK only proves the packet arrived. The values are read back, allowing
    the unit a moment to apply them, and sent once more if it did not. A write
    the unit keeps ignoring raises HomeAssistantError; a read-back the unit
    never answers is logged and not treated as a failure.
    """
    unreadable = False
    for _attempt in range(WRITE_ATTEMPTS):
        if len(values) == 1:
            ((message, value),) = values.items()
            await device.write_attribute(message, value, mode=DataType.REQUEST)
        else:
            await device.write_attributes(dict(values), mode=DataType.REQUEST)
        for _read in range(WRITE_VERIFY_READS):
            await asyncio.sleep(WRITE_VERIFY_DELAY)
            applied = await _async_read_back(device, values)
            if applied:
                return
            if applied is None:
                unreadable = True
                break
        if unreadable:
            break
    names = ", ".join(message.__name__ for message in values)
    if unreadable:
        LOGGER.warning("Write of %s could not be confirmed: no read-back", names)
        return
    msg = f"The heat pump did not apply {names} after {WRITE_ATTEMPTS} attempts"
    raise HomeAssistantError(msg)
