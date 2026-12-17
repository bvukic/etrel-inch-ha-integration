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

## 5 December 2026: milestone 3, the Home Assistant integration, read-only

- Wrote the Home Assistant part: the set-up wizard with a reconfigure step and options, the coordinator, the devices, 41 sensors and 4 binary sensors per single-connector charger with a building meter, the diagnostics download, and English and Slovenian translations. The developer guide explains each file in Java terms.
- Each charger is added on its own, so the outside charger can be left out of the production Home Assistant.
- The options set the poll interval, the model, the building meter, the phase mapping and the phase names. With the mapping, a sensor such as "Grid current A" shows the installation phase, whichever phase the charger's meter calls it.
- Found that Home Assistant 2026.10 has changed some interfaces: forms use the probatio library, and device links use registry IDs. An INCH Duo's connectors are now child devices of the charger.
- Wrote 34 new tests for the Home Assistant part and 2 for the library changes. All 127 tests pass, linting and strict type checking pass, and coverage is 95 percent.
- Added an optional live test that runs the real set-up wizard against a real charger, read-only. It passed against both chargers. The garage charger gave 45 entities and the building meter. The outside charger gave 30 entities, and its "Current without a car" problem sensor was on, with 11.5 A on L3.
- New finding: the outside charger's lifetime counter grew by about 3 kWh during the day with no car connected. So the phantom current is counted as charged energy, which confirms that this charger's energy figures cannot be trusted.
- Still to do for this milestone: install the integration on the production Home Assistant, with the garage charger only.

## 5 December 2026: installed on the production Home Assistant

- Installed version 0.1.0 on the production Home Assistant 2026.12.0, after a Proxmox snapshot of its virtual machine. The configuration check passed, and the restart logged only the usual note that a custom integration is in use.
- Added only the garage charger, named Garage charger. The outside charger stays out because of its phantom current.
- Home Assistant shows two devices, Garage charger with 30 entities and Garage charger building meter with 15.
- The building meter's total agreed with the SolarEdge meter within half a percent. Its phases come in reverse order, as noted before, so the phase mapping was set in the options: the Etrel meter's L1, L2 and L3 are installation phases 3, 2 and 1. After that, each phase matched SolarEdge's A, B and C.
- Noted for publishing: the integration has no logo yet, so Home Assistant shows "icon not available".
- The manual install command is in the developer guide.

## 5 December 2026: milestone 4, control, written and tested on a simulated charger

- The first real charging session was watched in Home Assistant. The car charged for about 40 seconds at 5 kW, then the charger paused it, because the house alone drew 16.4 A on phase A, above the 15 A building limit. The user decided to keep the 15 A limit, because going over the agreed 11 kW is expensive.
- The cluster current and power sensors stayed at zero, even during those 40 seconds of charging. What these registers report is checked in the live tests.
- Read Etrel's write registers: stop, pause, departure time, current setpoint and its release, power setpoint and its release per connector, and the household limit per phase on port 503. A current setpoint must be 6 to 32 A, and the charger rounds it to whole amperes. Error code 12 means the setpoint is too high.
- Added writes to the transport and command methods to the client. The client refuses values outside the limits before anything is sent.
- Added the control entities: a current limit per connector, buttons to release the limit, pause and stop, and a household limit per phase on the cluster master. They exist only when "Allow control" is on in the options, which is off by default. The highest household limit is a separate option, 25 A by default.
- Version 0.2.0. All 157 tests pass, with linting and strict type checking.
- Nothing has been written to a real charger yet. The live tests wait for the user's go-ahead, while someone is at home.

## 5 and 6 December 2026: the first full charging session, and version 0.2.0 installed

