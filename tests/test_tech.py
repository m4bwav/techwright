import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import tech  # noqa: E402

WLAN = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Example Wi-Fi 7 Adapter
    State                  : connected
    SSID                   : HomeNet
    Radio type             : 802.11ax
    Band                   : 5 GHz
    Channel                : 36
    Receive rate (Mbps)    : 864.6
    Transmit rate (Mbps)   : 720.6
    Signal                 : 31%
"""

IPCONFIG = """
Windows IP Configuration


Unknown adapter Tailscale:

   IPv4 Address. . . . . . . . . . . : 100.64.0.5
   Default Gateway . . . . . . . . . :

Ethernet adapter Ethernet:

   Connection-specific DNS Suffix  . : lan
   IPv4 Address. . . . . . . . . . . : 192.168.1.42
   Subnet Mask . . . . . . . . . . . : 255.255.255.0
   Default Gateway . . . . . . . . . : fe80::1%7
                                       192.168.1.1
"""

PING_OK = """Ping statistics for 1.1.1.1:
    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 9ms, Maximum = 12ms, Average = 10ms"""
PING_DEAD = """Ping statistics for 1.1.1.1:
    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss),"""
PING_UNREACHABLE = """Reply from 192.168.1.42: Destination host unreachable.
Reply from 192.168.1.42: Destination host unreachable.
Reply from 192.168.1.42: Destination host unreachable.
Request timed out.

