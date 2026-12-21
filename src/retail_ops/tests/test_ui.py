"""The till and manager screens are served with everything they need."""
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "static"
PAGES = ("till", "manager")


def linked(text, pattern):
    return [link for link in re.findall(pattern, text) if not link.startswith("#")]


def test_root_opens_the_till(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/ui/till.html"


@pytest.mark.parametrize("page", PAGES)
def test_page_and_its_files(client, page):
    response = client.get(f"/ui/{page}.html")
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["content-security-policy"].startswith("default-src 'self'")
    assert response.headers["cache-control"] == "no-cache"
    assert 'dir="rtl"' in response.text
    links = linked(response.text, r'(?:href|src)="([^"]+)"')
    assert f"js/{page}.js" in links
    for link in links:
        assert client.get(f"/ui/{link}").status_code == 200, link


def test_fonts_are_served(client):
    fonts = linked((STATIC / "css/fonts.css").read_text(encoding="utf-8"), r"url\(\.\./([^)]+)\)")
    assert fonts
    for font in fonts:
        assert client.get(f"/ui/{font}").status_code == 200, font


def test_scripts_import_files_that_exist():
    for script in (STATIC / "js").glob("*.js"):
        for name in re.findall(r'from "\./([^"]+)"', script.read_text(encoding="utf-8")):
            assert (STATIC / "js" / name).is_file(), f"{script.name} imports {name}"


@pytest.mark.parametrize("page", PAGES)
def test_no_inline_code_the_policy_blocks(page):
    html = (STATIC / f"{page}.html").read_text(encoding="utf-8")
    assert not re.search(r'\sstyle="|\son\w+="|<script(?![^>]*\ssrc=)', html)
    for script in (STATIC / "js").glob("*.js"):
        assert 'style="' not in script.read_text(encoding="utf-8"), script.name


def test_api_answers_keep_their_own_headers(client):
    assert "content-security-policy" not in client.get("/health/live").headers
