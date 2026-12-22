# Wi-Fi, internet and router

## Diagnose with `tech.py net`
The ladder splits the fault: no gateway -> link (cable, Wi-Fi association); router does not answer -> local network; router answers, internet does not -> ISP or modem; IP works, names do not -> DNS. A router that ignores ping while the internet answers is fine. Windows counts "Destination host unreachable" as a reply, so a plain `ping` can say 0% loss with nothing reached; `net` counts those as lost. Loss or lag to your own router means Wi-Fi or cable trouble, not the ISP.

Microsoft's own first steps (https://support.microsoft.com/en-us/windows/experience/connectivity-networking/fix-wi-fi-connection-issues-in-windows, checked 2026-12-21): Wi-Fi on, Airplane mode off, forget the network and reconnect, power-cycle modem and router, try the other band.

## Better Wi-Fi
- Router high, central, in the open; not in a cabinet or on the floor.
- 5/6 GHz for speed near the router; 2.4 GHz for range through walls.
- Weak signal (under ~40%) in a room you use: a mesh system with wired backhaul beats a plug-in extender, which halves speed.
- ISP combo box plus your own router: put the ISP box in bridge mode so there is one router (double NAT breaks games and calls).
- Speed tests: test wired at the router first; if wired is fine, the problem is Wi-Fi.

## Router hardening checklist
From CISA "Home Network Security" (https://www.cisa.gov/news-events/news/home-network-security, now marked archived) and the FBI notice of 2026-04-07 on hijacked home routers (https://www.ic3.gov/PSA/2026/PSA260407), both checked 2026-12-21:
1. Turn on automatic firmware updates; replace routers that no longer get them.
2. Change the default admin username and password; use a strong, unique Wi-Fi password.
3. Use WPA3 (WPA2-AES if a device cannot do WPA3); never WEP or open.
4. Turn off WPS, UPnP and remote management unless something needs them.
5. Keep the router firewall on; remove unused services.
6. Put guests and smart-home devices on a guest or IoT network.
7. Look at the DNS servers in the router settings. The 2026 campaign changed them to read traffic: they should be the ISP's or ones the owner chose. Take certificate warnings in a browser or mail app seriously.

Wi-Fi details missing from `net` on a PC that is on Wi-Fi: Windows 11 24H2 and later hide them until location access is on (Settings > Privacy & security > Location); being admin does not help.

Router setting changes need a yes, and the owner should know the admin password before anything is changed. Account and device security beyond the router belongs to shieldwright.
