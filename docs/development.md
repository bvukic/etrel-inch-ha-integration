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
- `scripts/develop` starts a local Home Assistant on port 8123 with this integration loaded. It becomes useful from milestone 2, when the integration exists. Its configuration lives in the git-ignored `config` folder.

The VS Code Testing panel also finds the tests, so you can run or debug a single test with a click.

## Folder layout

- `custom_components/etrel/` will hold the integration, from milestone 2.
- `tools/` holds developer tools that are not part of the integration. Today that is `dump_registers.py`.
- `tests/` mirrors the code folders, like `src/test/java` mirrors `src/main/java` in a Maven project. `tests/tools/` tests `tools/`.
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

## Versions

- Python 3.14, as required by Home Assistant 2026.12.
- The tests run against Home Assistant 2026.10.4. That is the newest version that pytest-homeassistant-custom-component offered in December 2026. Behaviour that is new in 2026.12, such as stricter config flow result types, is checked on a real Home Assistant 2026.12 as well.
