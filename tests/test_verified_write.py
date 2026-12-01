"""Control writes are confirmed by reading the value back from the unit."""

import asyncio
from collections.abc import Iterable
from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError
from pysamsungnasa.protocol.enum import DataType, InOperationMode, InOperationPower
from pysamsungnasa.protocol.factory.messages.indoor import (
    DhwTargetTemperature,
    InOperationModeMessage,
    InOperationPowerMessage,
)
from pysamsungnasa.protocol.factory.types import BaseMessage

from custom_components.samsungehs import helpers
from custom_components.samsungehs.helpers import async_write_verified


class FakeDevice:
    """A device whose read-backs follow a script per message."""

    def __init__(self, reads: dict[type[BaseMessage], Iterable[Any]]) -> None:
        """Script the values each message reads back as, in order."""
        self._reads = {message: iter(values) for message, values in reads.items()}
        self.read_calls: list[tuple[type[BaseMessage], bool]] = []
        self.read_delay = 0.0
        self.write_attribute = AsyncMock()
        self.write_attributes = AsyncMock()

    async def get_attribute(
        self, attribute: type[BaseMessage], *, requires_read: bool = False
    ) -> BaseMessage:
        """Return the next scripted read-back, or raise it."""
        self.read_calls.append((attribute, requires_read))
        await asyncio.sleep(self.read_delay)
        value = next(self._reads[attribute])
        if isinstance(value, Exception):
            raise value
        return attribute(value=value)


@pytest.fixture(autouse=True)
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the settle delay between read-backs."""
    monkeypatch.setattr(helpers, "WRITE_VERIFY_DELAY", 0)


async def test_confirmed_on_first_read() -> None:
    """A value the unit reports straight away needs one send and one read."""
    device = FakeDevice({DhwTargetTemperature: [62.5]})
    await async_write_verified(device, {DhwTargetTemperature: 62.5})
    device.write_attribute.assert_awaited_once_with(
        DhwTargetTemperature, 62.5, mode=DataType.REQUEST
    )
    assert device.read_calls == [(DhwTargetTemperature, True)]


async def test_applied_late() -> None:
    """A unit that applies after a second is confirmed without resending."""
    device = FakeDevice(
        {InOperationPowerMessage: [InOperationPower.OFF, InOperationPower.ON_STATE_1]}
    )
    await async_write_verified(
        device, {InOperationPowerMessage: InOperationPower.ON_STATE_1}
    )
    assert device.write_attribute.await_count == 1


async def test_resent_when_not_applied() -> None:
    """A write the unit ignored is sent once more."""
    device = FakeDevice(
        {
            InOperationPowerMessage: [InOperationPower.OFF] * 3
            + [InOperationPower.ON_STATE_1]
        }
    )
    await async_write_verified(
        device, {InOperationPowerMessage: InOperationPower.ON_STATE_1}
    )
    assert device.write_attribute.await_count == 2


async def test_raises_when_never_applied() -> None:
    """A write the unit keeps ignoring is reported as a failure."""
    device = FakeDevice({InOperationPowerMessage: [InOperationPower.OFF] * 10})
    with pytest.raises(HomeAssistantError):
        await async_write_verified(
            device, {InOperationPowerMessage: InOperationPower.ON_STATE_1}
        )
    assert device.write_attribute.await_count == 2


async def test_any_on_state_confirms_power_on() -> None:
    """The unit may report a different "on" state than the one written."""
    device = FakeDevice({InOperationPowerMessage: [InOperationPower.ON_STATE_2]})
    await async_write_verified(
        device, {InOperationPowerMessage: InOperationPower.ON_STATE_1}
    )
    assert device.write_attribute.await_count == 1


async def test_temperature_within_tolerance() -> None:
    """Temperatures match within a small tolerance."""
    device = FakeDevice({DhwTargetTemperature: [51.0]})
    await async_write_verified(device, {DhwTargetTemperature: 50.98})
    assert device.write_attribute.await_count == 1


async def test_unreadable_value_is_not_a_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """If the unit never answers the read-back, the write is not reported as failed."""
    device = FakeDevice({DhwTargetTemperature: [TimeoutError()] * 10})
    await async_write_verified(device, {DhwTargetTemperature: 62.5})
    assert device.write_attribute.await_count == 1
    assert "could not be confirmed" in caplog.text


async def test_several_values_in_one_packet() -> None:
    """Several values go out in one packet and are all checked."""
    device = FakeDevice(
        {
            InOperationModeMessage: [InOperationMode.HEAT],
            InOperationPowerMessage: [InOperationPower.ON_STATE_1],
        }
    )
    values = {
        InOperationModeMessage: InOperationMode.HEAT,
        InOperationPowerMessage: InOperationPower.ON_STATE_1,
    }
    await async_write_verified(device, values)
    device.write_attributes.assert_awaited_once_with(values, mode=DataType.REQUEST)
    device.write_attribute.assert_not_awaited()
    assert {call[0] for call in device.read_calls} == set(values)


async def test_slow_read_back_is_waited_for(caplog: pytest.LogCaptureFixture) -> None:
    """A read-back queued behind polling is waited for; the library sets the limit."""
    device = FakeDevice({DhwTargetTemperature: [62.5]})
    device.read_delay = 3.2  # longer than the old 3 s read timeout
    await async_write_verified(device, {DhwTargetTemperature: 62.5})
    assert device.read_calls == [(DhwTargetTemperature, True)]
    assert device.write_attribute.await_count == 1
    assert "could not be confirmed" not in caplog.text
