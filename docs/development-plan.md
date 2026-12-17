# Development plan

Agreed on 5 December 2026.

## Goals

- A generic Home Assistant integration for Etrel INCH, INCH Pro and INCH Duo chargers, over local Modbus TCP.
- The charger model is detected from the number of connectors, and the user can override it.
- The household energy meter is optional: found automatically, chosen by the user, or switched off.
- Meter phases can be mapped to installation phases and renamed, because meters in one house often disagree about phase names.
- Control of the charger is possible but switched off by default.
- It works together with other meters in Home Assistant, such as a solar inverter, by letting the user pick their sensors.
- The user chooses which chargers to adopt. Each charger is added on its own, by its address, so a charger with unreliable readings can simply be left out. Adding the cluster master never adds the other chargers automatically. A charger that was added can be disabled or removed later without affecting the others.

## Architecture

There are two layers. The bottom layer knows Modbus and Etrel but nothing about Home Assistant. The top layer knows Home Assistant but no register addresses.

### Layer 1: the client library

It lives in `custom_components/etrel/etrel_modbus/`, with no Home Assistant imports, so it could later become its own PyPI package.

- `models.py`: frozen dataclasses and enums, like Java records and enums. Connector status, phase values, charger identity, connector state, meter reading, and one complete snapshot per poll.
- `registers.py`: the register map as typed constants. The second connector of a Duo is offset by 100.
- `codec.py`: conversion between raw 16-bit registers and floats, 64-bit integers and strings.
- `client.py`: `EtrelClient`, the service class. One connection to port 502 for the connectors and one to port 503 for the meter and cluster. Writes check their limits: never below 6 A, never above the installer maximum.
- `errors.py`: the exception classes.

### Layer 2: the Home Assistant integration

- Config flow: enter the address. The flow reads the serial number, finds the connectors and checks for a meter on port 503. Options: poll interval, control on or off, phase mapping, and optional external grid and solar sensors.
- Coordinator: polls the charger and hands one typed snapshot to all entities.
- Devices: one per charger, one per connector, and one for the meter when present.
- Sensors: status, currents, voltages, power, session energy, lifetime energy, charging mode, and the meter's grid power, signed and as separate import and export values. Phase currents get a sign from their phase's power.
- Control entities, only when control is on: the car's current limit, release, pause, stop, and the cluster current limit per phase through the cluster limit registers.
- Diagnostics: a downloadable dump of the raw registers with the serial number hidden.
- English and Slovenian translations.

### Outside the integration

- A solar-surplus blueprint, shipped in this repository, that sets each car's current from grid and solar sensors the user picks.
- Tariff-specific logic, such as Slovenian agreed power per time block, belongs in the user's own Home Assistant configuration.

## Test strategy

- Tests mirror the code folders, like a Maven project.
- The library is tested with register recordings from real chargers and with fake readers, without a network.
- The Home Assistant layer is tested with pytest-homeassistant-custom-component.
- Writes to real chargers happen only with the owner's go-ahead, while someone is present.
- Continuous integration on GitHub: hassfest, HACS validation, Ruff, mypy and pytest. Dependabot proposes updates of the development tools once a week.

## Milestones

1. Set-up: repository, Dev Container, tooling, project log and register recordings. Done on 5 December 2026.
2. Client library: models, codec and client, read-only, with tests. Done on 5 December 2026.
3. Home Assistant integration, read-only: config flow, coordinator, sensors, meter device, diagnostics and translations. Code done and tested against both real chargers on 5 December 2026, and installed on the production Home Assistant with the garage charger only the same day.
4. Control: car current, release, pause, stop and the cluster current limit, switched off by default. Code and simulated tests done on 5 December 2026. Tested on the garage charger on 6 December 2026: the current limit, release, pause and stop work, and a pause cannot be resumed over Modbus. Version 0.2.1 renamed the "household limit" to the cluster current limit, which is what Etrel's registers really set. Firmware 7.1.1 accepts whole values from 6 A up. Nothing resumes a pause, not even a later departure time, so Pause is disabled by default since 0.2.2. Every session starts with about 45 seconds of measuring the car, when no limit applies; this is the likely cause of one overload after a quick replug. Still open: whether the charger's overload protection treats solar export as extra room.
5. Solar surplus: external sensor options and the blueprint, tested on a sunny day. Waiting until March 2027, or an earlier sunny day when the solar panels are free of snow, because the blueprint can only be tested with real solar export.
6. Publishing: README, HACS checks, first GitHub release, then a request to join the Marketplace default list. Done: the first public release was 0.2.2 on 6 December 2026, and HACS accepted the integration into its default list on 14 December 2026.
7. Community, then Etrel: after publishing, collect what other users need. Only then write to Etrel, with those requirements, about a resume command and the measuring phase at the start of a session. Until then the charger stays on firmware 7.1.1, the tested version.