- In the evening, once the house load dropped, the charger offered the car 8 A per phase, the room left under the 15 A building limit. The car charged at about 5 kW for most of an hour. Then the car paused by itself at its own 90 percent charge limit, after 4.8 kWh. Power management behaved as intended.
- The cluster current and power sensors work. They report the car's current and power while it charges, and drop to zero when it stops. They read zero earlier only because the car was not charging.
- On 6 December, version 0.2.0 was installed on the production Home Assistant. The configuration check and restart passed, and all read-only entities came back.
- "Allow control" was switched on for the garage charger, with the highest household limit set to 15 A. The control entities exist and show unknown, because nothing has been written to the charger yet.
- Note on the numbers in this log: the 15 A per phase limit is this building's own setting, chosen for its 11 kW agreed power, and the 20 A connector maximum is this installer's choice. An INCH Pro supports up to 32 A per phase, and other users may set higher limits. The integration takes its limits from each charger and from the options, never from these values.
- Home Assistant 2026.12 warns that the integration unpacks a DeviceInfo when it registers the charger device. This stops working in Home Assistant 2027.12. The fix needs DeviceInfo's new as_dict method, which the test version 2026.10 does not have yet, so it waits for the next test pin update.

## 6 December 2026: first live control tests on the garage charger

The car was connected, but the house already drew about 7 to 8.5 kW, with 12 to 14 A per phase. Under the building's 15 A limit that left only about 1 A, so the charger kept charging paused throughout. The tests therefore checked what the charger accepts, and whether a Modbus setpoint overrides power management.

- Current limit: the charger accepted 7, 10, 13 and 16 A without an error. So firmware 7.1.1 accepts whole values between 6 and 32 A, not only 6 and 32 A as a forum post claimed. Whether the car follows them still has to be seen while it charges.
- A current limit does not override power management. With the limit at 7 A for about 80 seconds, and then at 10, 13 and 16 A, the charger stayed paused, because the building limit left no room. This is the safe behaviour: Home Assistant can only lower the car's current below what power management allows.
- Home Assistant refused 25 A, above the connector's 20 A maximum, with a clear validation message, before anything was sent.
- Release current limit was accepted, and the limit entity went back to unknown.
- Household limit: the charger accepted 14 A on all three phases, and then 15 A again, so the building limit is back where it was. Home Assistant refused 16 A, above the highest household limit option.
- Not tested yet: whether the car follows a current limit while charging, pause and how charging resumes, and stop. These need the house load low enough for the car to charge.
- A test script first showed the household limits as unknown after setting them. That was the script reading an old copy of Home Assistant's states, not a bug.

## 6 December 2026: the car follows the current limit

- To make room, the heat pump was switched off for about three minutes through the MELCloud integration, with the user's agreement. The house dropped from 6.4 kW to 0.8 kW, and the charger started charging within about 30 seconds.
- The charger offered 8 A per phase and the car drew 7.5 A, about 5 kW, although power management allowed about 12 A. So the 8 A comes from the car or its charging settings, not from the building limit. The "Car maximum current" sensor shows 7.76 A. The car may be set to a reduced charging current.
- Current limit 6 A: the target current changed at once, and within ten seconds the car drew 5.7 A per phase, 3.8 kW.
- Current limit 7 A: the target became 7 A, and the car drew 6.3 A, 4.2 kW.
- Release current limit: the target returned to 8 A, and within ten seconds the car drew 7.5 A again.
- So a current limit takes effect within one poll interval, both down and back up. Firmware 7.1.1 handles whole values between 6 and 32 A.
- The heat pump was switched back on, and its zone modes, heating curve and hot water settings were unchanged.
- Still not tested: pause, how charging resumes, and stop.

## 6 December 2026: pause and stop on a real charger

- Before the test, the heat pump had restarted, and power management lowered the car from 8 A to 6 A by itself, to keep phase 1 under 15 A.
- Pause: the status became "paused by charger", the same status as a power-management pause, and the car stopped drawing current within ten seconds.
- A pause from Home Assistant holds. With about 8 A of room for more than a minute, the charger did not resume. Setting a 6 A current limit offered the car 6 A for one poll ("paused by vehicle"), then the charger went back to "paused by charger". Releasing the current limit did not resume charging either.
- So Etrel's Modbus registers offer no way to resume a paused session. Automations should lower the current to 6 A instead of pausing, unless the session may stay paused until the car is replugged. The user documentation must say this before publishing.
- Stop: the status became "charging ended" within twenty seconds, the session timer stopped, and the car stayed connected. With no session, the target current shows the connector's maximum, 20 A.
- Pause and stop look the same in the "Status" sensor as the charger's own pauses, so Home Assistant cannot tell who paused a session.

## 6 December 2026: a session that ignored the building limit

