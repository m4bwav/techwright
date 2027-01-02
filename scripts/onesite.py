"""One site is slow or will not load: which part of the way takes the time (`tech.py site`).

Follows the order a browser does: hosts file, name lookup, connection, TLS, request, first byte, download, and then
the other servers the page needs. Each part belongs to somebody: the lookup to your DNS, the connection to the line
in between (a busy server still answers it at once), the wait for the first byte to the server.

Method after Chris Sanders, Practical Packet Analysis (3rd ed.), ch. 10 and 11, without a capture: the same delays
can be timed from a plain connection. Reads only; it loads the page a few times, like a browser.
"""
import http.client
import math
import os
import random
import re
import socket
import ssl
import struct
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

CONTROLS = [("1.1.1.1", 443), ("8.8.8.8", 443)]  # two well connected hosts, for "is it the line or this site"
OUTSIDE_DNS = "1.1.1.1"  # asked only when the PC's own answer fails
SLOW = {"lookup": 0.5, "path": 0.25, "server": 1.0, "download": 1.0}  # seconds from which a part is named
MAX_BODY, MAX_BODY_SECONDS, MAX_PARTS = 3_000_000, 6.0, 20
UA = "Mozilla/5.0 (compatible; techwright site check)"


def split_url(text):
    """-> (scheme, host, port, path). Raises ValueError with words for the user."""
    text = text.strip()
    given = re.match(r"^([a-z][a-z0-9+.-]*)://", text, re.I)
    if given and given.group(1).lower() not in ("http", "https"):
        raise ValueError("only http and https addresses can be checked, not " + given.group(1))
    u = urllib.parse.urlsplit(text if given else "//" + text)
    try:
        host, port = u.hostname, u.port
    except ValueError as e:
        raise ValueError("cannot read this address: %s" % e)
    if not host or re.search(r"[\s/\\]", host):
        raise ValueError("no host name in %r: give something like example.com or http://192.168.1.20" % text)
    try:
        host = host.encode("idna").decode("ascii") if not host.isascii() else host
    except UnicodeError:
        raise ValueError("%r is no valid host name" % host)
    at_home = re.match(r"[\d.]+$", host) and private(host)
    scheme = given.group(1).lower() if given else ("https" if port in (443, 8443) or port is None and not at_home else "http")
    path = (u.path or "/") + ("?" + u.query if u.query else "")
    return scheme, host, port or (443 if scheme == "https" else 80), urllib.parse.quote(path, safe="/%?&=+:;,@!$'()*~#[]")


def hosts_file():
    if sys.platform == "win32":
        return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
    return "/etc/hosts"


