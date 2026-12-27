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

**The sea was lower.** Relative to the land the sea has risen since about 1550 by something like half a metre
to a metre in the south and east of England and the Bristol Channel, less in the north (there the land has
been rising). These figures are an assumption, not a measurement: the evidence available was thin, and the
layer carries a central value and a range per region. A lower sea dries the upper foreshore at high water,
so the layer also gives a smaller c.1550 prism. For tide mills this matters most. A mill works on the head of
water at its sill between the pond and the tide, and that head moved with the sea; no mill is modelled here,
and the layer says nothing about whether a particular mill could work.

**Coast and channel change.** Coasts retreated and estuaries changed shape. Holderness and the cliffs of East
Anglia lost land; the Wash, the Humber, the Thames and the Severn levels were embanked and reclaimed. Both
changed the area of water, and so the prism, in ways this layer does not try to measure. Reclamation would
make the c.1550 prism larger than the figures given here, the lower sea smaller; the two do not cancel in
any place we can quantify.
