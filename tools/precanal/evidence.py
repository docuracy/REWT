"""The evidence the pre-canal run decides from, per edge of the canal set (D-114, D-121).

Every source here is read as it lies under `data/`, and each row it yields says whether
it may leave `data/`:

- **the restricted set's waterways** (restricted deposit, D-117): read from `data/raw/restricted_set/`, the
  three national tracings and the fourth ID-only one, joined to `canalsattributes` in the
  TimeSlices database (read with `mdb-export`). **Restricted**: nothing derived from it
  may be committed, put under `docs/` or `published/`. Used only in the `full` mode.
- **OpenHistoricalMap** waterways, an Overpass extract kept under `data/interim/`. Used per
  element: CC0 and CC BY (NLS) ways are open; the 2013 seed and ways derived from it are
  CC BY-SA 2.0 and used in the `full` mode only, as a check. OHM types a way as canal or
  river but not the bed it took, so it gives dates here and never a verdict.
- **Printed gazetteers and the Local Acts table** (Priestley 1831, public domain;
  legislation.gov.uk, OGL v3), as rows of `data/interim/canal-dates-draft.csv` whose
  `class` is `redistributable`: Act and opening years, per waterway.

Nothing in this module names a waterway, a date or a place. What the restricted set says about any
particular channel is read at run time and written only under `data/`.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

ROOT = Path(__file__).resolve().parents[2]

RESTRICTED_SET = ROOT / "data" / "raw" / "restricted_set"
RESTRICTED_SET_FILES = {
    "se": "south_east_waterways/newwaterwaystraceJanuary9_2012.shp",
    "sw": "south_west_waterways/southwestwaterways27_03_2013.shp",
    "else": "waterways_everywhere_else/newwaterwaystrace02Feb2013.shp",
    "nov9": "newwaterwaystraceNov9backup.shp",
}
RESTRICTED_SET_DB = RESTRICTED_SET / "TimeSlices" / "waterways.accdb"
OHM = ROOT / "data" / "interim" / "precanal" / "evidence" / "ohm_ways.gpkg"
GAZETTEERS = ROOT / "data" / "interim" / "canal-dates-draft.csv"

OPEN_OHM = {"CC0", "CC BY (NLS)"}

# the restricted set's WATERWAY_TYPE, read as what the navigation was. A river type is a river
# made navigable; a canal type is a navigation built as a channel. Neither says what the
# bed had been before, which is why a canal type is not by itself `cut` where a river
# course lies lost beside it.
_RIVER_TYPES = {"IMPROVED RIVER", "RIVER", "RIVER NAVIGATION", "NAVIGATION", "TIDAL WATERWAY",
                "RIVER/CANAL", "IMPROVED RIVER/ CANAL", "IMPROVED RIVER/CANAL", "NAVIGABLE LAKE",
                "LAKE", "IMPROVED TIVER", "TIDAL RIVER IMPROVED", "CANAL/RIVER"}
_CANAL_TYPES = {"CANAL", "ARTIFICIAL RIVER", "DOCK", "DOCK AND SEAWAY", "WET DOCK", "SHIP CANAL",
                "CANAL/DOCK", "CANAL/ DRAIN", "IMPROVED RIVER - NEW CUT"}


def _year(v) -> float:
    m = re.search(r"\b(1[0-9]{3})\b", str(v)) if v is not None else None
    return float(m.group(1)) if m else np.nan


def _samples(lines: np.ndarray, step: float = 20.0) -> tuple[np.ndarray, np.ndarray]:
    """Points every `step` metres along each line, and the line each belongs to."""
    n = np.maximum(2, (shapely.length(lines) // step).astype(int) + 1)
    owner = np.repeat(np.arange(len(lines)), n)
    frac = np.concatenate([np.linspace(0, 1, k) for k in n])
    return shapely.line_interpolate_point(lines[owner], frac, normalized=True), owner


# --------------------------------------------------------------------------- the restricted set


def restricted_set_available() -> tuple[bool, str]:
    missing = [f for f in RESTRICTED_SET_FILES.values() if not (RESTRICTED_SET / f).exists()]
    if missing:
        return False, f"the restricted set's tracings are not under {RESTRICTED_SET}: {missing[0]}"
    if not RESTRICTED_SET_DB.exists():
        return False, f"the restricted set's attribute database is missing: {RESTRICTED_SET_DB}"
    if shutil.which("mdb-export") is None:
        return False, "mdb-export (mdbtools) is not installed, so canalsattributes cannot be read"
    return True, ""


def restricted_set_lines():
    """the restricted set's lines, deduplicated, with their attributes and a class each:
    `canal`, `river`, `converted` (a river course turned into a canal) or `unattributed`.
    Restricted (D-117): the frame never leaves this process except under `data/`."""
    import geopandas as gpd

    ok, why = restricted_set_available()
    if not ok:
        raise FileNotFoundError(why)
    out = subprocess.run(["mdb-export", str(RESTRICTED_SET_DB), "canalsattributes"],
                         check=True, capture_output=True, text=True).stdout
    attrs = pd.read_csv(io.StringIO(out), dtype=str)
    attrs["ID"] = pd.to_numeric(attrs["ID"], errors="coerce")

    parts = []
    for tag, f in RESTRICTED_SET_FILES.items():
        g = gpd.read_file(RESTRICTED_SET / f).set_crs(27700, allow_override=True)
        g = g[g.geometry.notna() & ~g.geometry.is_empty]
        d = {"file": tag, "ID": pd.to_numeric(g["ID"], errors="coerce").to_numpy(),
             "geometry": g.geometry.to_numpy()}
        for col, name in (("NAME", "NAME"), ("WATERWAY__", "WATERWAY_TYPE"),
                          ("DATE_OPEN", "DATE_OPEN"), ("OPEN_EARLI", "OPEN_EARLIEST"),
                          ("CLOSED", "CLOSED"), ("COMMENTS", "COMMENTS")):
            d["shp_" + name] = g[col].to_numpy() if col in g else None
        parts.append(gpd.GeoDataFrame(d, crs=27700))
    s = pd.concat(parts, ignore_index=True)
    s = s.loc[~pd.DataFrame({"id": s["ID"], "w": s.geometry.to_wkb()}).duplicated()]
    s = s[s["ID"].fillna(0) != 0].merge(attrs, on="ID", how="left")
    for c in ("NAME", "WATERWAY_TYPE", "DATE_OPEN", "OPEN_EARLIEST", "CLOSED", "COMMENTS"):
        s[c] = s[c].fillna(s["shp_" + c].replace({"0": None, "": None}))
    s = s.drop(columns=[c for c in s.columns if c.startswith("shp_")]).reset_index(drop=True)

    name = s["NAME"].fillna("").str.upper()
    typ = s["WATERWAY_TYPE"].fillna("").str.upper().str.strip()
    comments = s["COMMENTS"].fillna("").str.upper()
    cutname = name.str.contains(r"\bCUT\b|CANAL|DRAIN|DIKE|DYKE")
    cls = np.where(typ.isin(_RIVER_TYPES) & ~cutname, "river",
          np.where(typ.isin(_CANAL_TYPES) | cutname, "canal",
          np.where(name.str.contains("RIVER|NAVIGATION"), "river",
          np.where(name == "", "unattributed", "other"))))
    before = name.str.split("/").str[0]
    after = name.str.split("/").str[1:].str.join("/").fillna("")
    converted = ((name.str.contains("/") & before.str.contains("RIVER|NAVIGATION")
                  & ~before.str.contains("CANAL") & after.str.contains("CANAL"))
                 | comments.str.contains(r"CONVERTED TO [A-Z ]*CANAL|BECAME PART OF THE [A-Z ]*CANAL"
                                         r"|FROM \d{4} [A-Z ]*CANAL", regex=True))
    s["cls"] = np.where(converted, "converted", cls)
    s["opened"] = [o if o == o else e for o, e in zip(s["DATE_OPEN"].map(_year),
                                                       s["OPEN_EARLIEST"].map(_year))]
    return s


def restricted_set_evidence(lines: np.ndarray, names: list[str], every_line: np.ndarray,
                      sat=None, within: float = 50.0, lost_share: float = 0.25,
                      lost_within: float = 1000.0) -> pd.DataFrame:
    """Per line of `lines` (the canal-set edges, EPSG:27700): the share of 20 m samples
    within `within` metres of a the restricted set line of each class, the restricted set's verdict for it, and
    the opening year of the best-matching canal record.

    `every_line` is the whole network, used to find the restricted set river lines that today's
    network no longer follows (more than `lost_share` of their length over `within` from
    it). A
    canal stretch beside such a line, whose comment says it was bypassed, cut or converted
    by a canal of this waterway's name, replaced the river: the river's water now runs in
    it. A lost line that does not name the canal settles nothing.
    """
    s = restricted_set_lines() if sat is None else sat
    keep = s["cls"].isin(["canal", "river", "converted"]).to_numpy()
    s = s.loc[keep].reset_index(drop=True)
    geoms = s.geometry.to_numpy()
    tree = shapely.STRtree(geoms)
    pts, owner = _samples(lines)
    pi, si = tree.query(pts, predicate="dwithin", distance=within)
    hits = pd.DataFrame({"edge": owner[pi], "pt": pi, "cls": s["cls"].to_numpy()[si], "sat": si})
    n = np.bincount(owner, minlength=len(lines)).astype(float)
    share = {}
    for c in ("canal", "river", "converted"):
        h = hits[hits["cls"] == c].drop_duplicates("pt")
        share[c] = np.bincount(h["edge"], minlength=len(lines)) / n

    # The canal record along most of each edge, for its opening year.
    canal_hits = hits[hits["cls"] == "canal"].drop_duplicates(["pt", "sat"])
    best = (canal_hits.groupby(["edge", "sat"]).size().reset_index(name="k")
            .sort_values(["edge", "k", "sat"], ascending=[True, False, True])
            .drop_duplicates("edge").set_index("edge")["sat"])
    opened = np.full(len(lines), np.nan)
    opened[best.index.to_numpy()] = s["opened"].to_numpy()[best.to_numpy()]

    # River lines today's network no longer follows, commented as bypassed or replaced.
    riv = s[s["cls"].isin(["river", "converted"])].reset_index(drop=True)
    rpts, rown = _samples(riv.geometry.to_numpy())
    near_net = np.zeros(len(rpts), bool)
    near_net[shapely.STRtree(every_line).query(rpts, predicate="dwithin", distance=within)[0]] = True
    off = 1 - np.bincount(rown, weights=near_net, minlength=len(riv)) / np.bincount(rown, minlength=len(riv))
    why = riv["COMMENTS"].fillna("").str.upper()
    lost = riv[(off > lost_share) & why.str.contains(r"BYPASS|CUT AND|CONVERTED|REPLACED", regex=True)]
    lost_names = lost["COMMENTS"].fillna("").str.upper().to_numpy()
    li, ei = shapely.STRtree(lost.geometry.to_numpy()).query(lines, predicate="dwithin",
                                                            distance=lost_within) \
        if len(lost) else (np.array([], int), np.array([], int))
    replaced = np.zeros(len(lines), bool)
    for e, j in zip(li, ei):
        canal = re.sub(r"\s+", " ", names[e].upper().replace("&", "AND")).strip()
        if canal and "CANAL" in canal and canal in lost_names[j]:
            replaced[e] = True

    c, r, v = share["canal"], share["river"], share["converted"]
    verdict = np.select(
        [v >= 0.5, (r >= 0.5) & (c >= 0.5), r >= 0.5, (c >= 0.5) & replaced, c >= 0.5],
        ["converted", "conflict", "river", "replaced", "canal"], default="")
    return pd.DataFrame({"sat_canal": c.round(2), "sat_river": r.round(2),
                         "sat_converted": v.round(2), "sat_verdict": verdict,
                         "sat_opened": opened})


# --------------------------------------------------------------------------- OHM


def ohm_dates(lines: np.ndarray, open_only: bool, within: float = 50.0) -> pd.DataFrame:
    """Per line: the start year of an OHM canal way running along at least half of it,
    and that way's licence. In open mode only CC0 and CC BY (NLS) ways are read."""
    import geopandas as gpd

    empty = pd.DataFrame({"ohm_opened": np.full(len(lines), np.nan),
                          "ohm_licence": np.full(len(lines), "", object)})
    if not OHM.exists():
        return empty
    g = gpd.read_file(OHM)
    g = g[(g["waterway"] == "canal") & (g["start_date"].fillna("") != "")]
    if open_only:
        g = g[g["lic"].isin(OPEN_OHM)]
    g = g.reset_index(drop=True)
    if not len(g):
        return empty
    pts, owner = _samples(lines)
    pi, gi = shapely.STRtree(g.geometry.to_numpy()).query(pts, predicate="dwithin", distance=within)
    h = pd.DataFrame({"edge": owner[pi], "pt": pi, "way": gi}).drop_duplicates()
    n = np.bincount(owner, minlength=len(lines))
    k = h.groupby(["edge", "way"]).size().reset_index(name="k")
    k = k[k["k"] >= 0.5 * n[k["edge"]]].sort_values(["edge", "k", "way"],
                                                    ascending=[True, False, True])
    k = k.drop_duplicates("edge")
    out = empty.copy()
    out.loc[k["edge"].to_numpy(), "ohm_opened"] = g["start_date"].map(_year).to_numpy()[k["way"]]
    out.loc[k["edge"].to_numpy(), "ohm_licence"] = g["lic"].to_numpy()[k["way"]]
    return out