def hosts_entry(host, text=None):
    """Address the hosts file gives this name, or None."""
    if text is None:
        try:
            with open(hosts_file(), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            return None
    for line in text.splitlines():
        parts = line.split("#")[0].split()
        if len(parts) > 1 and host.lower() in (p.lower().rstrip(".") for p in parts[1:]):
            return parts[0]
    return None


def lookup(host, port):
    """-> (seconds, [(family, address)], error). Order as the system gives it, no doubles."""
    t = time.perf_counter()
    try:
        info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as e:
        return time.perf_counter() - t, [], e
    took, out = time.perf_counter() - t, []
    for fam, _, _, _, addr in info:
        if fam in (socket.AF_INET, socket.AF_INET6) and (fam, addr[0]) not in out:
            out.append((fam, addr[0]))
    return took, out, None


def outside_lookup(host, server=None, timeout=3.0):
    """Asks a public DNS server for the IPv4 addresses, past the PC's cache and settings. -> list, [] for "no such name", None for no answer."""
    qid = random.randrange(65536)
    try:
        name = b"".join(bytes([len(p)]) + p for p in host.rstrip(".").encode("ascii").split(b"."))
        pkt = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + name + b"\0" + struct.pack(">HH", 1, 1)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.connect((server or OUTSIDE_DNS, 53))
            for last in (False, True):  # a lost packet gets one more try
                s.send(pkt)
                try:
                    return read_dns(s.recv(4096), qid)
                except (socket.timeout, TimeoutError):
                    if last:
                        return None
    except (OSError, ValueError, UnicodeError):
        return None


def read_dns(msg, qid):
    """IPv4 addresses in a DNS answer; [] when the name does not exist, None when it says nothing usable."""
    def skip(i):
        while True:
            n = msg[i]
            if n == 0:
                return i + 1
            if n >= 192:
                return i + 2
            i += n + 1
    try:
        rid, flags, qd, an = struct.unpack(">HHHH", msg[:8])
        if rid != qid or flags & 15 not in (0, 3):
            return None
        i, out = 12, []
        for _ in range(qd):
            i = skip(i) + 4
        for _ in range(an):
            i = skip(i)
            typ, _, _, n = struct.unpack(">HHIH", msg[i:i + 10])
            if typ == 1 and n == 4:
                out.append(socket.inet_ntoa(msg[i + 10:i + 14]))
            i += 10 + n
        return out
    except (IndexError, struct.error):
        return None


def connect(fam, addr, port, timeout):
    """-> (seconds, socket or None, what happened: ok, refused, silent, no-route)."""
    t = time.perf_counter()
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((addr, port))
        return time.perf_counter() - t, s, "ok"
    except ConnectionRefusedError:
        what = "refused"
    except (socket.timeout, TimeoutError):
        what = "silent"
    except OSError as e:
        code = getattr(e, "winerror", None) or e.errno
        what = "silent" if code in (10060, 110, 60) else "no-route"
    s.close()
    return time.perf_counter() - t, None, what


def path_time(fam, addr, port, timeout, n=5):
    """n connections: the shortest is the time to the other end and back; one far over it lost its first packet."""
    took = []
    for _ in range(n):
        sec, s, what = connect(fam, addr, port, timeout)
        if s:
            s.close()
        took.append(sec if what == "ok" else None)
    good = [x for x in took if x is not None]
    if not good:
        return None, n, n
    best = min(good)
    return best, sum(1 for x in took if x is None or x > best + 0.8), n


def controls(timeout=3.0):
    """Shortest path time to a well connected host, and lost packets there; None when none of them answers."""
    got = [path_time(socket.AF_INET, a, p, timeout, 3) for a, p in CONTROLS]
    good = [g for g in got if g[0] is not None]
    return (min(g[0] for g in good), sum(g[1] for g in good), sum(g[2] for g in good)) if good else None


class _Parts(HTMLParser):
    RELS = {"stylesheet", "preload", "modulepreload"}  # not preconnect: many healthy pages keep one for a server long gone, and nothing waits for it

    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "img", "iframe", "source", "video", "audio", "embed"):
            self.urls.append(a.get("src", ""))
            self.urls += [p.split()[0] for p in a.get("srcset", "").split(", ") if p.strip()]
        elif tag == "link" and self.RELS & set(a.get("rel", "").lower().split()):
            self.urls.append(a.get("href", ""))


def part_hosts(html, base):
    """Other servers a page loads from, in the order they appear: [(host, port)]."""
    p, out = _Parts(), []
    try:
        p.feed(html)
    except Exception:  # broken markup: keep what was found
        pass
    own = urllib.parse.urlsplit(base).hostname
    for u in p.urls:
        try:
            s = urllib.parse.urlsplit(urllib.parse.urljoin(base, u.strip()))
            pair = (s.hostname, s.port or (443 if s.scheme == "https" else 80))
        except ValueError:
            continue
        if s.scheme in ("http", "https") and s.hostname and s.hostname != own and pair not in out:
            out.append(pair)
    return out


def check_part(pair, timeout=4.0):
    """-> (host, seconds for the lookup, seconds for the connection, what happened)."""
    host, port = pair
    sec, addrs, err = lookup(host, port)
    if err:
        return host, sec, None, "gone" if outside_lookup(host) == [] else "name not found"
    if all(sinkhole(a) for _, a in addrs):
        return host, sec, None, "blocked"
    what = "silent"
    for fam, a in sorted(addrs, key=lambda x: x[0] != socket.AF_INET)[:2]:
        took, s, what = connect(fam, a, port, timeout)
        if s:
            s.close()
            if took > SLOW["path"]:  # far away, or only a lost packet: the second try tells
                again, s, _ = connect(fam, a, port, timeout)
                if s:
                    s.close()
                    took = min(took, again)
            return host, sec, took, "ok"
    return host, sec, None, what


