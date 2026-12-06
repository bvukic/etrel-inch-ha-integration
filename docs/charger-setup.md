# Preparing an Etrel INCH charger for Home Assistant

This guide explains how to switch on Modbus TCP in the charger's web interface, so that the integration can read the charger and, if you allow it, control it.

It was written against an INCH Pro, model G-PC1V5BY40, with software 7.1.1, operating system 7.0.2 and web interface 2.8.18. Other firmware versions may name or place things a little differently.

The menu and field names below are the web interface's own English names. They come from the interface's translation file, because the charger used for this guide only offered Slovenian in its language menu.

## Before you start

- Find the charger's IP address, for example in your router's list of clients. Give the charger a fixed address, or a DHCP reservation, so it does not change.
- Your computer must be able to reach the charger. Open `http://<charger address>/` in a browser.
- You need the charger's web login. Installers often leave the factory login in place, and Etrel prints it inside the maintenance-door cover. Change it to your own password if you can.
- Etrel recommends firmware 7.1.1 or newer, so that every register in its latest register list works. The firmware version is shown under Diagnostics.

## Step 1: switch on Modbus

1. Log in to the web interface.
2. Open Configuration.
3. In the Connectivity group, open Smart home/building connectivity. The page is titled Smart building connectivity.
4. The page has two sections.

The first section is "Connection to charger Modbus service (TCP port 502)". The integration reads the connectors through this port, and sets the car's charging current through it.

- Tick "Modbus communication enabled".
- "Communication monitoring interval", in seconds, from 0 to 3600. If no Modbus client talks to the charger within this interval, the charger lowers the charging current to the fallback current below. 0 switches monitoring off.
- "Communication fail fallback current", in amperes. Leave it empty if you do not want a fallback. A value below 6 A stops charging.
- Leave "Secure communication enabled" unticked. The integration uses plain Modbus TCP.

The second section is "Connection to power management Modbus service (TCP port 503)". The integration reads the household energy meter and the cluster through this port. It can also set the cluster current limit through it, which caps what all chargers draw together.

- Tick "Modbus communication enabled" here too, if you want the energy meter in Home Assistant.
- Leave "Secure communication enabled" unticked.

Click Save.

The charger also has lists of allowed register ranges for each port. They are hidden while secure communication is off. On the charger used for this guide they allowed addresses 0 to 10000, which covers every register the integration uses.

### Which monitoring interval to choose

- If you only read the charger, set the monitoring interval to 0, or leave the fallback current empty. A network glitch then never throttles charging.
- If Home Assistant controls the charging current, keep monitoring on, so the charger falls back to a safe current when Home Assistant stops. Choose an interval at least three times the integration's poll interval. For example, an interval of 30 seconds with a poll every 10 seconds.

## Step 2: check the household energy meter, if you have one

The household meter matters only if you want grid power in Home Assistant, or want the charger's power management to keep the building under its limit.

Open Configuration, then in the Power management group open Building power limits. This page shows:

- "Max. building currents" per phase. The charger keeps the whole building under these currents.
- "Load Guard installed", and the "Load Guard type". The charger supports the Etrel Load Guard and several Modbus meters: Algodue UEM80 4D, Algodue UPM209, Phoenix Contact EEM-MA371, Siemens 7KM2200 and Eastron SDM630.
- The "Load Guard serial number", and the "Master charger serial number" it is paired with.
- The "Communication status". It should say Connected.
- Under "Additional security limits", the "Max. charging currents when communication with Load Guard fails", per phase.

Only the master charger, the one the meter is paired with, reports meter values over Modbus. On other chargers in the cluster the meter registers read zero.

## Step 3: check power management and the cluster, if you have several chargers

Open Configuration, then in the Power management group open General configuration.

- The "Primary master address" is either "Running on this charger" or the address of another charger.
- "Enable also secondary master" adds a standby master.
- "Max. current output when communication with master fails" sets the safe current if the master is lost.

Then open Power cluster configuration on the master charger. It has "Enable cluster service", the list of "Cluster chargers" by serial number, and "Max. cluster currents" per phase.

The integration reads the cluster's combined currents and power from the master charger on port 503.

## Step 4: test the connection

From a computer on the same network, you can check that the ports are open:

```bash
nc -vz <charger address> 502
```

```bash
nc -vz <charger address> 503
```

The integration's setup form also tests the connection before it creates the device.

## Settings the integration never changes

The integration never changes the web-interface settings described above. Writes are limited to the commands in Etrel's register list: the car's current setpoint, pause, stop and the cluster current limit. Write controls are off until you switch them on in the integration's options.
