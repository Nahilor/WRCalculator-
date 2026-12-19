"""Snapshot official English Wild Rift champion text from wildrift.leagueoflegends.com.

Usage (needs network):  uv run python scripts/fetch_wr_localization.py [--locale en-us]

For the champion list page and each champion page, the page's embedded Next.js data
(``__NEXT_DATA__``) is parsed and the *unmodified* subtrees that carry player-facing text are
stored:

* list page: the ``characterCardGrid`` blade (champion names + page URLs)
* champion page: page ``title``/``url``/``locale``, the ``characterMasthead`` blade (name,
  title, roles) and the ``ABILITIES`` blade (ability names + English descriptions, in game
  order passive, Q, W, E, R)

The manifest records URL, UTC fetch time and the sha256 of each full HTML response, so the
extracted subtree can be traced to an exact download. Snapshots are immutable: a new fetch
writes a new dated folder. Run ``scripts/build_localization.py`` afterwards (offline).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
RAW_ROOT = ROOT / "data" / "raw" / "wildrift_site"
SITE = "https://wildrift.leagueoflegends.com"
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def _http_get(url: str, *, attempts: int = 4, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (wr-damage-lab localization snapshot)"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https host)
                return resp.read()
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(url)


def _page(html: bytes) -> dict[str, object]:
    m = _NEXT_DATA.search(html.decode("utf-8"))
    if m is None:
        raise ValueError("no __NEXT_DATA__ in page")
    return json.loads(m.group(1))["props"]["pageProps"]["page"]


def _ability_blade(blades: list[dict[str, object]]) -> dict[str, object] | None:
    for b in blades:
        header = b.get("header") or {}
        if isinstance(header, dict) and str(header.get("title", "")).upper() == "ABILITIES":
            return b
    return None


def fetch(locale: str = "en-us", raw_root: Path = RAW_ROOT) -> Path:
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out_dir = raw_root / locale / fetched_at[:10]
    if out_dir.exists():
        raise SystemExit(f"{out_dir} already exists; snapshots are immutable (delete it only if it is incomplete)")
    files: dict[str, dict[str, object]] = {}

    list_url = f"{SITE}/{locale}/champions/"
    list_html = _http_get(list_url)
    list_page = _page(list_html)
    grid = next(b for b in list_page["blades"] if b.get("type") == "characterCardGrid")  # type: ignore[index,union-attr]
    slugs = [
        re.search(r"/champions/([^/]+)/", str(it["action"]["payload"]["url"])).group(1)  # type: ignore[index,union-attr]
        for it in grid["items"]  # type: ignore[index]
    ]
    files["champions_list.json"] = {
        "url": list_url,
        "html_sha256": hashlib.sha256(list_html).hexdigest(),
        "data": {"locale": list_page.get("locale"), "characterCardGrid": grid},
    }

    def _one(slug: str) -> tuple[str, dict[str, object]]:
        url = f"{SITE}/{locale}/champions/{slug}/"
        html = _http_get(url)
        page = _page(html)
        blades = page["blades"]  # type: ignore[index]
        masthead = next((b for b in blades if b.get("type") == "characterMasthead"), None)  # type: ignore[union-attr]
        return slug, {
            "url": url,
            "html_sha256": hashlib.sha256(html).hexdigest(),
            "data": {
                "locale": page.get("locale"),
                "title": page.get("title"),
                "url": page.get("url"),
                "characterMasthead": masthead,
                "abilities": _ability_blade(blades),  # type: ignore[arg-type]
            },
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        for slug, rec in pool.map(_one, slugs):
            files[f"champions/{slug}.json"] = rec

    manifest = {"fetched_at_utc": fetched_at, "site": SITE, "locale": locale, "files": {}}
    for name, rec in sorted(files.items()):
        dest = out_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(rec["data"], ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        dest.write_bytes(body.encode("utf-8"))  # exact bytes (no newline translation)
        manifest["files"][name] = {  # type: ignore[index]
            "url": rec["url"],
            "html_sha256": rec["html_sha256"],
            "extract_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        }
    (out_dir / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    print(f"Fetched {len(slugs)} champion pages ({locale}) into {out_dir}")
    return out_dir


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--locale", default="en-us")
    args = ap.parse_args(argv)
    fetch(args.locale)


if __name__ == "__main__":
    main()
