"""tech.py site: the parts that need no network, and whole checks against small servers on this machine."""
import http.server
import io
import json
import os
import socket
import struct
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import onesite  # noqa: E402
import tech  # noqa: E402

V4 = socket.AF_INET


class Server(http.server.BaseHTTPRequestHandler):
    think = 0.0
    status = 200
    page = b"<html>hello</html>"
    location = None
    slow_body = 0.0

    def do_GET(self):
        time.sleep(self.think)
        if self.location and self.path != "/end":
            self.send_response(302)
            self.send_header("Location", self.location)
            self.end_headers()
            return
        self.send_response(self.status)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        try:
            for i in range(10):
                self.wfile.write(self.page if i == 0 else b" ")
                time.sleep(self.slow_body / 10)
        except OSError:  # the check hangs up after the first byte of its later rounds
            pass

    def log_message(self, *a):
        pass


class WholeCheck(unittest.TestCase):
    def serve(self, **kw):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("S", (Server,), kw))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def check(self, port, **kw):
        with mock.patch.object(onesite, "hosts_entry", return_value=None), mock.patch.object(onesite.urllib.request, "getproxies", return_value={}):
            return onesite.check("http://127.0.0.1:%d/" % port, kw.pop("timeout", 5), **kw)

    def test_a_quick_site_points_at_the_browser(self):
        r = self.check(self.serve())
        self.assertEqual(r["verdict"], "ok")
        self.assertIn("browser", r["advice"][0])
        self.assertEqual(r["numbers"]["status"], 200)

    def test_a_server_that_thinks_long_is_named(self):
        r = self.check(self.serve(think=1.2))
        self.assertEqual(r["verdict"], "server")
        self.assertGreater(r["numbers"]["seconds"]["server"], 1.1)

    def test_a_slow_body_is_the_download(self):
        self.assertEqual(self.check(self.serve(slow_body=1.6))["verdict"], "download")

    def test_a_server_that_never_answers(self):
        r = self.check(self.serve(think=3), timeout=0.6)
        self.assertEqual(r["verdict"], "server")
        self.assertIn("gives no answer", r["advice"][0])

    def test_errors_of_the_server(self):
        self.assertEqual(self.check(self.serve(status=503))["verdict"], "server")
        r = self.check(self.serve(status=404))
        self.assertEqual(r["verdict"], "ok")
        self.assertIn("404", " ".join(r["findings"]))

    def test_redirects_are_followed_and_a_circle_ends(self):
        r = self.check(self.serve(location="/end"))
        self.assertTrue(r["site"].endswith("/end"))
        self.assertIn("1 redirect ", r["findings"][0])
        r = self.check(self.serve(location="/"))
        self.assertEqual(r["verdict"], "server")
        self.assertIn("circle", r["advice"][0])
        r = self.check(self.serve(location="javascript:x"))
        self.assertEqual(r["verdict"], "server")
        self.assertIn("cannot be opened", r["advice"][0])

    def test_a_page_that_ends_too_early(self):
        for extra, want in ((40000, "download"), (0, "ok")):
            def do_GET(h):
                h.send_response(200)
                h.send_header("Content-Type", "text/html")
                h.send_header("Content-Length", str(9000 + extra))
                h.end_headers()
                h.wfile.write(b"x" * 9000)
            r = self.check(self.serve(do_GET=do_GET))
            self.assertEqual(r["verdict"], want)
            self.assertEqual("9000 of 49000 bytes" in " ".join(r["findings"]), bool(extra))

    def test_a_closed_port_at_home(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        r = self.check(port, timeout=3)
        self.assertEqual(r["verdict"], "no-answer")
        self.assertIn("own network", r["advice"][0])

    def test_servers_the_page_needs(self):
        port = self.serve(page=b'<script src="https://cdn.test/a.js"></script><img src=//ads.test/x.png>')
        ok, gone = (0.01, [(V4, "127.0.0.1")], None), (0.01, [], OSError("no"))
        # a name that public DNS still knows is held back here; one that nobody knows is dead for every visitor
        for ads, out, want in (((0.01, [(V4, "0.0.0.0")], None), None, "ok"), (gone, ["203.0.113.9"], "parts-missing"), (gone, None, "parts-missing"), (gone, [], "ok")):
            look = {"cdn.test": (0.01, [(V4, "0.0.0.0")], None), "ads.test": ads}
            with mock.patch.object(onesite, "lookup", side_effect=lambda h, p: look.get(h, ok)), mock.patch.object(onesite, "outside_lookup", return_value=out):
                r = self.check(port)
            self.assertEqual(r["verdict"], want)
            self.assertIn("ads.test", " ".join(r["findings"]))
        with mock.patch.object(onesite, "lookup", side_effect=AssertionError):
            self.assertRaises(AssertionError, self.check, port)
        self.assertEqual(self.check(port, parts=False)["numbers"]["parts"], [])

    def test_lost_packets_need_a_second_round(self):
        port = self.serve()
        for rounds, want in (([(0.01, 1, 5), (0.01, 0, 5)], "ok"), ([(0.01, 2, 5), (0.01, 2, 5)], "packet-loss")):
            with mock.patch.object(onesite, "path_time", side_effect=rounds):
                r = self.check(port)
            self.assertEqual(r["verdict"], want)
            self.assertIn("of 10 connections", " ".join(r["findings"]))

    def test_packets_lost_to_other_hosts_only(self):
        for site, ctl, want in ((0, 2, "ok"), (1, 2, "packet-loss"), (0, 3, "packet-loss")):
            with mock.patch.object(onesite, "path_time", side_effect=[(.01, 0, 5), (.01, site, 5)]), mock.patch.object(onesite, "private", return_value=False), \
                    mock.patch.object(onesite, "controls", return_value=(.01, ctl, 6)):
                r = self.check(self.serve())
            self.assertEqual(r["verdict"], want)
            self.assertIn("%s of 10 connections to the site and %d of 6 to other hosts" % (site or "None", ctl), " ".join(r["findings"]))


class Notes(unittest.TestCase):
    """What the check says beside the verdict, with every connection and page load made up."""
    V6 = socket.AF_INET6
    page = {"connect": .01, "tls": .01, "first": .05, "status": 200, "location": None, "type": "text/html", "download": .1, "bytes": 1000, "html": ""}

    def check(self, addrs=None, tries=None, loads=None, entry=None, proxies=None, path=.02, url="https://shop.test/", **kw):
        addrs = addrs or [(V4, "203.0.113.1")]
        tries = tries or {}
        conn = lambda fam, a, port, timeout: (.01, None, tries[a]) if a in tries else (.01, mock.Mock(), "ok")
        seq = iter(loads or [])
        with mock.patch.object(onesite, "lookup", kw.pop("lookup", lambda h, p: (.01, addrs, None))), mock.patch.object(onesite, "connect", conn), \
                mock.patch.object(onesite, "load", lambda *a, **k: dict(self.page, **next(seq, {}))), mock.patch.object(onesite, "hosts_entry", return_value=entry), \
                mock.patch.object(onesite, "path_time", return_value=(path, 0, 5)), mock.patch.object(onesite, "controls", return_value=(.01, 0, 6)), \
                mock.patch.object(onesite.urllib.request, "getproxies", return_value=proxies or {}), mock.patch.object(onesite.urllib.request, "proxy_bypass", return_value=False):
            r = onesite.check(url)
        return r, " ".join(r["findings"] + r["advice"])

    def test_addresses_that_do_not_answer(self):
        two = [(self.V6, "2001:db8::1"), (V4, "203.0.113.1"), (V4, "203.0.113.2")]
        r, text = self.check(two, {"2001:db8::1": "silent"})
        self.assertIn("IPv6 address does not answer", text)
        self.assertNotIn("IPv6", self.check(two, {"2001:db8::1": "no-route"})[1])  # a PC without IPv6 is no fault
        self.assertIn("1 of 2 IPv4 addresses", self.check(two, {"203.0.113.2": "refused"})[1])
        self.assertEqual(r["verdict"], "ok")

    def test_hosts_file_and_proxy_are_told_on_a_working_site(self):
        self.assertIn("sends shop.test to 203.0.113.1", self.check(entry="203.0.113.1")[1])
        text = self.check(proxies={"https": "http://me:secret@10.0.0.1:3128"})[1]
        self.assertIn("10.0.0.1:3128", text)
        self.assertNotIn("secret", text)

    def test_one_failed_try_is_not_the_verdict(self):
        r, text = self.check(loads=[{"where": "server", "error": "no answer"}, {}])
        self.assertEqual(r["verdict"], "ok")
        self.assertIn("first try failed (no answer)", text)

    def test_certificate_hints(self):
        for err, want in (("certificate has expired", "clock"), ("self-signed certificate", "antivirus"), ("unable to get local issuer certificate", "opens it without a warning")):
            r, text = self.check(loads=[{"where": "certificate", "error": err}])
            self.assertEqual(r["verdict"], "certificate")
            self.assertIn(want, text)

    def test_the_middle_of_three_waits_counts(self):
        r, _ = self.check(loads=[{"first": 4.0}, {"first": .1}, {"first": .2}])
        self.assertEqual(r["numbers"]["seconds"]["server"], .18)
        self.assertEqual(r["verdict"], "server")  # the visitor waited those 4 seconds all the same
        self.assertIn("The first answer took 4.0 s, the next 100 ms and 200 ms", r["advice"][0])
        self.assertEqual(self.check(loads=[{"first": .9}, {"first": .1}, {"first": .2}])[0]["verdict"], "ok")

    def test_a_slow_redirect_is_the_server(self):
        r, _ = self.check(loads=[{"status": 302, "location": "/home", "first": 3.0}])
        self.assertEqual(r["verdict"], "server")
        self.assertIn("from https://shop.test/ to https://shop.test/home", r["advice"][0])

    def test_a_blocker_for_the_site_itself(self):
        for a in ("0.0.0.0", "127.0.0.1"):
            r, text = self.check([(V4, a)], {a: "refused"})
            self.assertEqual(r["verdict"], "dns")
            self.assertIn("blocker", text)
        self.assertFalse(onesite.sinkhole("127.0.0.1.example") or onesite.sinkhole("10.0.0.1"))

    def test_plain_http_when_no_scheme_was_given(self):
        def conn(fam, a, port, timeout):
            return (.01, mock.Mock(), "ok") if port == 80 else (.01, None, "refused")
        for given, want in (("shop.test", "http://shop.test/"), ("https://shop.test", None)):
            with mock.patch.object(onesite, "lookup", return_value=(.01, [(V4, "203.0.113.1")], None)), mock.patch.object(onesite, "connect", conn), \
                    mock.patch.object(onesite, "load", lambda *a, **k: dict(self.page)), mock.patch.object(onesite, "hosts_entry", return_value=None), \
                    mock.patch.object(onesite, "path_time", return_value=(.02, 0, 5)), mock.patch.object(onesite, "controls", return_value=(.01, 0, 6)), \
                    mock.patch.object(onesite, "outside_lookup", return_value=[]):
                r = onesite.check(given)
            self.assertEqual((r["verdict"], r["site"]), ("ok", want) if want else ("refused", "shop.test"))

    def test_plain_http_when_the_secure_part_fails(self):
        fail = {"where": "tls", "error": "handshake failure"}
        self.assertEqual(self.check(loads=[fail, fail])[0]["verdict"], "server")  # https was asked for
        r, text = self.check(loads=[fail, fail], url="shop.test")
        self.assertEqual((r["verdict"], r["site"]), ("ok", "http://shop.test/"))
        self.assertIn("plain http", text)

    def test_one_lost_lookup_is_asked_again(self):
        got = iter([(5.0, [], OSError("try again"))])
        r, text = self.check(lookup=lambda h, p: next(got, (.01, [(V4, "203.0.113.1")], None)))
        self.assertIn("first lookup of shop.test failed", text)
        self.assertEqual(r["verdict"], "dns")
        self.assertEqual(r["numbers"]["seconds"]["lookup"], 5.01)

    def test_trips_of_a_long_way_are_not_the_download(self):
        r, _ = self.check(loads=[{"download": 1.5, "bytes": 300000}], path=.4)
        self.assertEqual(r["verdict"], "way-to-site")
        self.assertEqual(r["numbers"]["seconds"]["download"], 0)
        self.assertEqual(self.check(loads=[{"download": 3.5, "bytes": 300000}], path=.2)[0]["verdict"], "download")

    def test_time_lost_in_redirects(self):
        r, text = self.check(loads=[{"status": 301, "location": "https://www.shop.test/", "connect": .5, "tls": .5, "first": .5}])
        self.assertIn("1 redirect before the page (1.5 s lost)", text)
        self.assertEqual(r["site"], "https://www.shop.test/")

    def test_other_servers_that_are_far_away(self):
        html = '<script src="https://far.test/a.js"></script>'
        for times, want in (((.7, .7), "parts-slow"), ((1.1, .05), "ok")):  # twice slow is the way, once is a lost packet
            seq = iter(times)
            with mock.patch.object(onesite, "connect", lambda *a: (next(seq), mock.Mock(), "ok")), mock.patch.object(onesite, "lookup", return_value=(.01, [(V4, "203.0.113.1")], None)):
                part = onesite.check_part(("far.test", 443))
            with mock.patch.object(onesite, "check_part", return_value=part):
                r, text = self.check(loads=[{"html": html}])
            self.assertEqual(r["verdict"], want)
            self.assertEqual("far.test 700 ms" in text, want == "parts-slow")

    def test_slow_lookups_of_the_other_servers(self):
        html = "".join('<script src="https://p%d.test/a.js"></script>' % i for i in range(25))
        slow = lambda h, p: (.7 if h in ("p3.test", "p4.test") else .01, [(V4, "203.0.113.1")], None)
        r, text = self.check(loads=[{"html": html}], lookup=slow)
        self.assertEqual(r["verdict"], "dns")
        self.assertIn("2 of 20 other servers", text)
        self.assertIn("first 20 of 25", text)


class Path(unittest.TestCase):
    def test_a_connection_that_needed_a_second_try_counts_as_lost(self):
        for took, want in (((.1, .1, 1.2, .1, .1), (.1, 1, 5)), ((.1, .3, .1, .1, .1), (.1, 0, 5)), ((None,) * 5, (None, 5, 5)), ((.1, None, .1, .1, .1), (.1, 1, 5))):
            seq = iter(took)
            def conn(*a):
                t = next(seq)
                return (t or 5, mock.Mock() if t else None, "ok" if t else "silent")
            with mock.patch.object(onesite, "connect", conn):
                self.assertEqual(onesite.path_time(V4, "203.0.113.1", 443, 5), want)

    def test_requests_leave_at_once(self):
        sock = mock.Mock()
        sock.makefile.return_value = io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nhi")
        with mock.patch.object(onesite, "connect", return_value=(.01, sock, "ok")):
            r = onesite.load("http", "shop.test", 80, "/", V4, "203.0.113.1", 5, True)
        self.assertEqual((r["status"], r["bytes"]), (200, 2))
        sock.setsockopt.assert_any_call(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


class Verdicts(unittest.TestCase):
    def test_the_part_that_costs_most_is_named(self):
        fast = (0.01, 0, 6)
        for t, ctl, size, want in (({"lookup": .1, "path": .02, "server": .1, "download": .1}, fast, 0, "ok"),
                                   ({"lookup": .9, "path": .02, "server": .1, "download": .1}, fast, 0, "dns"),
                                   ({"lookup": .1, "path": .6, "server": .1, "download": .1}, fast, 0, "way-to-site"),
                                   ({"lookup": .1, "path": .6, "server": .1, "download": .1}, (.5, 0, 6), 0, "your-line"),
                                   ({"lookup": .1, "path": .3, "server": 1.5, "download": .1}, fast, 0, "server"),
                                   ({"lookup": .1, "path": .3, "server": 1.5, "download": .1}, fast, 200000, "way-to-site"),
                                   ({"lookup": .1, "path": None, "server": .1, "download": 3}, None, 0, "download")):
            self.assertEqual(onesite.judge(t, ctl, size)[0], want, (t, ctl))

    def test_trips_for_a_page(self):
        self.assertEqual([onesite.rounds(n) for n in (0, 1000, 14600, 40000, 60000, 300000)], [0, 0, 0, 1, 2, 4])

    def test_nobody_takes_the_connection(self):
        pub, silent, refused = [(V4, "203.0.113.9")], [(5, None, "silent")], [(0, None, "refused")]
        ctl = (0.01, 0, 6)
        say = lambda tries, ctl=ctl, entry=None, fresh=None, addrs=pub: onesite.cannot_connect("shop.test", 443, addrs, tries, ctl, entry, 1)[0]
        with mock.patch.object(onesite, "outside_lookup", return_value=["203.0.113.9"]):
            self.assertEqual(say(silent), "no-answer")
            self.assertEqual(say(refused), "refused")
            self.assertEqual(say(silent, ctl=None), "your-line")
            self.assertEqual(say(silent, entry="203.0.113.9"), "hosts-file")
            self.assertEqual(say(silent, addrs=[(V4, "192.168.1.9")]), "no-answer")
        for works, want in ((mock.Mock(), "old-address"), (None, "no-answer")):
            with mock.patch.object(onesite, "outside_lookup", return_value=["203.0.113.10"]), mock.patch.object(onesite, "connect", return_value=(0.1, works, "ok")):
                self.assertEqual(say(silent), want)

    def test_a_name_nobody_finds(self):
        err = (0.1, [], OSError("no"))
        for host, fresh, ctl, www, want in (("shop.test", ["203.0.113.9"], None, err, "dns"), ("shop.test", [], None, err, "no-such-name"), ("shop.test", None, None, err, "your-line"),
                                            ("shop.test", None, (0.01, 0, 6), err, "no-such-name"), ("shop.test", [], None, (0.1, [(V4, "203.0.113.9")], None), "no-such-name")):
            with mock.patch.object(onesite, "lookup", side_effect=lambda h, p: www if h.startswith("www.") else err), mock.patch.object(onesite, "outside_lookup", return_value=fresh), \
                    mock.patch.object(onesite, "controls", return_value=ctl), mock.patch.object(onesite, "hosts_entry", return_value=None):
                r = onesite.check(host)
            self.assertEqual(r["verdict"], want)
            self.assertEqual("www.shop.test has an address" in r["advice"][0], www is not err)
            self.assertEqual("public DNS did not answer" in r["advice"][0], fresh is None and want == "no-such-name")

    def test_a_lost_question_to_public_dns_is_asked_again(self):
        sock = mock.MagicMock()
        sock.__enter__.return_value = sock
        for answers, want in (([socket.timeout(), b"x"], ["203.0.113.9"]), ([socket.timeout(), socket.timeout()], None)):
            sock.recv.side_effect = answers
            with mock.patch.object(onesite.socket, "socket", return_value=sock), mock.patch.object(onesite, "read_dns", return_value=["203.0.113.9"]):
                self.assertEqual(onesite.outside_lookup("shop.test"), want)


class Reading(unittest.TestCase):
    def test_addresses(self):
        for text, want in (("example.com", ("https", "example.com", 443, "/")), ("http://a.b/c d?x=1", ("http", "a.b", 80, "/c%20d?x=1")), ("192.168.1.20", ("http", "192.168.1.20", 80, "/")),
                           ("printer.local:631", ("http", "printer.local", 631, "/")), ("HTTPS://A.b:8443", ("https", "a.b", 8443, "/")), ("http://[::1]:81/", ("http", "::1", 81, "/")),
                           ("bücher.example", ("https", "xn--bcher-kva.example", 443, "/")), ("8.8.8.8", ("https", "8.8.8.8", 443, "/")), ("10.example.com", ("https", "10.example.com", 443, "/"))):
            self.assertEqual(onesite.split_url(text), want, text)
        for bad in ("", "   ", "ftp://a.b", "a.b:99999", "http://", "two words", "/path"):
            self.assertRaises(ValueError, onesite.split_url, bad)

    def test_hosts_file(self):
        text = "# 1.1.1.1 shop.test\n127.0.0.1 localhost\n 10.0.0.5\tcdn.test  Shop.Test # mine\n"
        self.assertEqual(onesite.hosts_entry("shop.test", text), "10.0.0.5")
        self.assertIsNone(onesite.hosts_entry("mine", text))
        self.assertIsNone(onesite.hosts_entry("op.test", text))

    def test_other_servers_of_a_page(self):
        html = ('<link rel="canonical" href="https://other.test/"><link rel="stylesheet" href="https://css.test/a.css"><a href="https://link.test">x</a>'
                '<img src="/own.png" srcset="https://img.test/1.png 1x, https://img.test/2.png 2x"><script src="http://js.test:8080/a.js"></script><iframe src="about:blank"></iframe>'
                '<img src="data:image/png;base64,xx"><script src="https://[broken"></script><script>')
        self.assertEqual(onesite.part_hosts(html, "https://me.test/x"), [("css.test", 443), ("img.test", 443), ("js.test", 8080)])

    def test_dns_answers(self):
        q = b"\4shop\4test\0" + struct.pack(">HH", 1, 1)
        head = lambda flags, n: struct.pack(">HHHHHH", 7, flags, 1, n, 0, 0)
        rec = lambda typ, data: b"\xc0\x0c" + struct.pack(">HHIH", typ, 1, 60, len(data)) + data
        self.assertEqual(onesite.read_dns(head(0x8180, 2) + q + rec(5, b"\1a\0") + rec(1, bytes([203, 0, 113, 9])), 7), ["203.0.113.9"])
        self.assertEqual(onesite.read_dns(head(0x8183, 0) + q, 7), [])
        for bad in (head(0x8182, 0) + q, head(0x8180, 1) + q, b"", b"\0\7"):
            self.assertIsNone(onesite.read_dns(bad, 7))
        self.assertIsNone(onesite.read_dns(head(0x8180, 0) + q, 8))

    def test_command(self):
        for argv, code in ((["site", "ftp://a.b"], 1), (["site", "a.b", "--timeout", "0"], 1), (["site", "a.b", "--timeout", "nan"], 1)):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(tech.main(argv), code)
            self.assertIn("error: site:", out.getvalue())
        with mock.patch.object(onesite, "check", side_effect=lambda *a: {"verdict": "ok", "numbers": {"a": 1}}):
            for argv, there in ((["site", "a.b"], False), (["site", "a.b", "--json"], True)):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(tech.main(argv), 0)
                self.assertEqual("numbers" in out.getvalue(), there)
        self.assertTrue(json.loads(out.getvalue()))


if __name__ == "__main__":
    unittest.main()