- About five and a half minutes after the Modbus stop, while the car was still plugged in, charging started again by itself. Power management paused it after 40 seconds, because the heat pump and an air fryer left no room.
- The user then unplugged and replugged the car. The new session started with a target current of 20 A, the connector's maximum, and power management did not limit it. The car drew its own maximum of 7.7 A per phase for more than two minutes, while phase 1 of the building reached 27 to 28 A and the building drew 14.9 kW. That is above the 15 A building limit, the 25 A main fuse and the 11 kW agreed power.
- The Modbus pause was accepted but had no effect in this session. The Modbus stop ended it within ten seconds, and the building fell back to about 20 A on phase 1.
- Etrel's register list names registers 2000, 2002 and 2004 on port 503 "Cluster set limit", not household limit. This project wrote 14 A and then 15 A to them at 11:55. Power management still worked afterwards, at 12:13 and 12:21. So the cause is not yet known. Candidates: the Modbus cluster limit replaces the Load Guard calculation for new sessions, the Modbus pause or stop leaves a state behind, or the session after a replug starts without power management.
- Until the cause is known, the household limit entities must not be used, and the car should stay unplugged when the house load is high.
- Etrel's register list has no resume or start command. The charger's web interface may have them through its own web API, which can be studied by watching the web interface's network requests.

## 6 December 2026: what the charger's web interface showed

The user signed in to the garage charger's web interface, and the settings, event log and the web interface's own status requests were read. Nothing was changed.

- The building limits in the web interface are unchanged at 15 A per phase. The Modbus writes did not change them.
- The cluster configuration has a "maximum cluster current" of 40 A per phase, the combined limit for the chargers. Etrel's Modbus "Cluster set limit" registers 2000, 2002 and 2004 on port 503 match this setting, not the building limit. So the integration's "household limit" is misnamed: it limits only what the chargers together may draw. Writing 14 and 15 A could only have lowered the chargers' room, so it is an unlikely cause of the overload. The entity and its option must be renamed and redescribed.
- The event log shows that the user replugged the car twice, at 12:21 and at 12:22. Power management paused the 12:21 session after 40 seconds. The 12:22 session was never limited, and the Modbus pause at 12:24 left no event at all. The Modbus stop at 12:24 is logged as a remote stop.
- The Modbus pause at 12:13 was logged as "paused due to power management constraints". A current setpoint at 12:14 briefly resumed charging, and power management paused it again three seconds later.
- The web interface's cluster status shows that, after the 12:24 pause, the session's planned departure was set to that very second. So the charger appears to carry out a Modbus pause by moving the departure time to now. Power management then has nothing left to plan, which explains why a pause cannot be resumed.
- The charger had also recorded a departure time of 13:00 for both sessions at 12:21 and 12:22, accepted automatically, with a required energy of about 100 kWh.
- In the 12:22 session the target current was 20 A, the connector's own maximum, not a value from power management. The likeliest explanation is that the session, started seconds after power management had paused the previous one, was not taken into power management. That is a firmware fault, not yet proven. The fallback current for lost contact with the power management master is 7 A, so it was not that fallback.
- The web interface has its own web API with remote start, stop charging, change departure time, change charging mode and change availability, but no pause or resume. Remote start is the likely "restart session" the user saw. It needs the web interface's sign-in, so it is not usable from the integration as it stands.

## 6 December 2026: version 0.2.1, the cluster current limit

- Renamed the "household limit" to the "cluster current limit" everywhere: the entities, the option, the client method, the translations and the documentation. Etrel's registers set the most all chargers may draw together, which the web interface calls "maximum cluster current". The building limit can be set only in the web interface.
- The option is now "Highest cluster current limit", 32 A by default. A value saved by version 0.2.0 under the old key is still read.
- The cluster current limit now needs only port 503, not a building meter, because a cluster without a meter has the same limit.
- The README now says what the commands do on firmware 7.1.1, including that a pause cannot be resumed over Modbus.
- All 159 tests pass, with linting and strict type checking.

## 6 December 2026: how a session starts, and trying to resume a pause

