"""Fetch bridges, fords, weirs and watermills (with coordinates, in the UK) from Wikidata (CC0).

    .venv/bin/python tools/infrastructure/fetch_wikidata.py

Writes data/raw/wikidata_infrastructure/{bridge,ford,weir,watermill}.csv (gitignored). Each row is an item with
its coordinate, class and any inception (P571), official opening (P1619) or start time (P580) with the date's
precision. Wikidata is crowd-sourced: the layer marks these rows low confidence.
"""
from __future__ import annotations

import pathlib
import sys
import time
import urllib.parse
import urllib.request

OUT = pathlib.Path(__file__).resolve().parents[2] / "data" / "raw" / "wikidata_infrastructure"
UA = "REWT-research (river network c.1550; infrastructure layer)"
CLASSES = {"bridge": ("Q12280", True), "ford": ("Q12743", False), "weir": ("Q1066997", True), "watermill": ("Q185187", True)}


def query(q: str) -> bytes:
    req = urllib.request.Request("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q}),
                                 headers={"User-Agent": UA, "Accept": "text/csv"})
    with urllib.request.urlopen(req, timeout=290) as r:
        return r.read()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (qid, sub) in CLASSES.items():
        cls = f"?cls wdt:P279* wd:{qid} ." if sub else f"VALUES ?cls {{wd:{qid}}}"
        q = ("SELECT ?item ?itemLabel ?coord ?inc ?incp ?open ?openp ?start ?startp ?cls ?clsLabel WHERE { "
             f"?item wdt:P31 ?cls . {cls} ?item wdt:P17 wd:Q145 ; wdt:P625 ?coord . "
             "OPTIONAL { ?item p:P571/psv:P571 [wikibase:timeValue ?inc; wikibase:timePrecision ?incp] } "
             "OPTIONAL { ?item p:P1619/psv:P1619 [wikibase:timeValue ?open; wikibase:timePrecision ?openp] } "
             "OPTIONAL { ?item p:P580/psv:P580 [wikibase:timeValue ?start; wikibase:timePrecision ?startp] } "
             'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }')
        data = query(q)
        (OUT / f"{name}.csv").write_bytes(data)
        print(name, data.count(b"\n"), "lines", file=sys.stderr)
        time.sleep(2)


if __name__ == "__main__":
    main()
