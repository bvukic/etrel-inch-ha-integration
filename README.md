# Etrel INCH for Home Assistant

A Home Assistant custom integration for Etrel INCH, INCH Pro and INCH Duo EV chargers. It talks to the charger directly over Modbus TCP on your local network, with no cloud.

Status: first release, 0.2.2. Reading and control work, and both were tested on a real INCH Pro with firmware 7.1.1. You can install it as a custom repository in the Marketplace, which is what HACS is called since Home Assistant 2026.12, or in HACS. It is not yet in the default list.

## Firmware

This integration is tested with charger firmware 7.1.1, application 7.1.1 on system 7.0.2, on an INCH Pro. Etrel's latest Modbus register list, version 6.0, also requires firmware 7.1.1. Older firmware may lack registers the integration reads, and newer firmware has not been tested yet.

Before you install the integration, check your charger's firmware in its web interface, under Diagnostics. If it is older than 7.1.1, upgrade it with Etrel's official guide and files:

- [Etrel INCH Firmware](https://etrel.atlassian.net/wiki/spaces/EKC/pages/5064097853/Etrel+INCH+Firmware): the latest release and its release notes. In December 2026 the latest is 7.1.2.
- [New firmware release and upgrade procedure](https://etrel.atlassian.net/wiki/spaces/EKC/pages/5066752001/New+firmware+release+and+upgrade+procedure): read this first. Very old chargers need a special procedure.
- [How to upgrade the firmware in MyINCH interface](https://etrel.atlassian.net/wiki/spaces/EKC/pages/5064098790/How+to+upgrade+the+firmware+in+MyINCH+interface): the steps in the web interface. Install the system file first, then the application file.
- [Release notes for 7.1.1](https://etrel.atlassian.net/wiki/spaces/EKC/pages/5621841926/7.1.1): the charger's network settings, including the gateway, must be set before upgrading, or the charger loses its network connection.

Every charger in a power cluster must run the same firmware, or clustering does not work correctly. Upgrade all chargers in a cluster together.

## Installing

First switch on Modbus TCP in the charger's web interface, as described in [Preparing the charger](docs/charger-setup.md).

### With the Marketplace or HACS

This is the easiest way, and you are told when a new version is out. Since Home Assistant 2026.12, HACS is built in and called Marketplace. Older versions need HACS installed separately.

[![Open this repository in the Marketplace or HACS in your Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bvukic&repository=etrel-inch-ha-integration&category=integration)

The button above opens this repository in your own Home Assistant. Without the button, in Home Assistant 2026.12 or newer:

1. Open Marketplace in the sidebar.
2. Open the menu with three dots in the top right corner, and choose Custom repositories.
3. Choose "Add from link" in the bottom right corner, enter `https://github.com/bvukic/etrel-inch-ha-integration`, and choose Add. The Marketplace recognises it as an integration by itself. The first time, it asks you to connect it to GitHub.
4. Open Etrel EV Charger in the list of custom repositories, choose Install, and confirm.
5. Choose "Restart Home Assistant" when the Marketplace asks for it.

With HACS, in Home Assistant before 2026.12:

1. Open HACS in the sidebar.
2. Open the menu with three dots in the top right corner, and choose Custom repositories.
3. Enter `https://github.com/bvukic/etrel-inch-ha-integration`, choose the type Integration, and choose Add.
4. Search HACS for Etrel EV Charger, open it, and choose Download.
5. Restart Home Assistant.

If you copied the integration by hand before, installing it this way simply replaces that copy. Your chargers and their settings stay as they are.

### By hand

1. Download the latest release from the [releases page](https://github.com/bvukic/etrel-inch-ha-integration/releases).
2. Copy the folder `custom_components/etrel` into the `custom_components` folder of your Home Assistant configuration.
3. Restart Home Assistant.

## Adding a charger

1. Go to Settings, Devices and services, Add integration, and choose Etrel EV Charger.
2. Enter the charger's address. Home Assistant reads the charger and shows what it found. Give the charger a name, such as Garage charger, because entity IDs are made from it.
3. Add each charger on its own. A charger whose readings you do not trust can simply be left out.

The options of each charger set the poll interval, the model, whether to read the building meter, and the phase mapping, for when the charger's meter calls phases differently from your other meters.

### Control

Control is off until you switch on "Allow control" in a charger's options. Then each connector gets a "Current limit" from 6 A up to the installer's maximum, and the buttons "Release current limit", "Pause charging" and "Stop charging". The cluster master also gets a "Cluster current limit" per phase: the most all chargers in the cluster may draw together on that phase. It matches "Maximum cluster current" in the charger's web interface. It is not the building limit. The building limit is set only in the web interface, and the charger's power management still keeps the building under it. The option "Highest cluster current limit" caps the value Home Assistant may set.

The limits depend on your installation, not on the integration:

- An INCH Pro supports up to 32 A per phase. The installer sets a lower maximum per connector in the charger, such as 16 or 20 A, and the "Current limit" follows that maximum.
- The building limit depends on your main fuse and your agreed power with the grid operator. You set it in the charger's web interface, under Power management, Building power limits.
- The "Highest cluster current limit" accepts 6 to 100 A and defaults to 32 A.
- The values in this project's notes, such as a 15 A building limit and a 20 A connector maximum, are the author's own installation. They are examples, not defaults.

The charger does not report its setpoints back, so a limit shows the last value Home Assistant sent. The sensor "Target current" shows what the charger actually uses.

What the commands do, as tested on firmware 7.1.1:

- A current limit takes effect within one poll, and the car follows it within about ten seconds. It can only lower the current: the charger's power management still decides when there is no room at all.
- Pause cannot be undone. Etrel's register list has no resume command, and neither a current limit, a later departure time nor a change of charging mode resumes charging. Only a stop and a replug start charging again. So the "Pause charging" button is disabled by default; you can enable it in the entity settings if you really need it. To slow charging down, lower the current limit to 6 A instead.
- For about the first 45 seconds of every session, the charger measures how much current the car takes. During that time it does not accept a current limit, and the building limit is not applied yet.
- Stop ends the session. The car stays connected, and a new session starts when the car is replugged.

If Home Assistant controls the current, also set the charger's Modbus watchdog, as described in [Preparing the charger](docs/charger-setup.md), so the charger falls back to a safe current if Home Assistant stops.

## Features

In release 0.2.2:

- Automatic detection of INCH Pro (one connector) and INCH Duo (two connectors). The INCH Duo has not been tested on a real charger yet.
- Live charging data per connector: status, current, voltage, power and session energy.
- The household energy meter connected to the charger, such as the Etrel Load Guard, when present.
- Optional control: the car's charging current, pause, stop, and the cluster current limit. Control is off until you switch it on.

Planned:

- A blueprint for charging from solar surplus, using any grid and solar sensors you already have in Home Assistant.

## Documentation

- [Preparing the charger](docs/charger-setup.md): how to switch on Modbus in the charger's web interface.
- [Development plan](docs/development-plan.md).
- [Developing the integration](docs/development.md).
- [Project log](docs/project-log.md).

## Credits

- The Modbus registers, their meaning and the 45-second measuring limitation come from Etrel's knowledge base: [Modbus Communication with INCH products](https://etrel.atlassian.net/wiki/spaces/EKC/pages/3485665834/Modbus+Communication+with+INCH+products), including its register list version 6.0 and its example Python scripts. These files are Etrel's and are not included in this repository.
- The firmware advice comes from Etrel's knowledge base pages linked in the Firmware section.
- Ideas and cross-checks came from the Home Assistant forum thread [Etrel Inch Modbus TCP communication](https://community.home-assistant.io/t/etrel-inch-modbus-tcp-communication/548968), the community integration [ha-etrel-inch](https://github.com/keethus/ha-etrel-inch) and the [evcc Etrel driver](https://github.com/evcc-io/evcc/blob/master/charger/etrel.go).

## Licence

MIT. This project is not affiliated with Etrel d.o.o.
