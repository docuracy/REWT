# Flow model: scoped extensions, not built (26 Dec 2026; Fable scoping, figures unverified)

## Land cover (optional layer, switch off by default)
- Turc runoff is climate-only. Add `runoff = Turc - k_w*(woodland_1550 - woodland_ref) + k_u*E*(impervious_1550 - impervious_ref)`
  as separate columns (`q_mean_landcover_m3s`, `landcover_factor`); never alter `q_mean_m3s`.
- Today's cover from OpenMap Local `woodland` and `building` (OGL): national woodland 11.1%, buildings 1.9%; Thames at
  Teddington 14.3% / 2.7%; Lea 10.9% / 4.9%; Medway 19.4%, Arun 25.6%, Wey 26.0% woodland.
- Mean-flow effect (assumptions, not measurements): removing today's urban cover about -4% nationally, -8% Thames,
  -20% Lea (upper bounds); each extra 10 points of woodland -1% to -4% nationally. Peaks and baseflow change more.
- c.1550 woodland was probably 8-10% of England, no more than today: the change is WHERE and what (no upland conifer,
  more Weald), so a national total plus a place-name rank surface (GB1900, CC0, held; Rackham's method, as premodern-rivers
  `rivers/woodland.py` did) is the honest input. It orders the country; it cannot set a total. Validate by rank only.
- BUILT, then revised 27 Dec 2026: central 8% (6 to 10%), the two ancient-woodland inventories (OGL) as a floor, today's
  other woodland dropped from the prior; reasoning and sources in `landcover.py` and `docs-landcover.md`.
## Tidal flow (order of magnitude, factor 1.5-2 at best)
- Prism = (tidal-water area landward of a section - half the foreshore) x tidal range; peak = pi x prism / 44,712 s;
  ebb = peak + freshwater, flood = peak - freshwater; "minimum" is slack water (zero). Accumulate wet area down the tidal
  links with `accumulate()`; cut the open sea off by a seaward limit.
- MISSING: tidal range. Not held. Candidates (licences unverified): EOT20 (CC BY 4.0, includes M4), Coastal Flood Boundary
  2018 (OGL, ABP note), BODC tide gauges (own licence).
- Double tides: Solent and Southampton Water (double high), Poole to Weymouth (double low): flag, and use the M4/M2 ratio
  where above about 0.1-0.2. The c.1550 prism on the Thames, Humber, Wash, Severn levels and Dee was larger than today's
  embanked shape gives.
