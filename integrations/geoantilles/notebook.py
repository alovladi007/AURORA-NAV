"""End-to-end notebook check against disposable, loopback-only test services.

Creates a disposable user, organization, project and note in the test database.
The default is to stop before any requests. Explicitly opt in with --test-fixtures.
"""

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import sync_playwright


def local(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"localhost", "127.0.0.1"}
        or parsed.username
        or parsed.password
        or parsed.fragment
        or parsed.query
    ):
        raise ValueError("Use a local disposable test environment")
    return url.rstrip("/")


def check(pw, frontend, backend):
    uid = uuid4().hex[:12]
    credentials = {"email": f"lab-{uid}@example.com", "password": uuid4().hex}
    client = pw.request.new_context(base_url=backend)
    headers = {}

    def create(path, **body):
        response = client.post(
            "/api/v1" + path, data=body, headers=headers, max_redirects=0
        )
        if not response.ok:
            raise RuntimeError(f"{path} returned {response.status}")
        return response.json()

    create("/auth/signup", full_name="Notebook integration check", **credentials)
    token = create("/auth/login", **credentials)["access_token"]
    headers["Authorization"] = "Bearer " + token
    org = create(
        "/organizations", name="Ocean test", slug=f"lab-{uid}", billing_tier="free"
    )
    create(f"/organizations/{org['id']}/projects", name="Ocean research")
    client.dispose()
    browser = pw.chromium.launch(
        executable_path=os.environ.get("AURORA_BROWSER"),
        headless=True,
        args=[
            "--disable-gpu",
            "--disable-accelerated-2d-canvas",
            "--disable-background-networking",
        ],
    )
    try:
        page = browser.new_page(
            viewport={"width": 1280, "height": 880}, accept_downloads=True
        )
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)[:140]))
        page.on(
            "response",
            lambda response: (
                errors.append(response.status)
                if "/api/v1/" in response.url and response.status >= 400
                else None
            ),
        )
        page.goto(
            frontend
            + "?view=notebook&lat=18.5&lon=-74.5&station=42058&year=2016&month=10&storm=AL142016"
            + "&air_month=8&air_year=2005&air_field=air&air_site=1"
        )
        page.locator('input[name="email"]').fill(credentials["email"])
        page.locator('input[name="password"]').fill(credentials["password"])
        page.get_by_role("button", name="Sign in", exact=True).click()
        title = f"Matthew near Haiti {uid}"
        page.locator('input[name="title"]').fill(title)
        page.locator('textarea[name="text"]').fill(
            "Compare a historical storm fix to the station month."
        )
        page.get_by_label("Include buoy 42058", exact=False).check()
        page.get_by_label("Include storm AL142016", exact=False).check()
        page.get_by_label("Include atmospheric context · August 2005").check()
        page.get_by_role("button", name="Save note").click()
        page.get_by_text("Note saved", exact=True).wait_for()
        assert uid not in page.url and token not in page.url
        page.reload()
        page.get_by_role("heading", name=title).wait_for()
        with page.expect_download() as pending:
            page.get_by_role("button", name="Export note as JSON").click()
        downloaded = json.loads(Path(pending.value.path()).read_bytes())
        assert downloaded["title"] == title and downloaded["storm_id"] == "AL142016"
        assert downloaded["station_id"] == "42058"
        assert all(
            downloaded["snapshot"][key] for key in ("etopo", "woa23", "hurdat2", "ndbc")
        )
        assert downloaded["snapshot"]["version"] == 2
        assert downloaded["snapshot"]["ndbc"]["year"] == 2016
        air = downloaded["snapshot"]["ncep"]
        assert (air["year"], air["month"]) == (2005, 8)
        assert (air["lat"], air["lon"]) == (17.5, -75.0)
        assert air["air_sigma995_c"] == 28.48
        assert set(air["source_files"]) == {"slp.2005.nc", "air.sig995.2005.nc"}
        assert len(downloaded["snapshot_sha256"]) == 64
        assert not errors, errors
        print(
            "Verified sign-in, note creation, persistence and a five-source JSON snapshot."
        )
    finally:
        browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--test-fixtures", action="store_true", required=True)
    cli.add_argument(
        "--frontend", default="http://127.0.0.1:3005/geoantilles", type=local
    )
    cli.add_argument("--backend", default="http://127.0.0.1:8000", type=local)
    args = cli.parse_args()
    with sync_playwright() as playwright:
        check(playwright, args.frontend, args.backend)
