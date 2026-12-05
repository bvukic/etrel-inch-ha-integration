# Project log

A short diary of the project, newest entry last.

## 5 December 2026: research and set-up

- Searched for existing Home Assistant integrations for Etrel INCH chargers. There is no official one and none in the Home Assistant Marketplace. One community integration, keethus/ha-etrel-inch, reads the charger and sets the current, but it does not read the household energy meter or the second connector of a Duo charger, and it has no tests. So we build our own.
- Read two INCH Pro chargers read-only over Modbus. Both run software 7.1.1 and answer with unit ID 1 on ports 502 and 503. The primary charger reports the Etrel Load Guard meter on port 503. Its total agreed with an independent grid meter within about 3 percent.
- Found that the lifetime energy register 48 on the secondary charger reads about seven times more than on the primary. This looks wrong and needs investigating.
- Browsed the charger's web interface read-only and wrote the charger set-up guide, docs/charger-setup.md.
- Created this repository. Etrel's own scripts, register sheet and firmware are kept in the git-ignored folder `reference`, because they are Etrel's property.
- Agreed: a generic integration for INCH Pro and INCH Duo with automatic detection, an optional household energy meter, a typed client library under a Home Assistant layer, and tests in a mirrored folder layout.
- The charger offered only Slovenian in its language menu. The English menu names in the set-up guide come from the web interface's own translation file, so no charger setting had to change.

## 5 December 2026: milestone 1, set-up

- At the user's request, the garage charger's maximum building current was set to 15 A per phase, which keeps the building under 11 kW, and the charger was restarted. The outside charger showed the same 15 A straight away, so the cluster master shares the building limits with the other chargers.
- The outside charger's own meter reports a steady 11.4 A on L3 with no car connected, which the house meter proves is not there. Its lifetime energy counter is therefore far too high. Lesson for the integration: a charger's meter can be wrong, so diagnostics should make such mismatches visible.
- Added the project scaffolding: pyproject.toml with Ruff, strict mypy and pytest settings, requirements_dev.txt, a VS Code Dev Container on Python 3.14, and the scripts setup, lint, test and develop.
- Added the read-only register dump tool, tools/dump_registers.py, with tests that use a fake reader.
- Recorded both chargers as test fixtures, with the serial numbers replaced by zeros: inch_pro_master_load_guard.json and inch_pro_member_phantom_l3.json.
- Checked in a Python 3.14 container: formatting, linting and strict type checking pass, and all 18 tests pass.
- The developer guide is docs/development.md.

## 5 December 2026: milestone 2, client library

- The user decided that each charger is adopted into Home Assistant on its own, so a user can leave out a charger. In our house, the outside charger will not be adopted into the production Home Assistant, because its meter shows a ghost current on L3 that would corrupt the energy data. This requirement is in the development plan for milestone 3.
- Wrote the client library in custom_components/etrel/etrel_modbus: transport, register map, codec, typed models, decoder and the EtrelClient service class. The developer guide explains each part in Java terms.
- The library detects INCH and INCH Duo from the connector count, reads every connector, and checks whether port 503 answers and whether the charger has a building meter.
- If a charger rejects the newer registers 48 to 53, the library falls back to the shorter register range from Etrel's 2023 list, and the lifetime meter and charging mode are then reported as unknown.
- The model flags current without a connected car, which is exactly the outside charger's fault.
- Wrote 73 new tests. They run against the two recorded chargers and against a fake Modbus server. All 91 tests pass, formatting, linting and strict type checking pass, and the library has nearly full test coverage.
