# Developing the integration

## Opening the project

1. Start Docker Desktop.
2. Open this folder in VS Code.
3. VS Code offers "Reopen in Container". Accept it. Or open the command palette and run "Dev Containers: Reopen in Container".
4. The first start takes a few minutes. It downloads a Python 3.14 image and installs the tools from requirements_dev.txt, including a test copy of Home Assistant.

Inside the container, the Python, Pylance, mypy and Ruff extensions are installed and set up. Files are formatted when you save them.

## Everyday commands

Run these in the VS Code terminal inside the container.

- `scripts/lint` formats the code, fixes simple lint problems and runs the mypy type checker in strict mode.
- `scripts/test` runs all tests with a coverage report. Extra arguments go to pytest, for example `scripts/test -k anonymizer`.
- `scripts/develop` starts a local Home Assistant on port 8123 with this integration loaded. It loads the integration, so you can add a charger in the browser. Its configuration lives in the git-ignored `config` folder.

The VS Code Testing panel also finds the tests, so you can run or debug a single test with a click.

## Checks on GitHub

Two workflows in `.github/workflows` run on GitHub's own computers, on every push to main and on every pull request. For a public repository they are free.

- `validate.yml` checks the rules of Home Assistant and HACS. It also runs once a day.
- `test.yml` runs the same checks as `scripts/lint` and `scripts/test`: Ruff, mypy and all tests. It only checks and never changes a file, so run `scripts/lint` before you push.

## Updates of the development tools

Dependabot is GitHub's built-in counterpart of Renovate. `.github/dependabot.yml` sets it up. Every Monday it looks for newer versions of the tools in requirements_dev.txt and of the actions in the workflows, and opens a pull request for what it finds. Nothing is merged automatically.

- Merge a pull request from Dependabot only when all checks on it are green.
- Ruff and mypy come together in one pull request.
- pytest-cov is left out on purpose, because pytest-homeassistant-custom-component needs one exact version of it. When an update of that package fails because of pytest-cov, change both versions by hand.
- An update of pytest-homeassistant-custom-component also changes the Home Assistant version the tests use. Update the comment in requirements_dev.txt and the section Versions below.

## Folder layout

- `custom_components/etrel/` holds the integration. Its subfolder `etrel_modbus/` is the client library that talks to the chargers. The files next to it are the Home Assistant part.
- `tools/` holds developer tools that are not part of the integration. Today that is `dump_registers.py`.
- `tests/` mirrors the code folders, like `src/test/java` mirrors `src/main/java` in a Maven project. `tests/tools/` tests `tools/`, `tests/etrel_modbus/` tests the client library, and the `test_*.py` files directly in `tests/` test the Home Assistant part.
- `tests/fixtures/registers/` holds raw register recordings from real chargers, used as test data.
- `docs/` holds the user and developer documentation.
- `reference/` holds Etrel's own scripts, register sheet and firmware. Git ignores it, and it must never be published.

## Recording a charger

The dump tool reads every documented register block, read-only, and saves the raw values as JSON. The serial number is replaced with zeros unless you pass `--keep-serial`. The charger's address is never written to the file.

```bash
python -m tools.dump_registers 192.0.2.10 --note "INCH Pro, cluster master" --output tests/fixtures/registers/my_charger.json
```

The tool uses only Modbus function code 4, "read input registers", so it cannot change anything on the charger.

### How the tool is built, in Java terms

- `RegisterReader` is a `typing.Protocol`, which plays the role of a Java interface.
- `ModbusTcpReader` implements it with a plain socket. Tests use a `FakeReader` instead, like a Mockito mock.
- `RegisterBlock`, `BlockResult` and `RegisterDump` are frozen dataclasses, comparable to Java records.
- `RegisterDumper` is the service class. It gets its reader through the constructor, which is dependency injection without a framework.
- `SerialAnonymizer` is a small helper class with one job.

## The client library, in Java terms

The folder `custom_components/etrel/etrel_modbus/` has no Home Assistant imports, so it could later become its own package on PyPI. It is built in layers, from the bottom up.

- `transport.py` sends Modbus requests. `ModbusTransport` is a `typing.Protocol`, the Java interface. `ModbusTcpTransport` implements it with asyncio streams and keeps one connection open per port. If a kept-open connection has died, for example after a charger restart, it reconnects once. We wrote it ourselves instead of using pymodbus, because we need only one or two Modbus functions and pymodbus changes its API between versions.
- `registers.py` is the register map. Each `IntEnum` is a named list of addresses, like a Java enum with an int field. `RegisterBlock` describes one read request.
- `codec.py` turns raw 16-bit registers into numbers and text. `RegisterCodec` is a utility class with static methods. `RegisterWindow` is the answer to one block read, addressed with the charger's own register numbers.
- `models.py` holds the results. The enums are Java enums. The frozen dataclasses, such as `ConnectorState` and `LoadGuardReading`, are Java records. `PhaseMapping` reorders phase values, because meters in one house often disagree about which phase is L1.
- `decoder.py` holds `SnapshotDecoder`, a stateless mapper from register windows to models.
- `client.py` holds `EtrelClient`, the service class. It gets its transport through the constructor, which is dependency injection without a framework. `describe()` finds out what a charger is, for setting it up. `read_snapshot()` reads everything that changes, for one poll.
- `errors.py` holds the exceptions. They all derive from `EtrelError`, so callers can catch one base class.

