# Research

Related: [SKILL.md](skills/techwright/SKILL.md).

Refresh log for the evergreen unit. First pass: [ai-docs/research/2026-11-21-research-pass.md](ai-docs/research/2026-11-21-research-pass.md). Related: [CHANGELOG.md](CHANGELOG.md), [LEARNINGS.md](LEARNINGS.md), [TESTS.md](TESTS.md).

## Current understanding (2026-12-21)

- Windows `ping` counts "Destination host unreachable" as received. A 0% loss line alone proves nothing.
- File History has no WMI class on the Windows 11 PC tested. Its state comes from the COM interface `IFhConfigMgr` (fhcfg.h).
- Early signs of a failing drive or slot are logged as warnings (disk 51 and 153, WHEA 17, 19 and 47), not errors.
- Windows Update event 20 covers Store apps as well as Windows.
- Memory prices push PC prices up into 2027. Windows 10 consumer updates run to 2027-10-12. The FCC router rule is about new models, not ones already approved.

## Open questions

- Does `file_history_on` say True on a PC with File History running? Only the "never set up" answer was seen live.
- Do both Windows 11 releases on sale print the same location message from `netsh wlan`? The text was not seen on the test PC.
- Will the FCC turn the router update waiver into a rule before 2029-01-01?

## Search plan

Subject:

- Microsoft KB notes for the month's Windows update, known issues section; Windows 10 ESU page; Learn page on disk errors.
- FCC public notices on routers (ET Docket 21-232); FBI IC3 notices on home routers.
- `RAM SSD price outlook`, with IDC, Omdia or TrendForce named.

Tooling:

- fhcfg.h in microsoft/win32metadata; changes to `netsh wlan`; releases of Restic, Kopia and Tailscale.

Practice:

- Backblaze pages on what is backed up; CISA and NCSC home router guidance.

Testing:

- Run every tech.py command live on the refresh PC and read the raw events behind each finding.

### R-20270102-1 · 2027-01-02 · One slow site: which part of the way takes the time
- Summary: the method is from Chris Sanders, Practical Packet Analysis, 3rd ed., 2017, ch. 10 and 11: a busy server still answers a connection request at once, so a slow answer there belongs to the way in between and a late first byte to the server; an old address, a hosts file entry or one silent server behind a page explain many "the site is broken" calls. The book reads this from a capture; a timed connection gives the same split without one.
- Tested in Linux network namespaces with one planted fault at a time (delay, loss, slow server, slow body, slow or filtering DNS, hosts file, old address, dead part, closed port and so on): 24 of 24 causes named. Random mixtures of four delays: 35 of 40 on the first version, where a long way was called a slow download, since a page needs more trips on a long way. With those trips counted to the way, 40 of 40 on a fresh draw. The truth there is the planted delay that costs most, with the same count of trips.
- Against curl's timer on 15 home pages: median difference 0 ms for the way there and back, 1 ms for the first byte. On the first version it was 46 ms, because requests waited for an acknowledgment (TCP_NODELAY was off).
- Second check, before the release: 14 odd web servers on one PC and 16 more planted faults. The first version said "ok" for a redirect circle, a 3 s redirect, three kinds of page that break off and a first answer after 4 s, and took a blocker's 0.0.0.0 for an old address. All are named now. Packet loss of 4 and 8 percent still gives "ok" (a remark at most), 15 and 40 percent are named. On Windows a certificate can fail here while the browser takes it, because Windows fetches missing parts of the chain only for programs that use its own check; the advice says so.
- Limits: it times one moment from one PC. A slow browser, extension or antivirus shows only as "quick from here". Limits for "slow" (0.5 s lookup, 0.25 s way, 1 s server, 1 s download) are our choice.
- Track: subject
- Sources: the book above, paraphrased; RFC 6298 (first resend after one second), RFC 6928 (about 14 KB at the start)
- Magnitude: 0.3
- Applied: scripts/onesite.py, scripts/tech.py, references/network.md, SKILL.md

### R-20270101-2 · 2027-01-01 · Reading a drive that fails
- Summary: the order (healthy areas first, edges, then retries, a map file kept, work on the image) from Bruce Nikkel, Practical Forensic Imaging, 2016, ch. 5 and 6, checked against the manual of ddrescue 1.30. The manual adds: never repair a file system on a drive with I/O errors, do not mount it, better not under Windows, every start may be the last. Rehearsed with `--test-mode` in Linux: eight ext4 images of 400 MB with 300 files and about 40 bad places. Seven mounted; 17 to 33 files were spoiled with their full size, a plain copy gave no error, and the fill mark named all of them and no other. The eighth did not mount until a copy was repaired. A disk image with two partitions worked through `losetup -rP`. Again with real read errors (a device-mapper `error` target under ddrescue, `-n`, then `-d -r3`): two ext4 and three NTFS images of 400 MB, 41 or 42 bad places each. The mark named all 13 to 20 spoiled files and no other; on one NTFS image 4 more files gave only an I/O error and were missing from the copy; ext4 with an open journal refused `-o ro` on a read-only loop device and opened with `ro,noload`. Not tried: a real drive, PhotoRec.
- Track: subject
- Sources: https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html, https://www.system-rescue.org/Detailed-packages-list/
- Magnitude: 0.3
- Applied: references/failing-drive.md, backup.md