The car stayed plugged in after the morning's stop, so the connector was still "finishing". The web interface's remote start was refused with "Start transaction failed with status Rejected": remote start cannot restart a stopped session while the car stays plugged in. The user then unplugged and replugged the car once, with only a dryer running. The web interface's power management cluster status was followed every few seconds.

How a session starts, as seen in the cluster status:

- For about 40 seconds the state is "MeasuringMaxCurrent". The charger lets the car draw what it wants, up to the car's reported 16 A, to measure its real maximum. Here the car drew 7.7 A. The cluster setpoint is 16 A and the target 0.
- Then the state becomes "Charging", with the measured maximum, 8 A. Power management first set the setpoint to 0, which paused charging for about 25 seconds, and then set it to 8 A. The car charged at 7.5 A.
- So during the first 40 seconds of every session, the building limit is not applied. This is the likely cause of the morning's overload: that session was started seconds after the previous one, while the house was already near the limit. It is not proven why that session stayed unlimited for more than two minutes.

Trying to resume a Modbus pause, with about 10 A of room:

- The Modbus pause set the cluster setpoint to 0, and the car stopped within ten seconds. The session status is "SuspendedByEvse".
- The power management's own planned departure follows the current time, both before and after the pause, so it does not explain the pause.
- A departure time two hours ahead, sent through the web interface's own request, was accepted: the session showed the new time. Charging did not resume.
- The charging mode was sent as Fast, then Smart and Fast again, as the web interface's dialog does. Charging did not resume.
- A departure time two hours ahead, sent through Modbus register 4, was accepted too. Charging did not resume.
- Conclusion: on firmware 7.1.1, a Modbus pause holds until the session ends. Only a replug, after a stop, starts charging again. Home Assistant should never pause for solar or tariff control. It should lower the current limit to 6 A, or stop when the car must not charge at all.

## 6 December 2026: Etrel's register list version 6.0

- Etrel's knowledge base page "Modbus Communication with INCH products" now links a newer register list, version 6.0 from July 2025, attached on 13 August 2025. It was downloaded into the git-ignored reference folder. Etrel says all its registers need firmware 7.1.1. The list we used before turned out to be the October 2022 version.
- The write commands are exactly the same as before: stop, pause, departure time, current setpoint and its cancel, power setpoint and its cancel, set time, restart, and the cluster limit per phase. There is no resume command. This confirms that a pause cannot be undone over Modbus.
- New read registers: the lifetime meter at 48 and the charging mode at 53, which this integration already reads from Etrel's scripts, and the RFID card used for the last session at 54, ten registers long.
- The connector status names changed: 2 is "preparing", 3 "waiting for the car", 7 "finishing", 8 "faulted", and 11 "reserved" is new. The integration reads 11 as unknown for now.
- The phase count values at 1023 are now documented as 0 for three phases, 1 for single phase on L1 and 2 for single phase on L2.
- The page also states that a current setpoint cannot be set during the first 45 seconds of a session, while the charger works out the car's minimum and maximum current. This matches the measuring phase seen today.
- Possible follow-ups: the RFID register, the "reserved" status, and checking the phase count values against both chargers.

## 6 December 2026: Pause off by default, firmware advice and credits

- The "Pause charging" button is now disabled by default, because a pause cannot be undone without replugging. Users can enable it in the entity settings. Two tests cover this.
- Etrel's knowledge base has a firmware section. The newest release is 7.1.2 from 9 April 2026, with system 7.0.4. Its notes mention improved charging performance and stability fixes, and say that all chargers in a power cluster must run the same version. Both chargers here run 7.1.1, which is what the integration is tested with.
- The README now has a Firmware section before the install steps. It says the integration is tested with 7.1.1 and points to Etrel's official firmware page, upgrade procedure and web interface guide.
- The README now has a Credits section for Etrel's Modbus page and register list, and for the community projects used for cross-checks.
- All 160 tests pass.

## 6 December 2026: what Etrel says about firmware 7.1.2

