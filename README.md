# Etrel INCH for Home Assistant

A Home Assistant custom integration for Etrel INCH, INCH Pro and INCH Duo EV chargers. It talks to the charger directly over Modbus TCP on your local network, with no cloud.

Status: in development. The read-only version works and can be tried by hand. It reads the charger but cannot control it yet.

## Trying it out

1. Switch on Modbus TCP in the charger's web interface, as described in [Preparing the charger](docs/charger-setup.md).
2. Copy the folder `custom_components/etrel` into the `custom_components` folder of your Home Assistant configuration, and restart Home Assistant.
3. Go to Settings, Devices and services, Add integration, and choose Etrel EV Charger.
4. Enter the charger's address. Home Assistant reads the charger and shows what it found. Give the charger a name, such as Garage charger, because entity IDs are made from it.
5. Add each charger on its own. A charger whose readings you do not trust can simply be left out.

The options of each charger set the poll interval, the model, whether to read the building meter, and the phase mapping, for when the charger's meter calls phases differently from your other meters.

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