# --------------------------------------------------------------------------- gazetteers


def gazetteer_dates() -> pd.DataFrame:
    """Per waterway, from the redistributable rows only: the Act year and the opening
    year, each with its source. Priestley first, then the Local Acts table."""
    cols = ["waterway", "act", "act_source", "gaz_opened", "gaz_opened_source"]
    if not GAZETTEERS.exists():
        return pd.DataFrame(columns=cols)
    d = pd.read_csv(GAZETTEERS, dtype=str)
    d = d[d["class"] == "redistributable"]
    d = d[d["source"].str.startswith(("Priestley", "Chronological Table"), na=False)]
    d["src"] = np.where(d["source"].str.startswith("Priestley"), "Priestley 1831",
                        "Chronological Table of Local Acts (OGL v3)")
    d["act"] = d["act_or_inception"].map(_year)
    d["gaz_opened"] = d["opened"].map(_year)
    d = d.sort_values(["waterway", "src"], ascending=[True, False])   # Priestley first
    rows = []
    for w, g in d.groupby("waterway"):
        a = g.dropna(subset=["act"]).head(1)
        o = g.dropna(subset=["gaz_opened"]).head(1)
        rows.append((w, a["act"].iat[0] if len(a) else np.nan, a["src"].iat[0] if len(a) else "",
                     o["gaz_opened"].iat[0] if len(o) else np.nan,
                     o["src"].iat[0] if len(o) else ""))
    return pd.DataFrame(rows, columns=cols)
