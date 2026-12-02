"""Full-charge inverter capacity uses the normal priority walk and actuator."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from custom_components.solar_energy_management.coordinator import reason_codes as RC
from custom_components.solar_energy_management.coordinator.inverter_load_cap import inverter_total_load_w
from custom_components.solar_energy_management.coordinator.surplus_controller import SurplusController
from custom_components.solar_energy_management.devices.base import DeviceControlMode, SwitchDevice
from custom_components.solar_energy_management.tests.test_1062_hot_water_fields import _Hass


def switch(controller, name, watts, **options):
    entity = f"switch.{name}"
    controller.hass.set(entity, "off")
    load = SwitchDevice(controller.hass, name, name, watts, entity_id=entity,
                        priority=len(controller._devices) + 1, min_off_time=0, **options)
    load.control_mode = DeviceControlMode.SURPLUS
    controller.register_device(load)
    return load


async def tick(sc, soc, solar=0, *, house=2000, **options):
    args = dict(inverter_cap_w=12000, inverter_auto_start_soc=95, battery_reserve_soc=30,
                battery_buffer_soc=80, solar_w=solar, inverter_total_w=house + sum(
                    d.get_current_consumption() for d in sc.get_devices_sorted() if d.is_active))
    return await sc.update(solar, battery_soc=soc, **(args | options))


@pytest.mark.asyncio
async def test_full_charge_latch_and_return_to_measured_solar():
    sc = SurplusController(_Hass())
    geyser = switch(sc, "geyser", 3000, min_on_time=0, battery_eligible_overnight=True)
    pump = switch(sc, "pump", 1000, min_on_time=0)
    for soc in (95, 99.9):
        await tick(sc, soc)
        assert not (pump.is_active or geyser.is_active)
    result = await tick(sc, 100)
    assert pump.is_active and geyser.is_active
    assert sc.load_intent("geyser")["source"] == "inverter_cap"
    assert result.unallocated_w == result.total_surplus_w == 0
    await tick(sc, 96, battery_buffer_soc=99)
    assert pump.is_active and geyser.is_active
    await tick(sc, 95, solar=1500, reclaim_w=5000, battery_assist_budget_w=9000)
    assert pump.is_active and not geyser.is_active
    await tick(sc, 99.9)
    assert not (pump.is_active or geyser.is_active)
    await tick(sc, 100)
    assert pump.is_active and geyser.is_active


@pytest.mark.asyncio
async def test_thermostat_needs_a_new_meter_reading_before_spending_its_reservation():
    sc = SurplusController(_Hass())
    heater = switch(sc, "heater", 6000, min_on_time=1800, power_entity_id="sensor.heater")
    pump = switch(sc, "pump", 3000, min_on_time=0)
    sc.hass.set("sensor.heater", 0, unit_of_measurement="kW")
    await tick(sc, 100, house=4000)
    assert heater.is_active and not pump.is_active
    await tick(sc, 99, house=4000)
    assert not pump.is_active
    sc.hass.states.get("sensor.heater").last_reported = datetime.now(timezone.utc)
    await tick(sc, 99, house=4000)
    assert heater.is_active and pump.is_active
    sc.hass.set("sensor.heater", 6, unit_of_measurement="kW")
    await tick(sc, 99, house=4000)
    assert heater.is_active and not pump.is_active
    assert sc.load_intent("pump")["code"] == RC.LOAD_CAPACITY_SHORT


@pytest.mark.asyncio
async def test_hold_unreleased_watts_until_a_later_cycle():
    sc = SurplusController(_Hass())
    high = switch(sc, "high", 6000, min_on_time=0)
    low = switch(sc, "low", 6000, min_on_time=1800)
    await tick(sc, 100, load_overrides={"high": {"action": "skip"}})
    assert low.is_active and not high.is_active
    await tick(sc, 98)
    assert low.is_active and not high.is_active
    low._last_activated = low._status.last_activated = datetime.now() - timedelta(hours=1)
    await tick(sc, 98)
    assert not low.is_active and not high.is_active
    await tick(sc, 98)
    assert high.is_active and not low.is_active


@pytest.mark.asyncio
async def test_disabled_observer_unreadable_and_no_band():
    sc = SurplusController(_Hass())
    d = switch(sc, "pump", 2000, min_on_time=0)
    await tick(sc, 100, inverter_cap_w=None)
    assert not d.is_active
    await tick(sc, 100, observer=True)
    assert sc.load_intent("pump")["on"] and not d.is_active
    await tick(sc, 99, inverter_total_w=None)
    await tick(sc, 99)
    assert not d.is_active
    await tick(sc, 100, inverter_auto_start_soc=100)
    assert not d.is_active
    await tick(sc, 100, solar=3000, inverter_auto_start_soc=100)
    assert d.is_active and sc.load_intent("pump")["source"] == "solar"


@pytest.mark.asyncio
async def test_paused_high_priority_load_leaves_watts_for_a_ready_load():
    sc = SurplusController(_Hass())
    high = switch(sc, "high", 6000, min_on_time=0)
    ready = switch(sc, "ready", 6000, min_on_time=0)
    high._external_off_until = datetime.now() + timedelta(minutes=30)
    await tick(sc, 100)
    assert not high.is_active and ready.is_active
    assert sc.load_intent("high")["code"] == RC.LOAD_OVERRIDE_STOP


def test_ac_output_reserves_ev_commitments_and_export():
    p = SimpleNamespace(home_consumption_power=5000, ev_power=1000, grid_export_power=500)
    assert inverter_total_load_w(p, 2000) == 7500
    assert inverter_total_load_w(p, 500) == 6500
    for bad in (None, float("nan"), -1):
        assert inverter_total_load_w(p, bad) is None
    p.battery_soc_unavailable = True
    assert inverter_total_load_w(p) is None
