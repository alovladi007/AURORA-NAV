"""Build one self-contained GeoAntilles HTML viewer from the local research archives."""

import argparse
import base64
import io
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

TEMPLATE = Path(__file__).with_name("desk.html")
DATA_MARKER = "__AURORA_DATA__"
MAP_MARKER = "__AURORA_MAP__"


class _DataScript(HTMLParser):
    """Require the data marker to be the full contents of an inert JSON script."""

    in_json = False
    found = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            types = [(value or "").strip().lower() for key, value in attrs if key == "type"]
            self.in_json = types == ["application/json"] and "src" not in dict(attrs)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_json = False

    def handle_data(self, data):
        if self.in_json and data.strip() == DATA_MARKER:
            self.found = True


def _template() -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    for marker in (DATA_MARKER, MAP_MARKER):
        if template.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker} in {TEMPLATE.name}")
    parser = _DataScript()
    parser.feed(template)
    parser.close()
    if not parser.found:
        raise ValueError(f"{DATA_MARKER} must be inside an application/json script")
    return template


def _payload():
    from .desk_data import payload

    return payload()


def _json_text() -> str:
    # The HTML parser recognizes closing script tags even inside JSON strings.
    text = json.dumps(_payload(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return (
        text.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _relief_png() -> bytes:
    from PIL import Image

    from app.relief import api

    # The viewer maps the edges of this north-up image to the regional grid.
    grid = api.manifest()["grids"]["antilles"]
    if (
        not grid["available"]
        or (grid["west"], grid["east"], grid["south"], grid["north"]) != (-90, -45, 0, 30)
        or (grid["cols"], grid["rows"], grid["bins_per_degree"]) != (1350, 900, 30)
    ):
        raise ValueError("Expected complete ETOPO Antilles coverage at 30 pixels per degree")
    png = api.render("antilles", "mean")  # Checks the archive digest and array dimensions.
    with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
        if image.size != (grid["cols"], grid["rows"]):
            raise ValueError("Relief image dimensions disagree with the regional grid")
        image.verify()
    return png


def export(output: Path) -> None:
    """Publish a complete file atomically, including when another writer races us."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Choose a new output file. Already exists: {output}")
    template = _template()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".aurora-desk-") as directory:
        stage = Path(directory) / "viewer.html"
        with stage.open("x", encoding="utf-8", newline="\n") as stream:
            # Scan only the original template. A literal marker in data stays literal.
            start = 0
            for match in re.finditer(f"{DATA_MARKER}|{MAP_MARKER}", template):
                stream.write(template[start : match.start()])
                if match.group() == DATA_MARKER:
                    stream.write(_json_text())
                else:
                    stream.write("data:image/png;base64,")
                    stream.write(base64.b64encode(_relief_png()).decode("ascii"))
                start = match.end()
            stream.write(template[start:])
            stream.flush()
            os.fsync(stream.fileno())
        output.hardlink_to(stage)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New HTML file")
    args = parser.parse_args(argv)
    try:
        export(args.output)
    except Exception as exc:
        # The archive readers can also report framework-specific errors.
        parser.error(str(exc) or type(exc).__name__)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
