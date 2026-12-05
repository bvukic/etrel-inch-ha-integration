# Etrel INCH for Home Assistant

A Home Assistant custom integration for Etrel INCH, INCH Pro and INCH Duo EV chargers. It talks to the charger directly over Modbus TCP on your local network, with no cloud.

Status: in development. There is nothing to install yet.

## Planned features

- Automatic detection of INCH Pro (one connector) and INCH Duo (two connectors).
- Live charging data per connector: status, current, voltage, power and session energy.
- The household energy meter connected to the charger, such as the Etrel Load Guard, when present.
- Optional control: the car's charging current, pause, stop, and the household current limit. Control is off until you switch it on.
- A blueprint for charging from solar surplus, using any grid and solar sensors you already have in Home Assistant.

## Documentation

- [Preparing the charger](docs/charger-setup.md): how to switch on Modbus in the charger's web interface.
- [Development plan](docs/development-plan.md).
- [Developing the integration](docs/development.md).
- [Project log](docs/project-log.md).

## Licence

MIT. This project is not affiliated with Etrel d.o.o.
