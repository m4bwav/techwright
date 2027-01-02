# Changelog

Related: [SKILL.md](skills/techwright/SKILL.md), [RESEARCH.md](RESEARCH.md), [LEARNINGS.md](LEARNINGS.md), [TESTS.md](TESTS.md).

## 0.2.0 (2027-01-02)
- New command `tech.py site ADDRESS` for one site that is slow or will not load. It times name lookup, connection, server and download, tries the other servers the page needs, and names the part at fault. It also finds a hosts file entry, an old address the PC keeps, a certificate that does not pass and lost packets. Runs on Windows, Mac and Linux. Before, `net` said ok and the skill had no next step. Why: R-20270102-1.
- An independent check before the release found wrong "ok" and wrong owners on cases the first tests lacked, all mended: a slow redirect, a redirect in a circle, a page that breaks off half way, a slow first answer, a name that a blocker sends to 0.0.0.0 (it was called an old address), one lost DNS packet, a site without https, and a page whose other servers are far away. Three of 14 healthy news and shop pages had been called `parts-missing` for an old address in the page that nobody knows any more; that is a remark now.
- network.md: a table from verdict to owner and next step.

## 0.1.5 (2027-01-01)
- New failing-drive.md: when to stop and go to a lab, when an ordinary copy is fine, and how to take an image with ddrescue and find the files that are spoiled. Before, a STOP finding got "copy the data off first" and no more. Why: R-20270101-2.
- backup.md: a restore test each month, also from the second copy and of an older version. Why: one file from one copy says nothing about the others (W. Curtis Preston, Backup and Recovery, 2007, ch. 2).

## 0.1.4 (2027-01-01)
- troubleshoot.md: one bad item among many (extensions, add-ins, startup apps, services): half off, the rest on. Why: R-20270101-1.

## 0.1.3 (2026-12-22)
- `--help` explains its four commands. A test fails when a command has no such line. Reason: `--help` is what an agent reads first, and it printed bare names there, so what a command does had to be guessed or read from the source.

## 0.1.2 (2026-12-21)
- Fix: `backup` never saw File History. It asked a WMI namespace that the Windows 11 test PC does not have, so a PC with File History on was told it had one copy fewer. It now asks File History's own API (read only) and says so when the state cannot be read. Checked live only on a PC without File History; the "on" case is covered by a unit test.
- Fix: `net` read "Destination host unreachable" as 0% loss, because Windows counts it as a reply, and could call a dead link ok. Those replies now count as lost.
- Fix: `net` blamed the local network when the router only ignores ping and the internet answers.
- Fix: `health` never saw disk 153 or corrected WHEA errors: Windows logs them as warnings and only errors were read. Added disk 51 and WHEA 17, 19 and 47.
- Fix: `health` reported failed Store app updates as Windows Update failing. They are counted apart. Why: on the test PC all 10 event 20 entries were Store apps that were open.
- `net` explains missing Wi-Fi details when Windows holds them back for lack of location access.
- References: market notes for buying (memory prices, Windows 10 updates to October 2027, the FCC router rule), the FBI notice on hijacked routers with a DNS check, cloud folders skipped by Backblaze, moved links.
- troubleshoot: slow Mac checks and how to read a speed-up script found online. A tree for a slow Mac (Activity Monitor, storage, login items, Safe Mode) and a rule for speed-up or cleaner scripts found online: read them line by line, and turn down lines that weaken security, delete restore points, reset firmware settings, turn off indexing, wipe caches and logs, force-kill by name or download and run code. Because: 16 of 61 steps in one such script (https://github.com/ishandutta2007/speedupmac) are of that kind, and techwright had neither.

## 0.1.1 (2026-11-21)
- Fix: `backup --restore-test` that could not restore the file still printed `3-2-1 met` and exited 0. A failed restore now sets the verdict to `restore failed`, adds a `STOP` finding first and exits 2.
- README: verdicts, `admin_needed`, exit codes, what runs off Windows, tests, wiki link.

## 0.1.0 (2026-11-21)
- First release: hub skill `techwright` with references (troubleshoot, network with the CISA router checklist, backup, buying, homelab) and `tech.py` (net, disk, backup with `--restore-test`, health), all read-only.
- Eval suite of five cases with no-skill baselines.