def load(scheme, host, port, path, fam, addr, timeout, body):
    """One page load over one connection. -> dict with seconds per part, or with `error` and `where`."""
    r = {}
    r["connect"], s, what = connect(fam, addr, port, timeout)
    if not s:
        return dict(r, error=what, where="connect")
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # as browsers do; without it each request waits some 40 ms for an acknowledgment
        t = time.perf_counter()
        r["tls"] = 0.0
        if scheme == "https":
            try:
                s = ssl.create_default_context().wrap_socket(s, server_hostname=host)
            except ssl.SSLCertVerificationError as e:
                return dict(r, error=e.verify_message or str(e), where="certificate")
            except (OSError, ValueError) as e:
                return dict(r, error=str(e), where="tls")
            r["tls"] = time.perf_counter() - t
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        conn.sock = s
        default = port == (443 if scheme == "https" else 80)
        name = "[%s]" % host if ":" in host else host
        t = time.perf_counter()
        try:
            conn.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
            for k, v in (("Host", name if default else "%s:%d" % (name, port)), ("User-Agent", UA), ("Accept", "text/html,*/*"),
                         ("Accept-Encoding", "identity"), ("Connection", "close")):
                conn.putheader(k, v)
            conn.endheaders()
            resp = conn.getresponse()
        except (socket.timeout, TimeoutError):
            return dict(r, error="no answer to the request within %g s" % timeout, where="server", first=time.perf_counter() - t)
        except (OSError, http.client.HTTPException) as e:
            return dict(r, error="%s: %s" % (type(e).__name__, e), where="server", first=time.perf_counter() - t)
        r["first"] = time.perf_counter() - t
        r.update(status=resp.status, location=resp.getheader("Location"), type=resp.getheader("Content-Type") or "")
        if body:
            t, got, size = time.perf_counter(), [], 0
            try:
                while size < MAX_BODY and time.perf_counter() - t < MAX_BODY_SECONDS:
                    chunk = resp.read1(65536)
                    if not chunk:
                        if resp.length:  # fewer bytes than the server announced; read1 says nothing about it
                            r["broke"] = "%d of %d bytes came" % (size, size + resp.length)
                        break
                    got.append(chunk)
                    size += len(chunk)
                else:
                    r["cut"] = True
            except (OSError, http.client.HTTPException) as e:
                r["broke"] = "%s after %d bytes" % (type(e).__name__, size)
            r.update(download=time.perf_counter() - t, bytes=size, html=b"".join(got).decode("utf-8", "replace") if "html" in r["type"] else "")
        return r
    finally:
        s.close()


def private(addr):
    return bool(re.match(r"(10\.|127\.|192\.168\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.|::1$|f[cd]|fe80)", addr))


def sinkhole(addr):
    """An address that leads nowhere on purpose: what a blocker answers."""
    return bool(re.match(r"(0\.0\.0\.0|127\.[\d.]+|::1?)$", addr))


def ms(sec):
    return "%.0f ms" % (sec * 1000) if sec < 1 else "%.1f s" % sec


