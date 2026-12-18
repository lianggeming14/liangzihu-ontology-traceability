"""Check the saved anchors in a fresh headless Chrome (requires websocket-client).

Run with python -B -X utf8 verify_links.py. No server startup, model or file output.
Each reviewed destination gets a fresh document. Counts refer to unique URLs.
--compatible substitutes a local experimental reader inside the isolated tab only.
"""

import argparse
import base64
import gzip
import hashlib
import http.client
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import websocket


RELEASE = "df7c844e-00b9-50bb-b0f1-5427ae7d6f3e"
PARENT = "16c6ce16-e28c-5e9c-a766-874fca309c5f"
PIN = "release_id=" + RELEASE
ORIGIN = "http://127.0.0.1:8792"
BASE = ORIGIN + "/ontology/?" + PIN
REVIEWED = "87d86f7b615461fca307bbf046f6155d5c3258a870944c64a3f8c41fa61a6d4d"
ASSETS = {"/ontology/" + name for name in (
    "assets.css", "assets.js", "model.mjs", "spatial-map.mjs", "ontology-sphere.mjs",
    "sphere-math.mjs")} | {"/ontology-bridge.js", "/favicon.ico"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        url, = [value for name, value in attrs if name == "href"]
        if url in {"#K07", "#F02", "#T03", "#index", "#top"}:
            return
        check(url.startswith(BASE + "#"), "Unexpected destination")
        self.urls.add(url)


def targets():
    page = Anchors()
    page.feed(Path(__file__).with_name("evidence.html").read_text(encoding="utf8"))
    page.close()
    urls = sorted(page.urls)
    digest = hashlib.sha256("\n".join(urls).encode()).hexdigest()
    check(len(urls) == 18 and digest == REVIEWED, "Unreviewed URL set")
    result = []
    for url in urls:
        route = dict(parse_qsl(urlsplit(url).fragment, strict_parsing=True))
        if route["view"] == "map":
            result.append((url, "map", route["object"], None))
        else:
            check(route["view"] == "instance" and route["tab"] in {"evidence", "relations"},
                  "Unsupported route")
            result.append((url, route["tab"], route["iri"], route["class"]))
    return result


def allowed(req, release=RELEASE):
    if release not in (PARENT, RELEASE):
        return False
    pin = "release_id=" + release
    url = req["url"]
    if req["method"] != "GET" or not url.startswith(ORIGIN + "/"):
        return False
    if url.split("#")[0] == ORIGIN + "/ontology/?" + pin:
        return True
    parsed = urlsplit(url)
    if parsed.path in ASSETS:
        return not parsed.query
    return (parsed.query == pin and ".." not in parsed.path and
            (parsed.path == "/api/ontology/status" or
             re.fullmatch(r"/ontology/data/[a-zA-Z0-9_./-]+\.json(?:\.gz)?", parsed.path)))


def local_get(path, release=RELEASE):
    check(allowed({"method": "GET", "url": ORIGIN + path}, release), "Unexpected local path")
    client = http.client.HTTPConnection("127.0.0.1", 8792, timeout=10)
    try:
        client.request("GET", path)
        response = client.getresponse()
        check(response.status == 200, "Local GET failed")
        return response.read()
    finally:
        client.close()


def compatible_module():
    original = local_get("/ontology/model.mjs")
    check(hashlib.sha256(original).hexdigest() ==
          "8838b937ce10020fadbf8c21f80bcb4e2a3a6fec657bfee0019a0b23fae0420d", "Unknown model")
    old = b"export function createSnapshotLoader(read)"
    check(original.count(old) == 1, "Unknown loader")
    source = original.replace(old, b"function publishedLoader(read)") + b"\n"
    source += Path(__file__).with_name("append_reader.mjs").read_bytes()
    return base64.b64encode(source).decode("ascii")


def verify_boundary(browser, links):
    """Independent reference: concatenate the original incoming source IRIs in Python."""
    def data(path):
        return json.loads(gzip.decompress(local_get("/ontology/data/" + path + "?" + PIN)))

    row, = [r for r in data("details/csv_ponds/00001.json.gz")["instances"] if r["id"] == "P05"]
    url, tab, iri, cls = next(link for link in links if link[1:3] == ("relations", row["iri"]))
    sources, sizes = [], []
    for path in row["incoming_pages"]:
        check(re.fullmatch(r"relations/(csv_ponds/[a-f0-9-]{36}/incoming-\d{5}|"
                           r"csv_l4_bindings/[a-f0-9]{64}/incoming)\.json\.gz", path), "Path")
        part = data(path)
        check(part["instance_iri"] == iri and part["direction"] == "incoming", "Wrong object")
        sizes.append(len(part["edges"]))
        sources.extend(edge["source_iri"] for edge in part["edges"])
    check(len(sources) == row["incoming_count"] and sizes[-2:] == [2204, 21], "Unexpected split")
    page_size = 12
    first = (len(sources) - sizes[-1] - 1) // page_size + 1
    last = (len(sources) - 1) // page_size + 1
    for page in range(first, last + 1):
        expected = sources[(page - 1) * page_size:page * page_size]
        check(browser.visit(url + "&incomingPage=" + str(page), tab, iri, cls, expected),
              "Boundary page mismatch")
        print(f"Independent P05 comparison: page {page}/{last}, {len(expected)} source IRIs OK")


class Browser:
    """A single new Chrome target. Pause and vet page requests before sending."""

    def __init__(self, ws, module=None, release=RELEASE):
        self.ws = ws
        self.release = release
        self.module = module
        self.seq = 0
        self.session = None
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        self.call("Network.enable")
        self.call("Network.setCacheDisabled", cacheDisabled=True)
        self.call("Fetch.enable", patterns=[{"urlPattern": "*"}])

    def send(self, method, **params):
        self.seq += 1
        msg = dict(id=self.seq, method=method, params=params)
        if self.session:
            msg["sessionId"] = self.session
        self.ws.send(json.dumps(msg))
        return self.seq

    def call(self, method, **params):
        request = self.send(method, **params)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            msg = json.loads(self.ws.recv())
            if msg.get("method") == "Fetch.requestPaused":
                p = msg["params"]
                if not allowed(p["request"], self.release):
                    self.send("Fetch.failRequest", requestId=p["requestId"], errorReason="BlockedByClient")
                    raise ValueError("Unapproved request blocked")
                if self.module and p["request"]["url"] == ORIGIN + "/ontology/model.mjs":
                    self.send("Fetch.fulfillRequest", requestId=p["requestId"], responseCode=200,
                              responseHeaders=[{"name": "Content-Type", "value": "text/javascript;charset=utf-8"}],
                              body=self.module)
                else:
                    self.send("Fetch.continueRequest", requestId=p["requestId"])
            elif msg.get("id") == request:
                check("result" in msg, "Browser command failed")
                return msg["result"]
        raise TimeoutError()

    def visit(self, url, tab, iri, cls, expected=None):
        # Leave the previous document to force a new load even for a hash-only change.
        for destination in ("about:blank", url):
            response = self.call("Page.navigate", url=destination)
            check("errorText" not in response and "loaderId" in response, "Navigation failed")
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            time.sleep(.10)
            state = self.call("Runtime.evaluate", expression=DOM, returnByValue=True)
            data = state.get("result", {}).get("value")
            if not data or data["url"] != url:
                continue
            if data["invalidPages"] and data["release"] == self.release and data["manifest"]:
                print("Pinned page reported invalid relation pagination metadata")
                return False
            if not data["ready"]:
                continue
            check(data["release"] == self.release and data["manifest"], "Release mismatch")
            check(data["iri"] == iri and data["tab"] == tab, "Object or tab mismatch")
            if tab != "map":
                check(data["cls"] == cls, "Class mismatch")
            if expected is not None:
                check(data["sources"] == expected, "Incoming page differs from source order")
            return True
        print("No matching panel rendered before timeout")
        return False


DOM = r"""(() => {
    const q = s => document.querySelector(s);
    const tab = q('.tabs a.active')?.dataset.tab || (q('.spatial-selection') && 'map');
    const map = q('.spatial-selection [data-open-object]');
    const iri = map?.dataset.openObject || q('.object-header .object-iri')?.textContent;
    const cls = new URLSearchParams(q('.tabs a.active')?.hash.slice(1)).get('class');
    const fields = [...document.querySelectorAll('#object-panel .evidence-card dd.mono')];
    const ready = tab === 'map' ? map && q('svg.spatial-canvas .spatial-feature.selected')
                    && q('.spatial-selection .spatial-evidence') :
        tab === 'relations' ? document.querySelectorAll('#object-panel .relation-section').length === 2
                    && q('#object-panel a[data-relation]') :
        tab === 'evidence' && q('#object-panel .evidence-card dl dd') &&
                    fields.some(f => f.textContent === iri) && fields.some(f => f.textContent === cls);
    return {url:location.href, release:q('meta[name="local-release-id"]')?.content, iri, cls, tab,
        sources:[...document.querySelectorAll('#object-panel .relation-section')[1]
                ?.querySelectorAll('a[data-relation]') || []].map(a => a.dataset.relation),
        invalidPages:!!q('#content .empty-state')?.textContent.includes('关系分页元数据无效'),
        ready:!!ready, manifest:performance.getEntriesByName(new URL('data/manifest.json' +
              location.search, location.href).href).some(r => r.responseStatus === 200)};
})()"""


@contextmanager
def session(release=RELEASE, compatible=False):
    check(release in (RELEASE, PARENT), "Unknown release")
    module = compatible_module() if compatible else None
    chrome = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
    with tempfile.TemporaryDirectory(prefix="ontology-links-", ignore_cleanup_errors=True) as profile:
        proc = subprocess.Popen([
            str(chrome), "--headless=new", "--disable-background-networking", "--disable-gpu",
            "--disable-extensions", "--no-first-run", "--no-default-browser-check", "--disable-sync",
            "--window-size=1320,1060", "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            "--proxy-server=http://blocked.invalid:9", "--proxy-bypass-list=<-loopback>;127.0.0.1:8792",
            "--user-data-dir=" + profile, "about:blank"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ws = None
        try:
            port_file = Path(profile) / "DevToolsActivePort"
            deadline = time.monotonic() + 12
            while not port_file.exists() and time.monotonic() < deadline and proc.poll() is None:
                time.sleep(.1)
            check(port_file.exists(), "Chrome failed to start")
            port, path = port_file.read_text().splitlines()
            check(1024 <= int(port) <= 65535 and port.isdecimal() and
                  re.fullmatch("/devtools/browser/[0-9a-f-]{36}", path), "Invalid debugging endpoint")
            ws = websocket.create_connection(f"ws://127.0.0.1:{port}{path}", suppress_origin=True,
                                             timeout=15, http_no_proxy=["127.0.0.1"], redirect_limit=0)
            yield Browser(ws, module, release)
        finally:
            if ws:
                ws.send(json.dumps({"id": 900000, "method": "Browser.close"}))
                ws.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compatible", action="store_true", help="In-memory reader experiment only")
    compatible = parser.parse_args().compatible
    links = targets()
    print("Isolated compatibility experiment" if compatible else "Original published browser", flush=True)
    total = Counter(item[1] for item in links)
    passed, objects = Counter(), set()
    with session(compatible=compatible) as browser:
        for index, entry in enumerate(links, 1):
            if browser.visit(*entry):
                passed[entry[1]] += 1
                objects.add(entry[2])
                print(f"{index:02d}/18 {entry[1]} OK", flush=True)
            else:
                print(f"{index:02d}/18 {entry[1]} FAIL", flush=True)
        if compatible and passed == total:
            verify_boundary(browser, links)
    print(f"Chrome verified {sum(passed.values())}/{len(links)} links to {len(objects)} objects")
    print(" | ".join(f"{tab} {passed[tab]}/{n}" for tab, n in total.items()))
    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Verification stopped:", type(error).__name__)
        raise SystemExit(1)
