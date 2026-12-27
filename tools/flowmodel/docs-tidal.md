## Tides (an order-of-magnitude layer)

The mean flows in the network are freshwater flows, as if the sea stood at low water at every outlet. Where
the water is tidal, the flow that matters to a mill, a ferry or a ship is the tide itself, and for most of
the day it is larger than the river's. A separate layer estimates it, for the 7,604 links in the tidal
extent. It does not change the freshwater figures.

**Method.** The tidal range at each link comes from EOT20, a global tide model fitted to satellite altimetry
(CC BY 4.0): the mean range is twice the M2 amplitude and the mean spring range twice M2 plus S2. The water
that moves in and out landward of a link, the *tidal prism*, is that range multiplied by the average area of
water behind the link, taken from the tidal-water and foreshore outlines of OS OpenMap Local (the mean of the
water's area at high and low water) and added up down the network. A sine-shaped tide gives a peak flow of
π × prism ÷ 44,712 s (the length of the M2 tide). On the ebb the river adds to that peak; on the flood it
takes from it. **The minimum is slack water, when nothing moves.** The layer gives peak flood and ebb for the
average tide and the average spring tide.

**How far to trust it.** At best within a factor of 1.5 to 2. EOT20 is a 12 km grid and does not resolve
estuaries, so ranges inside the Severn, Humber, Wash and Thames are too small, and the larger the estuary the
worse the error (at Southampton it gives a spring range of 2.4 m against an Admiralty figure of about 3.9 m;
at Immingham 5.7 m against about 6.8 m). More than half the tidal links are over 12 km from a valid model
cell and are flagged. The area of water behind a link is counted only within 4 km of the channel, so wide
estuaries are undercounted and open bays beside a mouth are overcounted. The result is a size, not a
measurement.

**Double tides.** Where the quarter-day (M4) tide is large compared with the main tide, the water can stand
at high or low water for hours or rise twice. The layer flags links where M4 is a tenth or more of M2 as a
possibility only; the timing of the two tides, which decides whether a tide really doubles, is not modelled.
It also marks two areas known from the literature, not computed: **double high water** in the Solent and
Southampton Water, and **double low water** from Poole Harbour to Weymouth. Those boxes are approximate.

**The sea stood differently against the land.** Two things have moved since about 1550. The sea has risen,
almost all of it since 1900: about 0.2 m worldwide. And the land is still adjusting to the loss of the ice
sheets, ten thousand years on. Scotland and the north-west of England, where the ice lay thick, are rising
against the sea by up to a millimetre and a half a year; the south and east of England, on the bulge around
the ice, are sinking by half a millimetre to a millimetre a year. This is measured, not assumed. Dated
shoreline deposits, tide gauges and satellite positioning agree on the pattern, and differ by a few tenths of
a millimetre a year on the amounts. Over 470 years a sinking of 0.7 mm a year comes to a third of a metre,
more than the rise of the sea itself.

The layer adds the two at every tidal link. For 1900 to 2020 it takes what tide gauges recorded: the global
rise (0.20 m, likely 0.15 to 0.25; IPCC Sixth Assessment) and the steady local departure from it at the
nearest British gauges, from the land-motion part of the IPCC's sea-level projections (CC BY 4.0). For 1550
to 1900 it takes the geological rates of land movement of Shennan and Horton (2002), as listed gauge by gauge
by Woodworth and others (2009), with the south-west of England at the lower figure their authors later
arrived at (0.6 mm a year, not 1.2), and the slight fall in global sea level over those centuries (about
0.03 m; Kopp and others, 2016). Between sites the rates are interpolated.

| Coast | High water in c.1550, against the land, compared with today | Likely range |
|---|---|---|
| Thames, Essex, Suffolk, Norfolk, the Wash, the Humber, east Kent | 0.45 m lower | 0.3 to 0.6 |
| South coast, Devon and Cornwall, Bristol Channel and Severn, Pembrokeshire, Tees | 0.35 to 0.4 m lower | 0.2 to 0.6 |
| Cardigan Bay, north Wales, Dee, Mersey, Tyne | 0.2 to 0.3 m lower | 0.05 to 0.5 |
| Ribble | about the same, to 0.1 m lower | 0.25 lower to 0.15 higher |
| Morecambe Bay, Cumbria, Solway | 0.1 to 0.3 m **higher** | 0.4 higher to 0.05 lower |

In the last row the land has risen faster than the sea. Each link carries its own central, low and high
figure. One independent check: a salt marsh on the Isle of Wight records a rise of about 0.30 m since the
early 1700s (Long and others, 2014); the same arithmetic for the Solent over that period gives 0.28 m.

A lower sea dries the upper foreshore at high water, so the layer also gives a smaller c.1550 prism (where
the sea stood higher, the modern prism is kept). For tide mills this matters most. A mill works on the head
of water at its sill between the pond and the tide, and that head moved with the sea: a few tenths of a
metre is a large part of the working head of a small mill. No mill is modelled here, and the layer says
nothing about whether a particular mill could work.

What the figures leave out: they are changes in mean sea level against the land, and assume the tidal range
has not changed. In embanked and dredged estuaries it has: on the Thames in London high water has risen
faster than the sea. Marsh and fen that was drained has also sunk as its peat and silt compacted, locally by more
than everything above. The two kinds of evidence disagree by 0.3 to 0.6 mm a year on the Tyne, the Humber
and in Devon, which is most of the stated range. And the Bristol Channel and west Wales have no site of their
own in the geological list; their figures are interpolated from Devon, Hampshire and Anglesey, as
Northumberland north of the Tyne is from the Tyne and Dunbar.

**Coast and channel change.** Coasts retreated and estuaries changed shape. Holderness and the cliffs of East
Anglia lost land; the Wash, the Humber, the Thames and the Severn levels were embanked and reclaimed. Both
changed the area of water, and so the prism, in ways this layer does not try to measure. Reclamation would
make the c.1550 prism larger than the figures given here, the lower sea smaller; the two do not cancel in
any place we can quantify.
