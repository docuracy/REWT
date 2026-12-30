"""The public site can be found: every page has a plain title and description, a canonical address and a share
image, and the sitemap lists exactly the pages that have them."""
import re
import struct
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SEO = yaml.safe_load((DOCS / "_data" / "seo.yml").read_text(encoding="utf-8"))
CONFIG = yaml.safe_load((DOCS / "_config.yml").read_text(encoding="utf-8"))


def _page_for(path):
    p = path.strip("/")
    if not p:
        return DOCS / "index.md"
    if path.endswith("/"):
        return DOCS / p / "index.md"
    return DOCS / f"{p}.md"


def test_every_listed_page_exists_and_has_a_title_and_a_description_of_the_right_length():
    for path, v in SEO.items():
        assert _page_for(path).exists(), f"{path} has no source page"
        assert 20 <= len(v["title"]) <= 90, f"{path}: title {len(v['title'])} characters"
        assert 100 <= len(v["description"]) <= 185, f"{path}: description {len(v['description'])} characters"


def test_every_navigation_page_is_listed():
    for item in CONFIG["nav"]:
        url = item["url"]
        if url == "/viewer/":
            continue
        assert url in SEO, f"{url} is in the navigation but not in seo.yml, so it would not be found"


def test_no_two_pages_share_a_title_or_a_description():
    titles = [v["title"] for v in SEO.values()]; descs = [v["description"] for v in SEO.values()]
    assert len(set(titles)) == len(titles) and len(set(descs)) == len(descs)


def test_the_layout_emits_canonical_open_graph_and_twitter_tags():
    s = (DOCS / "_layouts" / "default.html").read_text(encoding="utf-8")
    for needle in ['rel="canonical"', 'og:title', 'og:description', 'og:url', 'og:image"', 'og:image:alt',
                   'twitter:card', 'summary_large_image']:
        assert needle in s, needle


def test_the_share_image_is_1280_by_640():
    b = (DOCS / "assets" / "og-image.png").read_bytes()
    assert b[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", b[16:24])
    assert (w, h) == (1280, 640)


def test_the_sitemap_is_made_from_the_same_list_and_adds_the_viewer():
    s = (DOCS / "sitemap.xml").read_text(encoding="utf-8")
    assert "site.data.seo" in s and "/viewer/" in s


def test_the_viewer_page_has_a_canonical_address_a_description_and_no_front_matter():
    s = (DOCS / "viewer" / "index.html").read_text(encoding="utf-8")
    assert not s.lstrip().startswith("---")
    assert '<link rel="canonical" href="https://docuracy.github.io/REWT/viewer/">' in s
    m = re.search(r'<meta name="description" content="([^"]+)"', s)
    assert m and 100 <= len(m.group(1)) <= 185
