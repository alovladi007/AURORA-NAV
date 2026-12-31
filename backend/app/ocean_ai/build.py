"""Rebuild the evidence snapshot in a *new* directory. Requires lxml for HTML parsing."""

import argparse
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from .catalog import CF, DATA, NOAA, Document, sha256

CF_REPO = "cf-convention/cf-convention.github.io"
CF_REV = "9382c4adf1049dc2d7b366ab63f28e14419437bd"
CF_PATH = "Data/cf-standard-names/96/src/cf-standard-name-table.xml"
CF_XML = f"https://raw.githubusercontent.com/{CF_REPO}/{CF_REV}/{CF_PATH}"
CF_SHA = "e847c63be0e34513a297322df03d61c21988cea7d5ebe8af0da25055e73e8ae6"
CF_HTML = "https://cfconventions.org/Data/cf-standard-names/96/build/cf-standard-name-table.html"
OCEAN_VARIABLE = re.compile(
    r"(^|_)(ocean|sea|seawater|seafloor|seabed|seaice|marine|tide|seasurface|barotropic|"
    r"baroclinic|water_column|seaweed|wave|oceanic|tsunami|upwelling|downwelling|mesoscale|"
    r"coral|latitude|longitude|depth|bathymetry|thermocline|bathymetric|estuary|estuarine|"
    r"tropical_cyclone)(_|$)"
)
NOS = "https://oceanservice.noaa.gov/facts/"


def obtain(cache: Path, name: str, url: str, offline: bool) -> bytes:
    path = cache / name
    if not path.exists() and not offline:
        request = Request(url, headers={"User-Agent": "AURORA-NAV/1.0 (ocean science)"})
        with urlopen(request, timeout=30) as response:
            if response.url.rstrip("/") != url:
                raise ValueError(f"Review changed source URL: {url}")
            data = response.read(6_000_001)
            if len(data) > 6_000_000:
                raise ValueError("Unexpectedly large source file")
            path.write_bytes(data)
        time.sleep(0.6)
    return path.read_bytes()


def cf_records(xml: bytes):
    if sha256(xml) != CF_SHA:
        raise ValueError("CF source differs from pinned version 96.")
    for element in ET.fromstring(xml).findall("entry"):
        name = element.attrib["id"]
        description = " ".join(element.findtext("description", "").split())
        units = element.findtext("canonical_units", "")
        if not description or not OCEAN_VARIABLE.search(name) or "soil" in name:
            continue
        unit_text = f"Canonical units for {name} are {units}." if units else ""
        paragraphs = (description, unit_text) if units else (description,)
        yield Document("cf-" + name, CF, f"{CF_HTML}#{name}", name, paragraphs)


def nos_record(slug: str, raw: bytes) -> Document:
    from lxml import html

    page = html.fromstring(raw.decode("utf-8"))

    def extract(element) -> str:
        return " ".join(element.text_content().split())

    # Exclude sidebars, image credit lines, embedded media, captions, and transcripts.
    body = page.xpath(
        '//div[contains(@class,"col-md-9") or contains(@class,"span8") '
        'or contains(@class,"span9")]/p'
    )
    title = extract(page.xpath("//h1")[0])
    lead = extract(page.xpath("//h2")[0])
    parts = [lead]
    for paragraph in body:
        text = extract(paragraph)
        if (
            len(text) < 50
            or text in parts
            or re.search(
                r"copyright|©|video transcript|photo credit|image credit|"
                r"credit:|courtesy of|watch (the|our|this) video|transcript:",
                text,
                re.I,
            )
        ):
            continue
        parts.append(text)
    if len(lead) < 12 or len(title) < 6 or len(parts) < 2:
        raise ValueError(f"Review NOS layout for {slug}.")
    return Document("nos-" + slug, NOAA, f"{NOS}{slug}.html", title, tuple(parts))


def build(cache: Path, output: Path, offline: bool) -> None:
    if output.exists():
        raise ValueError("Use a new directory and review changes before replacing a snapshot.")
    cache.mkdir(parents=True, exist_ok=True)
    records = []
    fingerprints = {}
    slugs = (DATA / "facts.txt").read_text(encoding="utf-8").split()
    for slug in slugs:
        if not re.fullmatch("[a-z0-9_-]+", slug):
            raise ValueError("Bad fact ID.")
        raw = obtain(cache, f"facts__{slug}.html", f"{NOS}{slug}.html", offline)
        record = nos_record(slug, raw)
        records.append(record)
        fingerprints[record.id] = sha256(raw)
    records.extend(cf_records(obtain(cache, "cf.xml", CF_XML, offline)))
    if len({d.id for d in records}) != len(records):
        raise ValueError("Duplicate ID.")
    payload = "".join(json.dumps(asdict(d), ensure_ascii=False) + "\n" for d in records).encode()
    manifest = {
        "retrieved_utc": datetime.now(timezone.utc).date().isoformat(),
        "documents": len(records),
        "counts": dict(Counter(d.source for d in records)),
        "corpus_sha256": sha256(payload),
        "sources": {
            NOAA: {
                "credit": "National Oceanic and Atmospheric Administration, National Ocean Service",
                "terms": "https://oceanservice.noaa.gov/about/faq.html",
                "scope": "Public domain US government text, normalized extracts. No NOAA endorsement.",
                "raw_html_sha256": fingerprints,
            },
            CF: {
                "credit": "CF community / Centre for Environmental Data Analysis",
                "terms": f"https://github.com/{CF_REPO}/blob/{CF_REV}/LICENSE.md",
                "scope": "CC0 1.0, selected definitions and formatted canonical units.",
                "url": CF_XML,
                "raw_xml_sha256": CF_SHA,
            },
        },
    }
    output.mkdir(parents=True)
    (output / "corpus.jsonl").write_bytes(payload)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    options = parser.parse_args()
    build(options.cache, options.output, options.offline)
