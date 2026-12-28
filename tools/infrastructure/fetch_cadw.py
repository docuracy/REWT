"""Cadw listed buildings named for a crossing (bridge, pont, ford, ferry, weir), and their full reports.

    .venv/bin/python tools/infrastructure/fetch_cadw.py

The points come from Cadw's WFS on DataMapWales (OGL v3; attribution "Designated Historic Asset GIS Data, The
Welsh Historic Environment Service (Cadw)"). The report text (four workers, half a second apart, resumable) is read from the
`Report` link each record carries, for the date of construction. Written to data/raw/cadw/ (gitignored).
"""
from __future__ import annotations

import concurrent.futures
import json
import pathlib
import re
import time
import urllib.request

OUT = pathlib.Path(__file__).resolve().parents[2] / "data" / "raw" / "cadw"
UA = "REWT-research (river network c.1550; infrastructure layer)"


def main() -> None:
    feats = json.loads((OUT / "listed_crossings.json").read_text())["features"]
    todo = [f for f in feats if f["properties"].get("BroadClass") in ("Transport", None)
            or re.search(r"bridge|pont\b|ford\b|ferry", f["properties"]["Name"] or "", re.I)]
    if (OUT / "listed_mills.json").exists():          # listed buildings named mill, melin or felin: for the date of the mill
        seen = {f["properties"]["RecordNumber"] for f in todo}
        todo += [f for f in json.loads((OUT / "listed_mills.json").read_text())["features"] if f["properties"]["RecordNumber"] not in seen]
    f = OUT / "reports.jsonl"
    done = {json.loads(line)["id"] for line in f.open()} if f.exists() else set()
    todo = [ft for ft in todo if ft["properties"]["RecordNumber"] not in done]

    def get(ft):
        p = ft["properties"]
        time.sleep(0.5)                       # four workers, each half a second apart: about 8 requests a second at most
        try:
            req = urllib.request.Request(p["Report"], headers={"User-Agent": UA})
            return p["RecordNumber"], urllib.request.urlopen(req, timeout=90).read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print("fail", p["RecordNumber"], e, flush=True)
            return p["RecordNumber"], ""

    with f.open("a") as out, concurrent.futures.ThreadPoolExecutor(4) as pool:
        for n, (rid, txt) in enumerate(pool.map(get, todo)):
            if txt:
                out.write(json.dumps({"id": rid, "text": txt}) + "\n")
                out.flush()
            if n % 100 == 0:
                print(n, len(todo), flush=True)


if __name__ == "__main__":
    main()
