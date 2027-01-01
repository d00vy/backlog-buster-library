"""Optional real Chromium smoke with wholly fictional records and a loopback backend."""
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]


def local_url(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or
            parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("Smoke requires a disposable HTTP loopback backend")
    return url


def get_json(url, path):
    with urllib.request.urlopen(local_url(url) + path, timeout=3) as response:
        assert response.status == 200
        return json.load(response)


def wait_health(url, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if get_json(url, "/health") == {"ok": True}:
                return
        except (OSError, urllib.error.URLError, json.JSONDecodeError, AssertionError):
            time.sleep(0.5)
    raise RuntimeError("Loopback health check did not become ready")


def fixture_catalog():
    # The example catalog has only four ranked/unplayed groups. Add two invented
    # ranked titles so a six-unique-picks assertion is a meaningful rotation test.
    fixture = json.loads((ROOT / "examples/catalog.synthetic.json").read_text())
    for i, title in [(9, "Imaginary Cedar Station"), (10, "Invented Clockwork Cove")]:
        fixture["games"].append({
            "id": f"demo-ci-{i}", "title": title, "store": "Epic",
            "priority": "Worth Trying", "tags": ["Adventure"],
            "history": False, "installed": None, "playtime": None,
        })
    return fixture


def import_fixture(page, path, expected_count):
    with page.expect_file_chooser() as picker:
        page.locator("#importBtn").click()
    picker.value.set_files(str(path))
    expect(page.locator("#notice")).to_contain_text(f"{expected_count} new store entries added")


def smoke(url, restart=None):
    url = local_url(url)
    wait_health(url)
    initial = get_json(url, "/api/state")
    assert initial["catalog"]["games"] == [] and initial["progress"] == {}, "not a fresh disposable catalog"
    assert initial["revision"] == 0 and initial["claims"] == [] and initial["claim_sync"] == {}
    fixture = fixture_catalog()
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "synthetic-browser-catalog.json"
        path.write_text(json.dumps(fixture))
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"), headless=True)
            context = browser.new_context(accept_downloads=True, viewport={"width": 1280, "height": 920})
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            expect(page.locator("#mode")).to_have_text("Shared local server")
            expect(page.locator("#picks")).to_contain_text("No matching recommended games")
            import_fixture(page, path, 10)
            expect(page.locator("#picks h3")).to_have_count(3)
            first = set(page.locator("#picks h3").all_text_contents())
            page.locator("#pick").click()
            expect(page.locator("#picks h3")).to_have_count(3)
            second = set(page.locator("#picks h3").all_text_contents())
            assert len(first.union(second)) == 6, (first, second)
            # Save an actual manual status through the browser.
            page.locator("#query").fill("Clockwork Orchard")
            page.locator("#library select[data-game]").select_option("Finished")
            expect(page.locator("#notice")).to_have_text("Status saved.")
            expect(page.locator("#library")).to_contain_text("No matching games")
            page.locator("#status").select_option("Finished")
            expect(page.locator("#library select[data-game]")).to_have_value("Finished")
            # A repeat import preserves existing manual status and creates no duplicates.
            import_fixture(page, path, 0)
            expect(page.locator("#library select[data-game]")).to_have_value("Finished")
            # Local evidence import, overlapping mode filters and exact-store matching.
            mode_path = ROOT / "examples/play-mode-evidence.synthetic.json"
            with page.expect_file_chooser() as picker:
                page.locator("#importBtn").click()
            picker.value.set_files(str(mode_path))
            expect(page.locator("#notice")).to_contain_text("3 store entries updated")
            page.locator("#pickMode").select_option("handheld")
            expect(page.locator("#picks h3")).to_have_count(2)
            page.locator("#pickStore").select_option("Epic")
            expect(page.locator("#picks h3")).to_have_count(0)
            page.locator("#pickStore").select_option("")
            page.locator("#pickMode").select_option("desktop")
            expect(page.locator("#picks h3")).to_have_count(1)
            page.locator("#pickMode").select_option("couch")
            expect(page.locator("#picks h3")).to_have_count(2)
            page.locator("#query").fill("Midnight Cartographer")
            page.locator("#status").select_option("queue")
            page.locator("#libraryMode").select_option("handheld")
            expect(page.locator("#library h3")).to_have_count(1)
            page.locator("#store").select_option("Epic")
            expect(page.locator("#library h3")).to_have_count(0)
            page.locator("#libraryMode").select_option("handheld-unknown")
            expect(page.locator("#library h3")).to_have_count(1)
            page.locator("#library summary").click()
            page.locator('#library select[data-id="demo-2"][data-mode="handheld"]').select_option("yes")
            expect(page.locator("#notice")).to_have_text("Play mode saved.")
            expect(page.locator("#library h3")).to_have_count(0)
            page.locator("#libraryMode").select_option("handheld")
            expect(page.locator("#library h3")).to_have_count(1)
            # A legacy re-import must preserve both evidence and the explicit override.
            import_fixture(page, path, 0)
            state_with_modes = get_json(url, "/api/state")
            by_id = {game["id"]: game for game in state_with_modes["catalog"]["games"]}
            assert by_id["demo-1"]["play_evidence"]["deck"] == "verified"
            assert by_id["demo-2"]["play_modes"]["handheld"] is True
            # Real browser narrow-width filter/card controls stay within the viewport.
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#library summary").click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(page.locator('#library select[data-id="demo-2"][data-mode="handheld"]')).to_have_value("yes")
            page.set_viewport_size({"width": 1280, "height": 920})
            page.locator("#libraryMode").select_option("")
            page.locator("#store").select_option("")
            page.locator("#query").fill("Clockwork Orchard")
            page.locator("#status").select_option("Finished")
            with page.expect_download() as download:
                page.locator("#exportBtn").click()
            assert download.value.suggested_filename == "backlog-buster-backup.json"
            exported = json.loads(pathlib.Path(download.value.path()).read_text())
            assert len(exported["catalog"]["games"]) == 10
            assert exported["progress"]["demo-3"]["status"] == "Finished"
            saved = get_json(url, "/api/state")
            assert saved == exported

            # Simulate HTTP PUT failure in the test browser, never touching the real
            # server's state. The dropdown must revert to the confirmed status.
            route_pattern = "**/api/state"
            def fail_put(route):
                if route.request.method == "PUT":
                    route.fulfill(status=500, content_type="application/json", body='{"error":"synthetic failure"}')
                else:
                    route.continue_()
            page.route(route_pattern, fail_put)
            page.locator("#library select[data-game]").select_option("Playing")
            expect(page.locator("#notice")).to_contain_text("Server save could not be confirmed")
            expect(page.locator("#library select[data-game]")).to_have_value("Finished")
            assert get_json(url, "/api/state") == saved
            page.unroute(route_pattern, fail_put)

            # Separate empty browser context with local browser storage present:
            # a failed HTTP initialization must not choose that alternate catalog.
            offline_context = browser.new_context()
            offline_context.add_init_script(
                "localStorage.setItem('backlog-buster-v1', " +
                json.dumps(json.dumps({"schema": 1, "catalog": fixture, "progress": {}, "revision": 77})) + ");"
            )
            offline_page = offline_context.new_page()
            offline_page.route(route_pattern, lambda route: route.fulfill(status=503,
                            content_type="application/json", body='{"error":"synthetic unavailable"}'))
            offline_page.goto(url)
            expect(offline_page.locator("#mode")).to_have_text("Server unavailable")
            expect(offline_page.locator("#importBtn")).to_be_disabled()
            expect(offline_page.locator("#exportBtn")).to_be_disabled()
            expect(offline_page.locator("#notice")).to_contain_text("browser storage was not used")
            expect(offline_page.locator("#library h3")).to_have_count(0)
            assert get_json(url, "/api/state") == saved
            offline_context.close()

            # Recreate the container against the same named volume when called by CI.
            if restart is not None:
                restart()
                wait_health(url)
            assert get_json(url, "/api/state") == saved
            page.reload()
            expect(page.locator("#mode")).to_have_text("Shared local server")
            page.locator("#query").fill("Clockwork Orchard")
            page.locator("#status").select_option("Finished")
            expect(page.locator("#library select[data-game]")).to_have_value("Finished")
            page.locator("#query").fill("Midnight Cartographer")
            page.locator("#status").select_option("queue")
            page.locator("#store").select_option("Epic")
            page.locator("#libraryMode").select_option("handheld")
            expect(page.locator("#library h3")).to_have_count(1)
            page.locator("#library summary").click()
            expect(page.locator('#library select[data-id="demo-2"][data-mode="handheld"]')).to_have_value("yes")
            assert not errors, errors
            print("Real browser smoke passed: file chooser, rotation, manual status, repeat import, JSON download, failed save, failed startup, persistence.")
            context.close()
            browser.close()


def local_process_smoke():
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        process = subprocess.Popen([sys.executable, str(ROOT / "app/app.py")],
            env={**os.environ, "BACKLOG_DATA": directory, "BACKLOG_BIND": "127.0.0.1",
                 "BACKLOG_PORT": str(port), "BACKLOG_ALLOWED_HOSTS": "127.0.0.1,localhost", "FGC_URL": ""},
            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        try:
            smoke(url)
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    local_process_smoke()