Ping statistics for 1.1.1.1:
    Packets: Sent = 4, Received = 3, Lost = 1 (25% loss),"""
PING_POSIX = "4 packets transmitted, 4 received, 0% packet loss, time 3004ms\nrtt min/avg/max/mdev = 9.1/10.5/12.0/1.0 ms"

OK = {"loss_pct": 0.0, "avg_ms": 5.0}
DEAD = {"loss_pct": 100.0, "avg_ms": None}


class EveryCommandHasAHelpLine(unittest.TestCase):
    def test_help_explains_each_command(self):
        import re
        import subprocess
        for group in ([], None):
            if group is None:
                continue
            r = subprocess.run([sys.executable, "-X", "utf8", tech.__file__, *group, "--help"], capture_output=True, text=True, encoding="utf-8")
            part = r.stdout.split("positional arguments:", 1)[1]
            names = re.sub(r"\s", "", re.search(r"\{([^}]*)\}", part).group(1)).split(",")
            self.assertGreater(len(names), 2)
            for name in names:
                self.assertRegex(part, r"(?m)^    %s(?: \([^)]*\))?(?:  +\S| *\n {10,}\S)" % re.escape(name), name)


class Parsers(unittest.TestCase):
    def test_wlan(self):
        w = tech.parse_wlan_interfaces(WLAN)[0]
        self.assertEqual(w["state"], "connected")
        self.assertEqual(w["channel"], "36")
        self.assertEqual(w["signal_pct"], 31)

    def test_gateway_skips_empty_and_ipv6(self):
        self.assertEqual(tech.parse_ipconfig_gateways(IPCONFIG),
                         [("Ethernet adapter Ethernet", "192.168.1.42", "192.168.1.1")])

    def test_ping(self):
        self.assertEqual(tech.parse_ping(PING_OK), {"loss_pct": 0.0, "avg_ms": 10.0})
        self.assertEqual(tech.parse_ping(PING_DEAD)["loss_pct"], 100.0)
        # Windows counts "unreachable" as received; nothing got through
        self.assertEqual(tech.parse_ping(PING_UNREACHABLE), {"loss_pct": 100.0, "avg_ms": None})
        self.assertEqual(tech.parse_ping(PING_POSIX), {"loss_pct": 0.0, "avg_ms": 10.5})


class Verdicts(unittest.TestCase):
    def test_ladder(self):
        self.assertEqual(tech.net_verdict(None, None, DEAD, DEAD, False)[0], "no-link")
        self.assertEqual(tech.net_verdict(None, "g", DEAD, DEAD, False)[0], "local-network")
        self.assertEqual(tech.net_verdict(None, "g", OK, DEAD, False)[0], "isp")
        self.assertEqual(tech.net_verdict(None, "g", OK, OK, False)[0], "dns")
        self.assertEqual(tech.net_verdict(None, "g", OK, OK, True), ("ok", []))

    def test_router_that_ignores_ping(self):
        v, adv = tech.net_verdict(None, "g", DEAD, OK, True)
        self.assertEqual(v, "ok")
        self.assertIn("ignores ping", adv[0])

    def test_wifi_details_held_back(self):
        import types
        text = "Network shell commands need location permission to access WLAN information."
        saved = (tech.IS_WIN, tech.run, tech.socket)
        tech.IS_WIN = True
        tech.run = lambda cmd, timeout=20: (0, text if cmd[0] == "netsh" else IPCONFIG if cmd[0] == "ipconfig" else PING_OK)
        tech.socket = types.SimpleNamespace(getaddrinfo=lambda *a: [])
        try:
            r = tech.cmd_net(None)
        finally:
            tech.IS_WIN, tech.run, tech.socket = saved
        self.assertEqual(r["verdict"], "ok")
        self.assertTrue(any("location" in a for a in r["advice"]))

    def test_weak_signal_advice(self):
        wifi = tech.parse_wlan_interfaces(WLAN)[0]
        v, adv = tech.net_verdict(wifi, "g", OK, OK, True)
        self.assertEqual(v, "ok")
        self.assertTrue(any("weak" in a for a in adv))


class Disk(unittest.TestCase):
    def test_admin_needed(self):
        rows, f, admin = tech.disk_findings({"disks": [{"DeviceId": "0", "FriendlyName": "SSD",
                                             "HealthStatus": "Healthy", "Size": 2e12}],
                                             "reliability": "ADMIN"})
        self.assertTrue(admin)
        self.assertEqual(f, [])
        self.assertEqual(rows[0]["size_gb"], 2000)

    def test_stop_findings(self):
        data = {"disks": [{"DeviceId": "1", "FriendlyName": "HDD", "HealthStatus": "Warning"}],
                "reliability": {"DeviceId": "1", "Wear": 85, "Temperature": 72,
                                "ReadErrorsUncorrected": 3, "WriteErrorsUncorrected": 0}}
        _, f, admin = tech.disk_findings(data)
        self.assertFalse(admin)
        self.assertEqual(sum(x.startswith("STOP") for x in f), 2)
        self.assertTrue(any("worn" in x for x in f) and any("airflow" in x for x in f))


class Backup(unittest.TestCase):
    def test_nothing_configured(self):
        t, f, a = tech.backup_table({})
        self.assertEqual(t["verdict"], "gaps")
        self.assertTrue(any("off-site" in x for x in f))

    def test_full_321(self):
        t, f, a = tech.backup_table({"filehistory": True, "onedrive": True, "wbadmin": "ADMIN"})
        self.assertEqual(t["verdict"], "3-2-1 met")
        self.assertTrue(a)

    def test_file_history_states(self):
        self.assertIs(tech.fh_state(tech.FH_NOT_CONFIGURED, -1), False)
        self.assertIsNone(tech.fh_state(0x80040300, -1))  # corrupt configuration
        self.assertEqual([tech.fh_state(0, s) for s in (0, 1, 2, 3, 9)], [False, False, True, True, None])
        self.assertIn(tech.file_history_on(), (True, False, None))  # the live call never raises
        _, f, _ = tech.backup_table({"filehistory": None})
        self.assertTrue(any("could not be read" in x for x in f))

    def test_restore_pass_and_differs(self):
        import tempfile
        d = tempfile.mkdtemp()
        b, o = os.path.join(d, "b.txt"), os.path.join(d, "o.txt")
        open(b, "w").write("same")
        open(o, "w").write("same")
        self.assertEqual(tech.restore_test(b, o)["restore_test"], "pass")
        open(o, "w").write("changed")
        self.assertEqual(tech.restore_test(b, o)["restore_test"], "differs")
        self.assertEqual(tech.restore_test(os.path.join(d, "missing"))["restore_test"], "fail")

    def test_failed_restore_overrides_verdict_and_exit(self):
        # 0.1.0 printed "3-2-1 met" and exited 0 when the restore test could not find the file
        import contextlib
        import io
        import tempfile
        saved = (tech.IS_WIN, tech.run, tech.file_history_on)
        tech.IS_WIN, tech.file_history_on = True, lambda: True
        tech.run = lambda cmd, timeout=20: (0, '{"onedrive": true, "wbadmin": "x"}')
        try:
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                code = tech.main(["backup", "--json", "--restore-test",
                                  os.path.join(tempfile.mkdtemp(), "missing.txt")])
        finally:
            tech.IS_WIN, tech.run, tech.file_history_on = saved
        self.assertEqual(code, 2)
        self.assertIn('"verdict": "restore failed"', buf.getvalue())
        self.assertIn("STOP: restore test failed", buf.getvalue())


class Health(unittest.TestCase):
    def test_events_and_defender(self):
        f = tech.health_findings({"events": [{"key": "disk, 7", "Count": 3}, {"key": "Other, 1", "Count": 9}],
                                  "defender": {"RealTimeProtectionEnabled": False, "AntivirusSignatureAge": 12}})
        self.assertEqual(len(f), 3)
        self.assertIn("STOP", f[0])

    def test_store_app_failures_are_not_windows_update(self):
        ev = [{"key": tech.WU_FAILED, "Count": 10}]
        f = tech.health_findings({"events": ev, "store_app_failures": 10})
        self.assertEqual(len(f), 1)
        self.assertIn("Store app", f[0])
        f = tech.health_findings({"events": ev, "store_app_failures": 7})
        self.assertIn("x3: Windows Update installs failing", f[1])
        self.assertEqual(len(tech.health_findings({"events": ev})), 1)

    def test_warning_level_disk_and_whea_events_are_read(self):
        for ident in ("51,153", "17,19,47", "Level=3"):
            self.assertIn(ident, tech.HEALTH_PS)
        for key in ("disk, 51", "disk, 153", "Microsoft-Windows-WHEA-Logger, 17",
                    "Microsoft-Windows-WHEA-Logger, 19", "Microsoft-Windows-WHEA-Logger, 47"):
            self.assertEqual(len(tech.health_findings({"events": [{"key": key, "Count": 1}]})), 1, key)


if __name__ == "__main__":
    unittest.main()
