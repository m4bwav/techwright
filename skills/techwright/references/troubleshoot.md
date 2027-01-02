# Troubleshooting: symptom to cause
<!-- harvestwright: ishandutta2007-speedupmac https://github.com/ishandutta2007/speedupmac tier - 2026-12-21 (Slow Mac; speed-up scripts) -->

Order every check from cheapest and safest to most invasive. Ask what changed recently (update, new app, new device, a drop, a spill) before anything else.

## Safe-check order
1. Restart (a real restart, not shutdown with Fast Startup).
2. Look: cables, power, lights, heat, noise, smell.
3. Read: `tech.py health` (events), `tech.py disk`, Task Manager for the top CPU/memory/disk process.
4. Undo the recent change: uninstall the new app, roll back the last update or driver (with a yes).
5. Repair tools, with a yes: SFC/DISM, `chkdsk` (reboot), reset network.
6. Reset or reinstall: only after a verified backup (`tech.py backup --restore-test`).

## Symptom trees
- **Slow PC**: disk near full (`disk` <10% free) -> clear space; a hog in Task Manager -> close or remove it; many startup apps -> disable in Task Manager > Startup; HDD as system drive -> an SSD is the biggest upgrade; high temperature -> clean vents.
- **One site slow or dead**, others fine: `tech.py site ADDRESS`, then [network.md](network.md).
- **Slow Mac**: Activity Monitor for the top CPU process and the Memory pressure graph (red means too little RAM for the work); free space under System Settings > General > Storage; Login Items under System Settings > General; a restart in Safe Mode tells a startup item from a system fault. The same causes as on a PC.
- **A "speed up" or "cleaner" script found online**: never run it whole, and never with `sudo` unread. Read it line by line with the owner and keep only lines that fit a cause found above. Turn down lines that turn off the screen lock or turn on automatic login, delete backup snapshots (`tmutil deletelocalsnapshots`, `vssadmin delete shadows`), reset firmware settings (`nvram -c`), turn off search indexing (`mdutil -i off`), delete every cache or log folder, force-kill apps by a name match (`kill -9 $(ps aux | grep ...)`, which also hits any process whose line holds the word and loses unsaved work), or download and run more code (`curl ... | sh`, `sh -c "$(curl ...)"`). They trade security, restore points or data for no lasting speed, and caches refill. Tweak lists copied from old guides often fail on a current system. For a folder of scripts, shieldwright's `sw.py skills <folder>` flags the download-and-run lines.
- **One bad item among many** (browser extensions, Office add-ins, startup apps, services, plug-ins): first turn all of them off; trouble still there -> it is none of them. Else turn all on again and switch half of the suspects off: trouble gone -> the culprit is in the half that is off, still there -> in the other half; go on with that half, all else on. 100 items take about 8 tries. Leave the others on: a clean boot tries one half alone, and that clears both halves when two items only clash together. VS Code does it for you: Help: Start Extension Bisect. Services: hide the Microsoft ones first, and write down what was on before.
- **Random restarts or shutdowns**: Kernel-Power 41 in `health` -> power or heat; WHEA errors -> hardware (RAM, CPU, overclock); disk 7 -> failing drive; disk 153 or 51 -> slow, overloaded or badly connected drive. Laptops: battery report.
- **Blue screen**: note the stop code; same code repeating after a driver update -> roll back that driver; WHEA 18 repeating -> take it in.
- **Won't turn on**: other outlet and charger; hold power 30 s with battery/charger out where possible; lights but no picture -> try an external display.
- **No internet**: go to network.md and run `net`.
- **Drive clicking, read errors or STOP from `disk`**: stop using it and follow [failing-drive.md](failing-drive.md); clicking with no backup goes to a lab.
- **Updates failing** (WindowsUpdateClient 20): `health` separates Store apps (close the app, update it in the Store) from Windows itself. For Windows: Update history for the KB, Windows Update troubleshooter, free space, then retry.

## Take it in
Burning smell, swollen battery, liquid damage, physical cracks on a charger, a clicking drive whose data has no backup, repeated fatal hardware errors, or a fix that needs opening a laptop under warranty. Say so plainly and point to the maker's support or a local repair shop; iFixit (https://www.ifixit.com/) has free repair guides for owners who want to do it themselves.