def cannot_connect(host, port, addrs, tries, ctl, entry, timeout):
    """Nobody at the other end took the connection: whose fault is it? -> (verdict, advice)."""
    words = ", ".join("%s %s" % (a, w) for (_, a), (_, _, w) in zip(addrs, tries))
    if entry:
        return "hosts-file", ["The hosts file on this PC sends %s to %s, and nothing there answers (%s). Remove that line if nobody put it there on purpose "
                              "(blockers and some malware write it): %s" % (host, entry, words, hosts_file())]
    if all(sinkhole(a) for _, a in addrs) and not re.match(r"(.*\.)?localhost$|[\d.]+$|.*:", host):
        return "dns", ["Your DNS sends %s to %s, which leads nowhere: a blocker or parental filter on this PC, the router or at the provider holds the site back. "
                       "Allow the name there if you want the site." % (host, addrs[0][1])]
    if all(private(a) for _, a in addrs):
        return "no-answer", ["%s is a device in your own network and does not take the connection on port %d (%s). Is it on, is this still its address, "
                             "and is that the right port?" % (host, port, words)]
    if not ctl:
        return "your-line", ["Nothing on the internet answers from here, not only this site: run `tech.py net`."]
    fresh = outside_lookup(host)
    new = [a for a in fresh or [] if a not in [x for _, x in addrs]]
    for a in new[:2]:
        _, s, _ = connect(socket.AF_INET, a, port, timeout)
        if s:
            s.close()
            return "old-address", ["This PC goes to %s, where nobody answers; public DNS says %s, and that address works. The PC or the router keeps an old answer: "
                                   "run `ipconfig /flushdns` and restart the browser, then restart the router if it stays." % (", ".join(a for _, a in addrs), a)]
    if all(w == "refused" for _, _, w in tries):
        return "refused", ["The server is there and turns the connection on port %d away: the site is down or moved. Nothing to fix on this PC." % port]
    return "no-answer", ["Other hosts answer from here (%s), this one does not (%s): the site is down, or something on the way or on its side blocks you. "
                         "Try it once over the phone's mobile data. If it works there, a VPN, firewall or the provider blocks it here." % (ms(ctl[0]), words)]


def rounds(size):
    """Trips there and back a page of this size takes on a fresh connection, which starts with about 14 KB and doubles each time."""
    return math.ceil(math.log2(size / 14600 + 1)) - 1 if size else 0


def judge(t, ctl, size=0):
    """Which part took too long? t: seconds for lookup, path, server, download. -> (verdict, advice)."""
    over = {k: t[k] for k in SLOW if t.get(k) is not None and t[k] > SLOW[k]}
    if "path" in over:
        over["path"] *= 3 + rounds(size)  # there and back for the connection, the secure part and the request, then for the page itself
    if not over:
        return "ok", []
    worst = max(over, key=over.get)
    if worst == "path":
        if ctl and ctl[0] > SLOW["path"]:
            return "your-line", ["Every host is slow to reach from here (%s to a well connected one): it is your Wi-Fi, line or VPN, not this site. Run `tech.py net`." % ms(ctl[0])]
        return "way-to-site", ["The way to this site is long (%s there and back; %s to a well connected host). Its server stands far away, or a hop in between is slow. "
                               "A VPN that is on can do this too. Nothing to repair at home." % (ms(t["path"]), ms(ctl[0]) if ctl else "no answer")]
    if worst == "lookup":
        return "dns", ["Finding the address took %s. Try other DNS servers on the router (1.1.1.1 or 9.9.9.9)." % ms(t["lookup"])]
    if worst == "server":
        return "server", ["The connection is quick, then the server takes %s to answer: the site itself is slow. Nothing to fix here; try later." % ms(t["server"])]
    return "download", ["The page arrives slowly once it starts. Compare with a speed test: if that is slow too it is your line, otherwise the site limits it."]


