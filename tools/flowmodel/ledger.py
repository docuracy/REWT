"""Permanent link identifiers (D-131).

    from tools.flowmodel import ledger
    links = ledger.assign(links, release="2026-12-v1", write=False)   # adds `rewt_id`

An identifier names ONE link for ever. It says nothing about the geometry, so correcting a line,
reversing its direction, renaming it or changing any attribute leaves it alone. The rules:

* **Correction** (realign, redraw, direction, any attribute): the id is kept.
* **Split**: the parent is retired and each child is given a new id, recorded as `parents`. A
  retired id never comes to mean a different stretch of water.
* **Merge or replacement** (a retrace, two links joined): the old ids are retired, the new link
  gets a new id, and the ledger records `parents`.
* **Deletion**: the id is retired with a reason. It is never reused.
* **Augmentation**: a new link gets a new id.

The ledger (`conf/link_ids.csv`) is a committed, public, append-only file. Each release adds rows
and changes `status` from `live` to `retired`; it never removes a row, so any id found in a
dataset, a paper or a citation can still be looked up and followed to its successors.

The match between a build and the ledger is by `link_key`, the build's own link identifier (an OS
identifier, or `tr~...`, `ohm~...`, `join:...` for ours; a split child's key starts with its
parent's, up to `~`). A key the build no longer has is retired. The id itself is opaque: `R`,
a Crockford base-32 counter and one check character, so a mistyped id is detected.
"""
from __future__ import annotations

import csv
import pathlib

LEDGER = pathlib.Path(__file__).resolve().parents[2] / "conf" / "link_ids.csv"
COLUMNS = ["rewt_id", "link_key", "status", "born", "retired", "parents", "reason"]
_ALPHA = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"          # Crockford base 32: no I, L, O, U


def _check(n: int) -> str:
    return _ALPHA[(n * 7 + 3) % 31]


def mint(n: int) -> str:
    """The identifier for counter `n` (1, 2, 3 ...): `R` + base-32 digits + a check character."""
    digits = ""
    m = n
    while m:
        digits = _ALPHA[m % 32] + digits
        m //= 32
    return "R" + digits.rjust(5, "0") + _check(n)


def valid(rewt_id: str) -> bool:
    try:
        body = rewt_id[1:-1]
        n = 0
        for ch in body:
            n = n * 32 + _ALPHA.index(ch)
        return rewt_id[0] == "R" and mint(n) == rewt_id
    except (ValueError, IndexError):
        return False


def read(path: pathlib.Path = LEDGER) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def parent_key(key: str) -> str:
    """The key a split child came from (`ohm~1~d4ce` -> `ohm~1`), or '' for an original."""
    return key.rsplit("~", 1)[0] if key.count("~") >= (2 if key.startswith(("tr~", "ohm~")) else 1) else ""


def update(keys: list[str], release: str, rows: list[dict] | None = None, reasons: dict | None = None) -> tuple[list[dict], dict]:
    """The ledger after a build whose links are `keys`. Pure: nothing is written. Returns the new
    rows and a count of what happened."""
    rows = [dict(r) for r in (read() if rows is None else rows)]
    reasons = reasons or {}
    live = {r["link_key"]: r for r in rows if r["status"] == "live"}
    now = set(keys)
    n = max((int(_decode(r["rewt_id"])) for r in rows), default=0)
    out = {"kept": 0, "born": 0, "retired": 0}
    for k in keys:
        if k in live:
            out["kept"] += 1
            continue
        n += 1
        pk = parent_key(k)
        parents = ""
        if pk and pk in live:
            parents = live[pk]["rewt_id"]
        rows.append({"rewt_id": mint(n), "link_key": k, "status": "live", "born": release,
                     "retired": "", "parents": parents, "reason": ""})
        out["born"] += 1
    byid = {r["link_key"]: r for r in rows if r["status"] == "live"}
    for k, r in live.items():
        if k not in now:
            r["status"], r["retired"] = "retired", release
            kids = [x["rewt_id"] for x in rows if x["parents"] == r["rewt_id"]]
            r["reason"] = reasons.get(k) or ("split" if kids else "removed or replaced")
            out["retired"] += 1
    return rows, out


def _decode(rewt_id: str) -> int:
    n = 0
    for ch in rewt_id[1:-1]:
        n = n * 32 + _ALPHA.index(ch)
    return n


def write(rows: list[dict], path: pathlib.Path = LEDGER) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: _decode(r["rewt_id"])))


def assign(links, release: str, write_ledger: bool = False, key: str = "link_id"):
    """`links` with a `rewt_id` column. With `write_ledger` the ledger file is updated (a release
    does this; an interim build must not, or it retires ids for links that merely moved on)."""
    rows, _ = update(sorted(str(k) for k in links[key]), release)
    if write_ledger:
        write(rows)
    live = {r["link_key"]: r["rewt_id"] for r in rows if r["status"] == "live"}
    out = links.copy()
    out["rewt_id"] = [live[str(k)] for k in links[key]]
    return out
