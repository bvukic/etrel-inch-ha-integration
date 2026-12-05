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
- `scripts/develop` starts a local Home Assistant on port 8123 with this integration loaded. It becomes useful from milestone 3, when the Home Assistant part of the integration exists. Its configuration lives in the git-ignored `config` folder.

The VS Code Testing panel also finds the tests, so you can run or debug a single test with a click.

## Folder layout

- `custom_components/etrel/` holds the integration. Its subfolder `etrel_modbus/` is the client library that talks to the chargers. The Home Assistant part follows in milestone 3.
- `tools/` holds developer tools that are not part of the integration. Today that is `dump_registers.py`.
- `tests/` mirrors the code folders, like `src/test/java` mirrors `src/main/java` in a Maven project. `tests/tools/` tests `tools/`, and `tests/etrel_modbus/` tests the client library.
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

## Versions

- Python 3.14, as required by Home Assistant 2026.12.
- The tests run against Home Assistant 2026.10.4. That is the newest version that pytest-homeassistant-custom-component offered in December 2026. Behaviour that is new in 2026.12, such as stricter config flow result types, is checked on a real Home Assistant 2026.12 as well.