def check(url, timeout=10.0, parts=True):
    scheme, host, port, path = split_url(url)
    res = {"verdict": None, "site": host}
    notes, hops, waits, t_lookup, first_url = [], [], [], 0.0, None
    guessed = not re.match(r"\s*https?://", url, re.I) and scheme == "https" and port == 443
    proxies = urllib.request.getproxies()
    if proxies.get(scheme) and not urllib.request.proxy_bypass(host):
        notes.append("A proxy is set on this PC (%s). The browser goes through it, this check went past it." % re.sub(r"//[^/@]*@", "//", proxies[scheme]))
    while True:
        here = "%s://%s%s%s" % (scheme, host, "" if port == (443 if scheme == "https" else 80) else ":%d" % port, path)
        first_url = first_url or here
        entry = hosts_entry(host)
        sec, addrs, err = lookup(host, port)
        t_lookup += sec
        if err:
            sec, addrs, err = lookup(host, port)  # one lost packet is enough to fail a lookup
            t_lookup += sec
            if not err:
                notes.append("The first lookup of %s failed, the second went through." % host)
        if err:
            fresh = outside_lookup(host)
            if fresh:
                return dict(res, verdict="dns", findings=notes, advice=["Your DNS does not find %s, public DNS does (%s). Set the router's DNS to 1.1.1.1 or 9.9.9.9, and look for a blocker or "
                                                                        "parental filter that holds this name back." % (host, fresh[0])])
            if fresh is None and not controls():
                return dict(res, verdict="your-line", findings=notes, advice=["Neither your DNS nor anything else answers: run `tech.py net`."])
            www = "" if host.startswith("www.") else "www." + host
            return dict(res, verdict="no-such-name", findings=notes, advice=["%s has an address, %s has none: use the first." % (www, host) if www and not lookup(www, port)[2] else
                                                                             "No DNS server knows %s: check the spelling; otherwise the site is gone." % host if fresh is not None else
                                                                             "Your DNS has no address for %s and public DNS did not answer: check the spelling; if it is right, run this again, then `tech.py net`." % host])
        two = [x for x in addrs if x[0] == socket.AF_INET6][:2] + [x for x in addrs if x[0] == socket.AF_INET][:2]
        with ThreadPoolExecutor(4) as ex:
            tries = list(ex.map(lambda x: connect(x[0], x[1], port, min(timeout, 5)), two))
        for _, s, _ in tries:
            if s:
                s.close()
        good = [x for x, (_, s, _) in zip(two, tries) if s]
        if not good and guessed and not hops:
            guessed = False
            _, s, _ = connect(two[0][0], two[0][1], 80, min(timeout, 5))
            if s:
                s.close()
                notes.append("Nothing answers on the secure port 443, so this is the plain http address.")
                scheme, port = "http", 80
                continue
        if not good:
            ctl = controls()
            verdict, advice = cannot_connect(host, port, two, tries, ctl, entry, min(timeout, 5))
            return dict(res, verdict=verdict, findings=notes, advice=advice)
        if entry:
            notes.append("The hosts file on this PC sends %s to %s, whatever DNS says." % (host, entry))
        silent6 = [x for x, (_, _, w) in zip(two, tries) if x[0] == socket.AF_INET6 and w == "silent"]
        if silent6 and good[0][0] == socket.AF_INET:
            notes.append("The site's IPv6 address does not answer, its IPv4 address does: each new connection may lose a moment on that. If it is so for every site, IPv6 on the router or a VPN is broken.")
        dead = [a for (f, a), (_, _, w) in zip(two, tries) if f == socket.AF_INET and w in ("silent", "refused")]
        if dead:
            notes.append("%d of %d IPv4 addresses of this site do not take a connection (%s): loads that land there hang. That is the site's fault." % (len(dead), sum(f == socket.AF_INET for f, _ in two), ", ".join(dead)))
        fam, addr = good[0]
        r = load(scheme, host, port, path, fam, addr, timeout, body=True)
        if r.get("where") in ("connect", "tls", "server"):
            first, r = r, load(scheme, host, port, path, fam, addr, timeout, body=True)
            if "status" in r:
                notes.append("The first try failed (%s), the second went through." % first["error"])
        if r.get("where") == "tls" and guessed and not hops:
            guessed = False
            plain = load("http", host, 80, path, fam, addr, timeout, body=False)
            if "status" in plain:
                notes.append("The secure connection fails (%s), so this is the plain http address." % r["error"])
                scheme, port = "http", 80
                continue
        if r.get("status") in (301, 302, 303, 307, 308) and r.get("location") and len(hops) < 8:
            try:
                scheme, host, port, path = split_url(urllib.parse.urljoin(here, r["location"]))
            except ValueError:
                return dict(res, site=here, verdict="server", findings=notes, advice=["The site sends the browser on to an address that cannot be opened (%s). That is the site's fault." % r["location"][:100]])
            hops.append(r["connect"] + r["tls"] + r["first"])
            waits.append(max(0.0, r["first"] - r["connect"]))
            continue
        break
    res["site"] = here
    if hops:
        notes.append("%d redirect%s before the page (%s lost)" % (len(hops), "s" if len(hops) > 1 else "", ms(sum(hops))))
    if r.get("status") in (301, 302, 303, 307, 308) and r.get("location"):
        return dict(res, verdict="server", findings=notes, advice=["The site sends the browser in a circle and never shows a page. Delete the cookies of this site and try again; if it stays, it is the site's fault."])
    if r.get("where") == "certificate":
        hint = ("Check the date and clock of this PC first; if they are right, the site let its certificate run out." if "expired" in r["error"] or "not yet valid" in r["error"] else
                "The site may leave out a part of the chain that browsers fetch by themselves: if the browser opens it without a warning, the certificate is fine and this check cannot time the page. If it warns too, an antivirus, a company proxy or a Wi-Fi sign-in page may sit in between." if "local issuer" in r["error"] else
                "An antivirus, a company proxy or a Wi-Fi sign-in page may sit in between; on the phone's mobile data you see whether the site itself is at fault.")
        return dict(res, verdict="certificate", findings=notes, advice=["The certificate does not pass: %s. %s Do not click the warning away on a site where you sign in." % (r["error"], hint)])
    if r.get("where") in ("connect", "tls", "server"):
        who = {"connect": "The first connection worked, the next did not", "tls": "The connection stands, the secure part fails", "server": "The server takes the connection and then gives no answer"}[r["where"]]
        return dict(res, verdict="server", findings=notes, advice=["%s (%s). On port %d that is the site's side, or this is no web server." % (who, r["error"], port)])
    path_s, lost, n = path_time(fam, addr, port, min(timeout, 5))
    ctl = None if private(addr) else controls()
    if lost or ctl and ctl[1]:  # one or two of five can be chance: ask again before it counts
        p2, l2, n2 = path_time(fam, addr, port, min(timeout, 5))
        path_s, lost, n = min((x for x in (path_s, p2) if x is not None), default=None), lost + l2, n + n2
    firsts = [r["first"]]
    for _ in range(2):
        again = load(scheme, host, port, path, fam, addr, timeout, body=False)
        if "status" in again:
            firsts.append(again["first"])
    t = {"lookup": t_lookup, "path": path_s, "tls": r["tls"], "server": max(0.0, sorted(firsts)[len(firsts) // 2] - (path_s or 0)) + sum(waits),
         "download": max(0.0, r.get("download", 0) - rounds(r.get("bytes", 0)) * (path_s or 0))}
    verdict, advice = judge(t, ctl, r.get("bytes", 0))
    if verdict == "server" and sum(waits) > t["server"] / 2:
        advice = ["The server takes %s to send the browser on from %s to %s: the site itself is slow there. The second address, opened directly, skips that." % (ms(sum(waits)), first_url, here)]
    elif verdict == "ok" and firsts[0] - (path_s or 0) > SLOW["server"]:
        verdict, advice = "server", ["The first answer took %s, the next %s: the server had to wake up or build the page, or was busy for a moment. Nothing to fix here; run this again after an hour, a slow first answer then is the same wait." % (ms(firsts[0]), " and ".join(ms(x) for x in firsts[1:]) or "none")]
    res["times"] = ["name lookup %s" % ms(t_lookup), "there and back %s" % (ms(path_s) if path_s is not None else "no answer"), "secure connection %s" % ms(r["tls"]),
                    "server thinks %s (%s%s)" % (ms(t["server"]), ", ".join(ms(x) for x in firsts), "; %s before that for redirects" % ms(sum(waits)) if waits else ""),
                    "download %s for %d KB%s" % (ms(r.get("download", 0)), (r.get("bytes", 0) + 999) // 1000, ", stopped there" if r.get("cut") else "")]
    if ctl:
        res["times"].append("for comparison: there and back to a well connected host %s" % ms(ctl[0]))
    if lost or ctl and ctl[1]:
        ours = ctl and ctl[1]
        notes.append("%s of %d connections to the site%s needed a second try." % (lost or "None", n, " and %d of %d to other hosts" % ctl[1:] if ours else ""))
        if lost + (ctl[1] if ours else 0) > 2:
            verdict, advice = "packet-loss", ["Packets get lost on your side, and every lost one costs a second or more: weak Wi-Fi, a bad cable or the line. Run `tech.py net`." if ours else
                                              "Packets get lost on the way to this site, and every lost one costs a second or more%s. Try again later, and once over mobile data." % ("; your line to other hosts is clean" if ctl else "")]
    if r["status"] >= 500:
        verdict, advice = "server", ["The server answers with error %d: the site is broken or overloaded. Nothing to fix here; try later." % r["status"]]
    elif r["status"] >= 400:
        notes.append("The server answered this check with %d, so the timing may be that of an error page%s." % (r["status"], "; many sites turn programs away like that" if r["status"] in (403, 429) else ""))
    if r.get("broke"):
        notes.append("The download broke off (%s)." % r["broke"])
        if verdict in ("ok", "download"):
            verdict, advice = "download", ["The page starts and then breaks off, so the browser shows half of it or keeps waiting. Try again, then once over mobile data: if it breaks there too, it is the site's fault."]
    checked = []
    if parts and r.get("html"):
        pairs = part_hosts(r["html"], here)
        with ThreadPoolExecutor(8) as ex:
            checked = list(ex.map(check_part, pairs[:MAX_PARTS]))
        if checked:
            res["times"].append("other servers the page names: %d, slowest lookup %s" % (len(pairs), ms(max(c[1] for c in checked))))
        if len(pairs) > MAX_PARTS:
            notes.append("Only the first %d of %d other servers were tried." % (MAX_PARTS, len(pairs)))
        blocked = [c[0] for c in checked if c[3] == "blocked"]
        gone = [c[0] for c in checked if c[3] == "gone"]
        if gone:
            notes.append("No DNS server knows %s any more: the page still names it, for every visitor alike. That fails at once and holds nothing up." % ", ".join(gone))
        bad = [c for c in checked if c[3] not in ("ok", "blocked", "gone")]
        if blocked:
            notes.append("Held back by a blocker in DNS or the hosts file, usually on purpose: %s" % ", ".join(blocked))
        if bad:
            notes.append("The page needs servers that do not answer: %s. Parts of it stay empty or it hangs while loading." % ", ".join("%s (%s)" % (c[0], c[3]) for c in bad))
            if verdict == "ok":
                verdict, advice = "parts-missing", ["The site itself answers well. Clear the old addresses (`ipconfig /flushdns`) and try again; if the same servers stay silent, it is the site's or a blocker's doing."]
        slow = [c for c in checked if c[1] > SLOW["lookup"]]
        if len(slow) >= 2 and verdict == "ok":
            verdict, advice = "dns", ["%d of %d other servers took over %s to look up: your DNS is slow. Try 1.1.1.1 or 9.9.9.9 on the router." % (len(slow), len(checked), ms(SLOW["lookup"]))]
        far = [c for c in checked if c[2] and c[2] > SLOW["path"]]
        if far and verdict == "ok":
            verdict, advice = "parts-slow", ["The site itself is quick, but it loads from servers that are slow to reach: %s there and back, and each needs three trips or more before it delivers. That is the site's choice; "
                                             "a VPN that is on can do this too." % ", ".join("%s %s" % (c[0], ms(c[2])) for c in far)]
    if verdict == "ok":
        advice = ["Everything is quick from this PC. If the browser is still slow there, the cause sits in the browser: try a private window (no extensions), then another browser; then look at VPN and antivirus."]
    res.update(verdict=verdict, findings=notes, advice=advice)
    res["numbers"] = {"seconds": {k: round(v, 4) if v is not None else None for k, v in t.items()}, "first_byte": [round(x, 4) for x in firsts], "status": r["status"], "bytes": r.get("bytes"),
                      "address": addr, "lost": [lost, n], "control": [round(ctl[0], 4), ctl[1], ctl[2]] if ctl else None, "parts": [[c[0], round(c[1], 4), c[3]] for c in checked]}
    return res
