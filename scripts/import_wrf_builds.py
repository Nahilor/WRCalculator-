"""Read player builds from saved WildRiftFire guide pages into data/builds/wildriftfire.json (D-030).

WildRiftFire is a community guide site (user-approved as a source). Each saved page lives in
data/raw/wildriftfire/<date>/guide_<champion>.html and is never edited. Builds are what a guide
author recommends, not measured win rates. Item names are matched to data/items/items.json by
name; a name with no match is kept and listed under "unmatched".

Fetch a page (robots.txt allows /guide/):
  curl -A "WRCalculator-data-import/1.0" -o data/raw/wildriftfire/<date>/guide_<id>.html \\
       https://www.wildriftfire.com/guide/<id>
Usage: python scripts/import_wrf_builds.py <date>
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "builds" / "wildriftfire.json"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _names(fragment: str) -> list[str]:
    return [html.unescape(n).strip() for n in re.findall(r'<div class="name">([^<]+)</div>', fragment)]


def _block(page: str, kind: str, gid: str) -> str:
    m = re.search(rf'<div class="wf-champion__data__{kind}\s+data-block[^"]*" data-guide-id="{gid}">', page)
    if not m:
        return ""
    nxt = re.search(r'<div class="(?:wf-champion__data__\w+|skills-counters-block)\s+data-block', page[m.end():])
    return page[m.end(): m.end() + nxt.start()] if nxt else page[m.end():]


def _sections(block: str) -> dict[str, str]:
    parts = re.split(r'<div class="section (\w+)">', block)
    out: dict[str, str] = {}
    for kind, body in zip(parts[1::2], parts[2::2], strict=True):
        out.setdefault(kind, "")
        out[kind] += body
    return out


def parse(page: str, item_ids: dict[str, str]) -> dict[str, object]:
    title = re.search(r"<title>([^<]+)</title>", page)
    patch = re.search(r"Patch ([\d.]+\w?)", title.group(1) if title else "")
    author = re.search(r'class="byline">Author: <span>([^<]+)</span>', page)
    unmatched: set[str] = set()

    def ids(names: list[str]) -> list[str]:
        out = []
        for n in names:
            iid = item_ids.get(_norm(n))
            if iid is None:
                unmatched.add(n)
            out.append(iid or f"?{n}")
        return out

    builds = []
    for gid, label, rank in re.findall(
        r'<span(?: class="active")? data-guide-id="(\d+)">\s*<img[^>]*>\s*([^<]+?)\s*<span class="rank \w+">(\w)</span>',
        page,
    ):
        sec = _sections(_block(page, "items", gid))
        situational = []
        for body in re.split(r'<div class="section situation">', _block(page, "situational", gid))[1:]:
            when = re.search(r'<span class="situation"[^>]*>([^<]+)</span>', body)
            pair = ids(_names(body))
            if when and len(pair) == 2:
                situational.append({"when": html.unescape(when.group(1)).strip(), "replace": pair[0], "with": pair[1]})
        builds.append({
            "name": label.strip(), "guide_tier": rank,
            "final": ids(_names(sec.get("final", ""))),
            "core": ids(_names(sec.get("core", ""))),
            "boots": ids(_names(sec.get("boots", ""))),
            "situational": situational,
        })
    return {"patch": patch.group(1) if patch else None, "author": author.group(1) if author else None,
            "builds": builds, "unmatched": sorted(unmatched)}


def main() -> None:
    date = sys.argv[1]
    raw = ROOT / "data" / "raw" / "wildriftfire" / date
    items = json.loads((ROOT / "data" / "items" / "items.json").read_text(encoding="utf-8"))["items"]
    item_ids = {_norm(i["name"]): i["id"] for i in items}
    out = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {
        "source": "WildRiftFire guide pages (community; user-approved as a source)",
        "authority": "community_guide",
        "note": "What a guide author recommends, not measured win rates. Not verified.",
        "champions": {},
    }
    for page in sorted(raw.glob("guide_*.html")):
        cid = page.stem.removeprefix("guide_").replace("-", "_")
        entry = parse(page.read_text(encoding="utf-8"), item_ids)
        entry.update({"url": f"https://www.wildriftfire.com/guide/{page.stem.removeprefix('guide_')}",
                      "snapshot": str(page.relative_to(ROOT)).replace("\\", "/"), "fetched": date})
        out["champions"][cid] = entry
        print(f"{cid}: {len(entry['builds'])} builds, patch {entry['patch']}, unmatched {entry['unmatched']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
