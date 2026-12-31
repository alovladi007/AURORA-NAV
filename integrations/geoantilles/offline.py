"""Exercise a locally generated GeoAntilles explorer with browser networking disabled."""

import csv
import os
import pathlib
import sys

from playwright.sync_api import sync_playwright


def exercise(path):
    problems = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AURORA_BROWSER"),
            headless=True,
            args=[
                "--disable-accelerated-2d-canvas",
                "--js-flags=--max-old-space-size=126",
                "--disable-gpu",
                "--renderer-process-limit=1",
                "--disable-extensions",
                "--disable-background-networking",
            ],
        )
        page = browser.new_page(
            viewport={"width": 1365, "height": 960}, offline=True, accept_downloads=True
        )
        page.set_default_timeout(6500)
        page.on("pageerror", lambda e: problems.append(str(e)[:200]))
        page.on(
            "console",
            lambda e: (
                print("ERROR", e.text[:180], flush=True) if e.type == "error" else None
            ),
        )
        page.on(
            "request",
            lambda r: (
                problems.append(r.url[:150]) if r.url.startswith("http") else None
            ),
        )
        page.goto(path.absolute().as_uri(), wait_until="load")
        page.wait_for_timeout(300)
        print(
            "load",
            page.title(),
            page.inner_text("#mean"),
            page.inner_text("#coverage"),
            page.inner_text("#comparison"),
            problems,
            flush=True,
        )
        assert not problems
        assert page.inner_text("#mean") == "1014.28 hPa"
        assert page.inner_text("#anomaly") == "-0.81 hPa"
        assert page.locator("#map img").evaluate(
            "e=>e.complete && e.naturalWidth===1350"
        )
        assert page.locator("#gridCells rect").count() == 247
        assert (
            page.locator("#history rect").count()
            == page.locator("#year option").count()
        )
        assert page.locator("#predictions path").count() == 3
        assert page.locator("#node option").count() == 247
        for w in (1365, 390, 320):
            page.set_viewport_size({"width": w, "height": 960 if w > 400 else 844})
            page.wait_for_timeout(250)
            print(
                "layout",
                page.evaluate(
                    "()=>[innerWidth,document.documentElement.scrollWidth,document.documentElement.scrollHeight]"
                ),
                flush=True,
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        page.select_option("#node", label="Western Hispaniola")
        page.click("#temperature")
        page.select_option("#year", label="2005")
        page.select_option("#month", label="August")
        page.select_option("#node", label="17.5°N  75.0°W")
        print(
            "air",
            page.inner_text("#mean"),
            page.inner_text("#anomaly"),
            page.inner_text("#global"),
            flush=True,
        )
        assert page.inner_text("#mean") == "28.48 °C"
        assert page.inner_text("#anomaly") == "+0.24 °C"
        idx = int(page.input_value("#node"))
        page.locator("#map").press("ArrowRight")
        assert int(page.input_value("#node")) == idx + 1
        page.locator("#map").click(position={"x": 80, "y": 30})
        assert int(page.input_value("#node")) != idx
        page.click("#overlay")
        assert not page.is_visible("#ramp")
        page.select_option("#year", label="2025")
        assert page.is_disabled("#next")
        page.click("#previous")
        assert page.input_value("#year") == "2024"
        page.select_option("#forecastSite", value="5")
        page.select_option("#forecastYear", value="2022")
        assert "Western Caribbean" in page.inner_text("#denominator")
        assert page.input_value("#year") == "2022"
        assert "74,100" in page.inner_text("#denominator")
        expected = page.evaluate("data.outlook.air.scores.ridge.mae.toFixed(3)")
        assert (
            page.locator("#metrics tr").first.locator("td").last.inner_text()
            == expected
        )
        page.click("#reset")
        assert page.input_value("#month") == "6" and page.inner_text("#mean").endswith(
            " hPa"
        )
        for selector, n in [
            ("testDownload", 12),
            ("gridDownload", 247),
            ("historyDownload", 78),
            ("sourcesDownload", page.locator("#year option").count() * 2),
        ]:
            with page.expect_download() as d:
                page.click("#" + selector)
            with pathlib.Path(d.value.path()).open(encoding="utf-8") as stream:
                data = list(csv.reader(stream))
            print(
                "csv", selector, d.value.suggested_filename, len(data) - 1, flush=True
            )
            assert len(data) == n + 1 and all(len(r) == len(data[0]) for r in data)
            if selector == "historyDownload":
                assert (
                    sum(1 for r in data[1:] if r[6])
                    == page.locator("#year option").count()
                )
        page.set_viewport_size({"width": 1365, "height": 940})
        page.evaluate("window.scrollTo(0,document.documentElement.scrollHeight)")
        page.wait_for_timeout(200)
        print("errors", problems)
        browser.close()
        assert not problems


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass the path of the offline HTML file.")
    exercise(pathlib.Path(sys.argv[1]).resolve(strict=True))
