# Full-battery inverter-cap mode

With an export limit and a full battery, measured solar surplus can be zero
even when the panels could supply more. This option lets SEM turn on
surplus-managed loads using the available inverter AC capacity.

## Setup

In **Configuration → All settings → Battery intelligence**, set **Inverter
AC output limit** to the continuous output in watts for the inverter that
supplies these loads. Enable **Use inverter capacity when the battery is
full** and press **Apply**. The switch defaults to off. Under **Battery
zones**, the existing **Auto-start SoC** sets the return point.

## When loads can run

| Battery reading (Auto-start set to 95%) | Source for surplus-managed loads |
| --- | --- |
| Rising through 95–99% | Measured excess solar |
| Reaches 100% | Inverter AC capacity, even with zero measured surplus |
| Falls to 99–96% | Inverter AC capacity |
| Falls to 95% or lower | Measured excess solar until the next 100% reading |

After a restart in the band, SEM waits for a fresh 100% reading. With
Auto-start set to 100%, the loads always use measured excess solar.
The configured battery reserve remains a lower bound. Buffer SoC keeps
its existing role in SEM. The switch works independently of charge
scheduling, charge pacing, adaptive forecasts and the curtailment probe.

SEM reserves capacity for other household demand, EV draw or commitments,
export and the regulation margin. The remaining watts are shared across
managed loads. A new start reserves the device rating. For a running
switch or climate load, a direct power report can release that reservation
when its thermostat is idle. SEM accepts a new report after start, or the
current reading after 60 seconds for meters that report only changes.
Missing readings retain the rated reservation. Daily minimum runtime does
not end inverter-cap mode. Daily maximums, minimum run/pause times,
dependencies, manual overrides and peak shedding still apply.

This is a software limit. Unmanaged demand, a thermostat starting again
or delayed readings can briefly push demand above it. The grid may supply
a shortfall if PV and battery discharge cannot meet demand.