### R-20270101-1 · 2027-01-01 · One bad item among many: half off, the rest on
- Summary: simulated 4,000 lists of 8 to 120 items. With one bad item both ways of halving find it. With two that only fail together, "half off, everything else on" named a guilty one every time in the same number of tries; "half on, everything else off" named a guilty one in 12% of the lists and an innocent one in the rest. Microsoft's clean boot steps use the second way; VS Code's extension bisect uses the first and begins with everything off.
- Track: subject
- Sources: https://support.microsoft.com/en-us/topic/how-to-perform-a-clean-boot-in-windows-da2f9573-6eec-00ad-2f8a-a97a1807f3dd, https://code.visualstudio.com/blogs/2021/02/16/extension-bisect; the idea of halving from Andreas Zeller, Why Programs Fail, 2nd ed., ch. 13
- Magnitude: 0.2
- Applied: troubleshoot.md

### R-20261221-1 · 2026-12-21 · Four tech.py probes gave wrong answers when run live
- Summary: A ping to an unused address on the home network printed "Destination host unreachable" and 0% loss, and the ladder believed it. The File History WMI namespace answers "Invalid namespace", so File History was never counted. The health query read levels 1 and 2 only, while disk 51 and 153 and corrected WHEA events are warnings. All 10 Windows Update event 20 entries of the week were Store apps (0x80073D02 in the ones read, app in use), reported as Windows Update failing.
- Track: testing
- Sources: live runs on Windows 11 build 26300 · https://learn.microsoft.com/en-us/troubleshoot/windows-server/backup-and-storage/troubleshoot-data-corruption-and-disk-errors · https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/FhCfg.h
- Magnitude: 0.6
- Applied: tech.py `parse_ping`, `net_verdict`, `file_history_on`, `health_findings`, five new tests, troubleshoot.md, network.md

### R-20261221-2 · 2026-12-21 · Wi-Fi details need location access since Windows 11 24H2
- Summary: Without consent to precise location, `WlanQueryInterface` for the current connection returns access denied, so `netsh wlan show interfaces` cannot show signal or channel. Running as admin does not help.
- Track: tooling
- Sources: https://learn.microsoft.com/en-us/windows/win32/nativewifi/wi-fi-access-location-changes · https://www.elevenforum.com/t/netsh-wlan-query-access-is-denied.45302/
- Magnitude: 0.3
- Applied: advice line in `net`, network.md. The forum thread was read through search results only.

### R-20261221-3 · 2026-12-21 · Buying: memory prices, Windows 10, routers
- Summary: IDC forecasts PC shipments down another 11.2% in 2027 as memory costs squeeze makers and push cheap machines out. Search results also gave an IDC price rise of 15.7% for 2027; that figure was not on the part of the page that could be read, so it is not used. Microsoft extended consumer Windows 10 security updates to 2027-10-12. Since 2026-03-23 the FCC approves no new consumer routers made abroad without a special approval; models approved earlier may get firmware updates at least until 2029-01-01.
- Track: subject
- Sources: https://www.windowscentral.com/hardware/idc-analyst-forecast-global-pc-sales-2027-2028 · https://www.microsoft.com/en-us/windows/extended-security-updates · https://docs.fcc.gov/public/attachments/DA-26-454A1.txt
- Magnitude: 0.4
- Applied: market notes in buying.md. The FCC FAQ page returned 403.

### R-20261221-4 · 2026-12-21 · Routers, backups and moved links
- Summary: The CISA home network page is now marked archived. The FBI notice of 2026-04-07 describes home routers whose DNS settings were changed to read traffic. Backblaze Personal is reported to skip folders synced by OneDrive, Dropbox and others; its help page of 2026-10-12 still says it takes all data, and its blog post on the subject returned 503. Microsoft, Tailscale and Cloudflare pages cited here moved.
- Track: practice
- Sources: https://www.cisa.gov/news-events/news/home-network-security · https://www.ic3.gov/PSA/2026/PSA260407 · https://www.backblaze.com/computer-backup/docs/supported-backup-data · https://www.tomshardware.com/uk/software/cloud-storage/backblaze-redefines-unlimited-while-users-discover-its-not-backing-up-dropbox-and-onedrive-service-changes-could-signal-shift-away-from-home-backups
- Magnitude: 0.3
- Applied: network.md, backup.md, homelab.md

## R-001 2026-11-21 first pass
Windows network probes (netsh wlan, ping ladder, nslookup), Get-PhysicalDisk health, File History/OneDrive/wbadmin detection, critical event IDs, CISA router guidance, Backblaze 3-2-1, Tailscale and Cloudflare for homelab access. NSA, FCC and PCPartPicker pages returned 403 to WebFetch and are named without URLs.