The tests in `tests/etrel_modbus/` mirror these files. `fakes.py` holds `FakeTransport`, which answers from the recorded charger fixtures, like a hand-written Mockito stub. The transport tests start a small fake Modbus server on 127.0.0.1. Home Assistant's test plugin blocks network sockets, so that test file asks for the `socket_enabled` fixture.

## The Home Assistant part, in Java terms

These files sit directly in `custom_components/etrel/`.

- `__init__.py` is the entry point. Home Assistant calls `async_setup_entry` once per charger. It creates the client and the coordinator, registers the charger device and starts the sensor platforms. `async_unload_entry` closes the connections.
- `config_flow.py` holds the set-up wizard. `EtrelConfigFlow` asks for the address, reads the charger read-only, and uses the serial number as the unique ID, so a charger cannot be added twice. A second step shows what was found and asks for a name, the model and the building meter setting. A reconfigure step changes the address of a charger that was already added; it refuses a different charger. `EtrelOptionsFlow` edits the options and reloads the charger.
- `settings.py` holds `ChargerSettings`, a typed, immutable view of the options, like a Java configuration class bound to a properties file. Nothing else reads the options dictionary directly.
- `coordinator.py` holds `EtrelCoordinator`, a scheduled service. Before the first poll it reads what the charger is. Then it reads one snapshot per interval and notifies the entities. It refuses to start if a different charger answers at the address.
- `entity.py` holds the device structure and `EtrelEntity`, the base class of all entities. A single-connector charger is one device. An INCH Duo gets a child device per connector, which is Home Assistant's way of showing parts of one device. The building meter is its own device, linked to the charger.
- `sensor.py` and `binary_sensor.py` declare the entities as lists of descriptions, a bit like a table of annotations: key, unit, device class and a small function that picks the value. One generic entity class per platform does the rest. Per-phase values are reordered by the user's phase mapping and named with the user's phase names.
- `number.py` and `button.py` hold the control entities, and `control.py` the code they share. They exist only when the option "Allow control" is on; switching it off removes them. Every command goes through `run_command`, which turns library errors into translated Home Assistant errors and then asks the coordinator for a fresh reading. The charger cannot report its setpoints, so the coordinator remembers the last value sent, and the numbers restore it after a restart. A cluster current limit for installation phase 1 is sent to whichever charger phase the phase mapping says is phase 1.
- `diagnostics.py` builds the downloadable diagnostics file. It reads every register block once more and hides the address and the serial number.
- `translations/` holds English and Slovenian texts.

Home Assistant reserves the states "unknown" and "unavailable". So a connector that Etrel reports as unavailable shows as "out of service", and unknown values become Home Assistant's real unknown state.

## How commands reach the charger

- The transport writes with Modbus function code 16. The charger must echo the address and the number of registers; anything else is an error.
- The client checks every value before sending it, and raises `ValueError` for one the charger must not get: a current limit outside 6 A to the installer's maximum, capped at 32 A; a power limit outside 0 to 22 kW; a cluster current limit below 6 A or above the user's highest limit.
- Etrel's own exception code 12 means "current setpoint too high". The integration reports it with its own message.
- A request on a dead kept-open connection is repeated once. That is safe for every Etrel command, because repeating it changes nothing.

## Testing against a real charger

`tests/test_live.py` adds a real charger through the real set-up wizard, checks the main sensors and the diagnostics, prints every value and removes the charger again. It only reads. It is skipped unless you give it an address:

```bash
ETREL_LIVE_HOST=192.0.2.10 pytest tests/test_live.py -s
```

## Installing on a Home Assistant OS machine by hand

Releases are installed through the Marketplace. To try a version that is not released yet, copy the folder into Home Assistant's configuration and restart. On a Home Assistant OS virtual machine on Proxmox, the guest agent can do it from the Mac in one command. Replace `pve2` with your Proxmox host and `116` with the VM number:

```bash
COPYFILE_DISABLE=1 tar czf - --exclude __pycache__ --exclude '.*' -C custom_components etrel | ssh pve2 "qm guest exec 116 --pass-stdin 1 -- docker exec -i homeassistant sh -c 'tar xzf - -C /config/custom_components && chown -R root:root /config/custom_components/etrel'"
```

Then check the configuration and restart Home Assistant, for example in Settings, System, Restart, or with `ha core check` and `ha core restart` in the Home Assistant command line.

## Versions

- Python 3.14, as required by Home Assistant 2026.12.
- The tests run against Home Assistant 2026.10.4. That is the newest version that pytest-homeassistant-custom-component offered in December 2026. Behaviour that is new in 2026.12, such as stricter config flow result types, is checked on a real Home Assistant 2026.12 as well.
- Home Assistant 2026.10 already brings changes the integration follows: forms use the probatio schema library instead of voluptuous, a linked device is given by its registry ID, `via_device_id`, and parts of a device are child devices.