- Etrel's 7.1.2 page, application 7.1.2 on system 7.0.4, released 9 April 2026, has only four general release notes: improved charging performance and device reliability, support for more hardware configurations, more stable network and firmware updates, and fixes for display, connectivity and stability issues. It says nothing about power management, the measuring phase or Modbus.
- The page links to a fuller release notes page, but that page is not public.
- Requirements from the 7.1.2 page: the charger must already run system 5.0.9 and application 5.4.1 or newer, all chargers in a power cluster must run 7.1.2 for clustering to work, and SOAP 1.6 is no longer supported. The download is about 65 MB.
- For comparison, the 7.1.1 notes, released 23 January 2026, mention "enhanced power management accuracy, communication reliability, and load balancing". That is the version these chargers run and the integration is tested with.
- Conclusion: nothing public shows that 7.1.2 changes the behaviour seen today. An upgrade would need both chargers upgraded together and the live tests repeated. Asking Etrel support is the only way to learn more.

## 6 December 2026: getting ready to publish on GitHub

- The integration will be published as bvukic/etrel-inch-ha-integration on GitHub. A new SSH key for GitHub was made on the Mac and added to the GitHub account, and the login test works.
- GitHub's email privacy is on, so commits must use the private noreply address. Nothing had been pushed yet, so all 18 earlier commits were rewritten to that address. Their content did not change, only the email on them, so their commit IDs are new. The repository now commits with the noreply address too.
- The manifest now names bvukic as the code owner, and links to the GitHub repository for documentation and to its issues page for bug reports.
- Not done yet: creating the GitHub repository, the first push, the checks for Home Assistant and HACS on GitHub, a logo, and the first release.

## 6 December 2026: first push and the GitHub checks

- The code is public at github.com/bvukic/etrel-inch-ha-integration. The main branch was pushed after the owner agreed.
- A GitHub workflow now runs two checks on every push, once a day and on request: hassfest, which is Home Assistant's own check, and the HACS action.
- Hassfest passes on the first run.
- The HACS action passes 8 of its 10 checks. Two fail: the repository has no topics on GitHub, and there is no brand icon yet. HACS looks for the icon at custom_components/etrel/brand/icon.png, and otherwise in Home Assistant's brands repository.
- HACS also warned that the manifest had no category. The manifest now lists the category "energy.ev_charging", the EV charging part of Home Assistant's energy category. All 160 tests still pass.
- HACS will also want a full GitHub release, not only a tag, before the integration can join its default list.

## 6 December 2026: topics and our own brand icon

- The GitHub repository now has five topics: home-assistant, hacs, etrel, ev-charger and modbus. After that, and with the EV charging category pushed, the HACS check passed 9 of its 10 checks. Only the brand icon was missing.
- The new icon is our own flat drawing of an INCH charger, based on the shape of the charger picture on its login page: a tall dark box with rounded corners, a slanted pill-shaped front panel, and a green lightning bolt. It copies no Etrel picture or logo.
- The icons are in custom_components/etrel/brand: icon.png at 256 pixels, icon@2x.png at 512 pixels, and lighter dark_ versions for dark backgrounds. The script tools/brand_icons.py draws them, so they can be changed and redrawn.

## 6 December 2026: release 0.2.2 and the HACS install steps

- Release 0.2.2 is published on GitHub, the first public release. Its tag 0.2.2 points to the commit with the brand icons. Both GitHub checks, Home Assistant's and HACS's, pass for it.
- The README now explains how to install the integration through HACS as a custom repository, with a button that opens the repository in HACS in your own Home Assistant, and how to install it by hand from the releases page.
- The README's feature list now separates what release 0.2.2 has from what is planned, and says that the INCH Duo has not been tested on a real charger yet.
- Next: ask HACS to add the integration to its default list.

## 6 December 2026: installing release 0.2.2 through the Marketplace on production

- Home Assistant 2026.12 has HACS built in, as a core integration called Marketplace. The old HACS setup on production was taken over by it, including its GitHub connection. The address /hacs now leads to /marketplace, and the "open in HACS" button from my.home-assistant.io opens the Marketplace.
- The README's install steps were tested on production. The Marketplace's menu has Custom repositories as expected, but there a button "Add from link" opens a dialog with one field for the GitHub address and no type choice. The Marketplace recognised the repository as an integration by itself. The install button is called Install, not Download, and it asks for a confirmation.
- Release 0.2.2 was installed over the hand-copied version. After the configuration check and a restart, the garage charger loaded with all its entities, the safety automations stayed on, and the car kept charging. The Marketplace shows "Version 0.2.2 installed", with our charger icon. From now on, production gets its updates of the integration through the Marketplace.
- The current limit and the cluster current limits show unknown after a restart, as before, because the charger does not report its setpoints back.
- The only warning in the log is the known DeviceInfo deprecation, which stops working in Home Assistant 2027.12. It now points to our issue tracker.
- The README now describes both the Marketplace and HACS. The Marketplace shows the README of the installed release, so users see the new wording only from the next release.

