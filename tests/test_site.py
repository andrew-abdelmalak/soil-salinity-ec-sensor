"""Static integrity and policy checks for the GitHub Pages prototype in site/."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

REPO_ROOT = Path(__file__).resolve().parents[1]
SITE_DIR = REPO_ROOT / "site"
INDEX_HTML = SITE_DIR / "index.html"

ALLOWED_EXTERNAL_PREFIXES = ("https://github.com/andrew-abdelmalak/soil-salinity-ec-sensor",)
ALLOWED_EXTERNAL_EXACT = {
    "https://github.com/andrew-abdelmalak",
}
COURSE_LABEL_RE = re.compile(
    r"\b(?:Milestone|MS[1-9]\d*|MCTR|ELCT|CSEN|Group\s+\d+|Team\s+\d+)\b",
    re.IGNORECASE,
)
CSS_URL_RE = re.compile(r"url\((['\"]?)([^)'\"]+)\1\)")


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for attr, value in attrs:
            if attr in {"href", "src"} and value is not None:
                self.refs.append((attr, value.strip()))


def _collect_refs(html: str) -> list[tuple[str, str]]:
    parser = _LinkCollector()
    parser.feed(html)
    return parser.refs


def test_site_local_refs_exist() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    refs = _collect_refs(html)
    assert refs, "Expected href/src references in site/index.html"

    for attr, value in refs:
        if not value or value.startswith(("#", "data:", "mailto:", "http://", "https://")):
            continue

        parsed = urlsplit(value)
        if parsed.path == "pdfjs/web/viewer.html":
            file_args = parse_qs(parsed.query).get("file", [])
            assert len(file_args) == 1, f"Expected ?file= on PDF.js link: {value}"
            pdf_target = (SITE_DIR / "pdfjs" / "web" / file_args[0]).resolve()
            expected_docs_pdf = (REPO_ROOT / "docs" / pdf_target.name).resolve()
            assert expected_docs_pdf.is_file(), (
                f"PDF target for {attr}={value!r} not found at {expected_docs_pdf}"
            )
            continue

        target = (SITE_DIR / parsed.path).resolve()
        assert target.is_file(), f"Missing local {attr} target: {value} -> {target}"

    for _, css_url in CSS_URL_RE.findall(html):
        if css_url.startswith(("data:", "http://", "https://", "#")):
            continue
        target = (SITE_DIR / urlsplit(css_url).path).resolve()
        assert target.is_file(), f"Missing local CSS url() target: {css_url} -> {target}"


def test_site_external_refs_restricted_to_repo() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    for attr, value in _collect_refs(html):
        if not value.startswith(("http://", "https://")):
            continue
        assert value in ALLOWED_EXTERNAL_EXACT or any(
            value.startswith(prefix) for prefix in ALLOWED_EXTERNAL_PREFIXES
        ), f"Disallowed external {attr}: {value}"
        assert not (value.lower().endswith(".pdf") and "/blob/" in value), (
            f"PDF must be served via PDF.js viewer, not GitHub blob: {value}"
        )

    for _, css_url in CSS_URL_RE.findall(html):
        assert not css_url.startswith(("http://", "https://")), (
            f"Disallowed external CSS url(): {css_url}"
        )


def test_site_no_em_dash_or_course_labels() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "\u2014" not in html, "Found em dash (U+2014) in site/index.html"
    matches = COURSE_LABEL_RE.findall(html)
    assert not matches, f"Found course labels in site/index.html: {matches}"


def _parse_window_js_data(path: Path, prefix: str) -> dict:
    assert path.is_file(), f"Missing chart data file: {path}"
    raw = path.read_text(encoding="utf-8").strip()
    assert raw.startswith(prefix), f"{path.name} must start with {prefix!r}"
    payload = raw[len(prefix) :].rstrip(";\n ")
    data = json.loads(payload)
    assert isinstance(data, dict) and data, f"{path.name} parsed to empty or non-object JSON"
    return data


def test_site_chart_data_files_exist_and_parse() -> None:
    core = _parse_window_js_data(SITE_DIR / "assets" / "data.js", "window.EC_DATA=")
    assert {"comp", "dyn", "static1", "static2"}.issubset(core)
    assert len(core["comp"]["t"]) == 1001

    plates = _parse_window_js_data(SITE_DIR / "assets" / "plates-data.js", "window.EC_PLATES=")
    assert {"bode", "lin", "dyn100", "compI"}.issubset(plates)
    assert len(plates["bode"]["f"]) == 1000
    assert len(plates["lin"]["r"]) == 100
    assert len(plates["dyn100"]["t"]) == 1277
    assert len(plates["compI"]["comp"]) == len(core["comp"]["t"])


def test_ask_the_paper_assets_and_markup() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'href="#ask"' in html
    assert 'id="ask"' in html
    assert 'id="ask-form"' in html
    assert 'id="ask-input"' in html
    assert 'id="ask-status"' in html
    assert 'id="ask-results"' in html

    ask_js = (SITE_DIR / "ask.js").read_text(encoding="utf-8")
    assert "\u2014" not in ask_js, "Found em dash (U+2014) in site/ask.js"
    assert "cdn.jsdelivr.net" not in ask_js
    assert "unpkg.com" not in ask_js
    assert "./vendor/transformers/transformers.min.js" in ask_js

    index_raw = (SITE_DIR / "search-index.json").read_text(encoding="utf-8")
    assert "\u2014" not in index_raw, "Found em dash (U+2014) in site/search-index.json"
    index = json.loads(index_raw)
    assert index["model"] == "Xenova/all-MiniLM-L6-v2"
    assert index["dtype"] == "q8"
    assert len(index["passages"]) > 0

    vendor = json.loads((REPO_ROOT / "scripts" / "vendor.json").read_text(encoding="utf-8"))
    paths = {entry["path"] for entry in vendor["files"]}
    assert {
        "transformers/transformers.min.js",
        "ort/ort-wasm-simd-threaded.asyncify.mjs",
        "ort/ort-wasm-simd-threaded.asyncify.wasm",
    } <= paths
    for entry in vendor["files"]:
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), f"Bad sha256 for {entry['path']}"


def test_fetch_vendor_verifies_and_rejects_stale_digest(tmp_path: Path, monkeypatch) -> None:
    """fetch_vendor writes matching bytes and rejects a stale or mismatched SHA-256."""
    import hashlib
    import io
    import sys
    import tarfile

    import pytest

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import fetch_vendor

    payload = b"export const ok = true;\n"
    expected_sha = hashlib.sha256(payload).hexdigest()

    def fake_package(_name: str, _version: str) -> tuple[tarfile.TarFile, dict]:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            info = tarfile.TarInfo("package/dist/demo.js")
            info.size = len(payload)
            tar.addfile(info, io.BytesIO(payload))
        buf.seek(0)
        return tarfile.open(fileobj=buf, mode="r"), {}

    monkeypatch.setattr(fetch_vendor, "package", fake_package)

    good_manifest = tmp_path / "vendor-good.json"
    good_manifest.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "package": "demo",
                        "version": "1.0.0",
                        "file": "dist/demo.js",
                        "path": "demo/demo.js",
                        "sha256": expected_sha,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch_vendor, "MANIFEST", good_manifest)
    good_out = tmp_path / "good"
    fetch_vendor.fetch(good_out)
    assert (good_out / "demo" / "demo.js").read_bytes() == payload

    stale_manifest = tmp_path / "vendor-stale.json"
    stale_manifest.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "package": "demo",
                        "version": "1.0.0",
                        "file": "dist/demo.js",
                        "path": "demo/demo.js",
                        "sha256": "0" * 64,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch_vendor, "MANIFEST", stale_manifest)
    stale_out = tmp_path / "stale"
    with pytest.raises(SystemExit, match="sha256 does not match vendor.json"):
        fetch_vendor.fetch(stale_out)
    assert not (stale_out / "demo" / "demo.js").exists()
