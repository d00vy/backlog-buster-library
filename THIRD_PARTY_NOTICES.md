# Third-party notices

The original application code and documentation of d00vy's Backlog Buster are licensed under
MIT (see LICENSE). The following separate components are not relicensed:

- The runtime uses the Python standard library in the official `python:3.13-slim`
  container base image. Python's license and notices (Python Software
  Foundation License and other notices included with the distribution) apply:
  https://docs.python.org/3/license.html . The base image also contains
  packages governed by their respective licenses and notices.
- The standalone source contains no third-party Python packages, JavaScript
  dependencies, fonts, or bundled external assets. It does not bundle Free
  Games Claimer; the optional HTTPS integration uses its separate activity
  API. Its own license and notices remain with that project:
  https://github.com/feldorn/free-games-claimer .
- Optional browser tests use Playwright (Apache License 2.0) and a downloaded
  Chromium test browser. They are test tools only, not bundled runtime
  dependencies; their respective license files and notices remain applicable:
  https://github.com/microsoft/playwright/blob/main/LICENSE and
  https://www.chromium.org/ .
- GitHub Actions checkout is CI tooling (not shipped application code):
  https://github.com/actions/checkout/blob/v4/LICENSE .

Preserve the notices supplied by these components if redistributing a built
container image or a separate distribution containing any of them. No
third-party binaries or source trees are included in the release ZIP.