## 6 December 2026: request to join the HACS default list

- The default list is still the hacs/default repository on GitHub. The Marketplace built into Home Assistant 2026.12 reads its catalog from there, so a listing reaches both the Marketplace and HACS.
- The fork bvukic/default was made, and the pull request "Adds new integration [bvukic/etrel-inch-ha-integration]" is open as hacs/default number 15772. It adds one line to the integration list, in alphabetical order, links release 0.2.2 and the passing HACS and hassfest runs, and allows edits by maintainers.
- HACS's real checks, such as owner, releases, hassfest and the HACS action, only run once the pull request has the label "New default repository". Until then they show as skipped, and the label check fails. Many other open requests wait in the same state. There are about 700 open requests, so the review can take a long time.
- HACS asks people not to request reviews, so none was requested. After the merge, the fork can be deleted.

## 6 December 2026: version 0.2.3

- Home Assistant 2026.12 warned that the integration unpacks a device info with two stars, which stops working in Home Assistant 2027.12. Since 2026.12 a device info is a class with an as_dict method; before that it was a plain dictionary.
- The charger device is now registered through a small method, registry_fields, that uses as_dict when the device info has it and the plain dictionary otherwise. So the integration works without the warning on 2026.12 and still works on 2026.10 and 2026.11. Two tests cover both kinds.
- The icon drawing script now has three tests too, so test coverage is back at 96 percent. All 166 tests pass.
- Version 0.2.3 also carries the README with the Marketplace install steps, which the Marketplace shows from the installed release.
- Release 0.2.3 is published on GitHub, with both checks passing. Production was updated through the Marketplace: "Refresh information" in the repository's menu showed the update at once, and Update installed it. After a restart the charger and its building meter device loaded as before, with no entity unavailable, and the DeviceInfo warning is gone from the log.

## 17 December 2026: accepted into the HACS default list

- HACS accepted the integration on 14 December 2026. Pull request hacs/default number 15772 got its label, was approved and was merged the same day. The reviewer asked for no changes. The review took 8 days.
- The integration is in the HACS default list and in the catalogue that the Marketplace and HACS download, with version 0.2.3.
- On production, a search for "etrel" in the Marketplace finds it. Our copy was added as a custom repository, and the Marketplace now treats it as a normal repository from the default list by itself. Nothing had to be removed or reinstalled. Version 0.2.3 is installed and is the latest, and the update entity works. A real update since the acceptance has not been seen yet, because there has been no new release.
- The README now tells users to search for the integration, without the custom repository steps. The Marketplace shows the README of the latest release, so users there see the old steps until the next release. The old steps still work.
- GitHub had no issues, pull requests, comments or security reports on this repository. The daily checks passed every day since 7 December.
- The fork bvukic/default was deleted the same day, because it was only needed for the pull request.

## 17 December 2026: tests on GitHub and Dependabot

- A second GitHub workflow, Test, runs Ruff, mypy and all tests on every push to main and on every pull request. Until now the tests ran only on the developer's computer.
- Dependabot checks the development tools and the workflow actions once a week, on Monday morning, and opens pull requests. It was chosen over Renovate because it is built into GitHub, needs no extra app or access token, and is enough for four tools and a few actions. Nothing is merged automatically.
- pytest-cov is left out, because pytest-homeassistant-custom-component needs one exact version of it.
- The steps of the new workflow were tried in a fresh Python 3.14 container, without anything installed before. Formatting, code style and types are fine, and 166 tests pass. The live test against a real charger is skipped there, as intended.
- The newest mypy, 2.5.0, reports 11 type errors in sensor.py that version 2.4.1 does not. So the first pull request from Dependabot for mypy is expected to fail until that code is adjusted. The newest Ruff, 0.17.7, finds nothing.
