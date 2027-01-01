"""Disposable loopback HTTP integration tests with fictional data only."""
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


class HttpIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.process = None
        self.addCleanup(self.stop)
        self.start()

    def start(self, fgc=""):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        env = {**os.environ, "BACKLOG_DATA": self.temp.name,
               "BACKLOG_BIND": "127.0.0.1", "BACKLOG_PORT": str(port),
               "BACKLOG_ALLOWED_HOSTS": "127.0.0.1,localhost", "FGC_URL": fgc}
        self.process = subprocess.Popen([sys.executable, str(ROOT / "app/app.py")],
                                        env=env, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                self.request("/health")
                return
            except (OSError, urllib.error.URLError):
                if self.process.poll() is not None:
                    raise RuntimeError("server exited")
                time.sleep(0.02)
        raise RuntimeError("server did not start")

    def stop(self):
        if self.process is not None:
            self.process.terminate()
            self.process.wait(timeout=10)
            self.process = None

    def request(self, path, state=None, headers=None, raw=None):
        data = raw if raw is not None else (json.dumps(state).encode() if state is not None else None)
        h = ({"Content-Type": "application/json"} if data is not None else {})
        h.update(headers or {})
        req = urllib.request.Request(self.url + path, data=data, headers=h,
                                     method="PUT" if data is not None else "GET")
        with urllib.request.urlopen(req, timeout=3) as r:
            result = r.read()
            self.assertEqual(r.headers.get("Cache-Control"), "no-store")
            return json.loads(result) if r.headers.get("Content-Type") == "application/json" else result

    def error(self, code, *args, **kwargs):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_fresh_import_persist_and_revision(self):
        self.assertEqual(self.request("/health"), {"ok": True})
        self.assertIn(b"<h1>d00vy's Backlog Buster</h1>", self.request("/"))
        x = self.request("/api/state")
        self.assertEqual(x["catalog"]["games"], [])
        self.assertEqual(x["progress"], {})
        self.assertEqual(x["claims"], [])
        self.assertEqual(x["claim_sync"], {})
        self.assertFalse((pathlib.Path(self.temp.name) / "state.json").exists())
        sample = json.loads((ROOT / "examples/state.synthetic.json").read_text())
        sample["claims"] = [{"id": "forged-client-claim"}]
        sample["claim_sync"] = {"ok": True}
        updated = self.request("/api/state", sample)
        self.assertEqual(updated["revision"], 1)
        self.assertEqual(updated["progress"], sample["progress"])
        self.assertEqual(updated["catalog"], sample["catalog"])
        self.assertEqual(updated["claims"], [])
        self.assertEqual(updated["claim_sync"], {})
        self.error(409, "/api/state", sample)
        self.error(403, "/api/state", updated, {"Origin": "https://example.invalid"})
        self.error(415, "/api/state", updated, {"Content-Type": "text/plain"})
        self.error(400, "/api/state", raw=b"{")
        self.error(400, "/api/state", {**updated, "progress": {"bad":{"status":"unknown"}}})
        self.error(403, "/health", headers={"Host":"example.invalid"})
        self.error(404, "/missing")
        self.stop()
        self.start()
        self.assertEqual(self.request("/api/state"), updated)

    def test_disabled_and_failure_fgc(self):
        self.assertEqual(self.request("/api/state")["claim_sync"], {})
        self.stop()
        # Invalid scheme fails before making a network request.
        self.start("http://127.0.0.1:1")
        for _ in range(100):
            state = self.request("/api/state")
            if state["claim_sync"].get("ok") is False:
                break
            time.sleep(0.02)
        self.assertFalse(state["claim_sync"]["ok"])
        self.assertEqual(state["claims"], [])
        self.assertEqual(state["catalog"]["games"], [])


if __name__ == "__main__":
    unittest.main()
