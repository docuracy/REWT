# The tracer

**The tool that lets a reader draw a channel off a Victorian sheet.** [The scale of the
work](scale) says why it exists: the regional documentary research and the courses that only
the maps can recover are large enough that more hands would help. A tool that records who drew
what, on which sheet, makes pooled work trustworthy.

> **In use by the project, and not open to contributors.** The hand-traced lines of the
> [c.1550 network](limitations) were drawn with it, by the project itself. It runs on the
> project's own machines, and there is no public version to sign in to.
>
> **The key measurement has not been made:** whether two people tracing the same channel
> without seeing each other's work produce substantially the same line. Every argument on this
> page for pooling lines from many hands rests on it.
>
> The sections on contributors describe how the tool is meant to be opened up, not how it works
> now.

## What a contributor actually does

One place, one sheet, one channel. A task is a place where the Ordnance Survey lettered
*Old Course*, *New Cut* or a mill leat; the tool shows the historic sheet for it and asks for
two things: the line the sheet draws, and a statement of what that line replaces. **The
handing out is not built.** That needs the [work
queue](scale#old-courses-the-victorian-surveyors-labelled), which would turn those labelled
places into tasks.

**A contributor would draw, not edit.** The project's own version can also remove, restore,
split and join channels, which is how the c.1550 network was worked through. A contributor
would draw a channel that a sheet shows and could not move or delete anything in the published
network.

**Nobody types a year.** The tool computes the bound the evidence supports and shows it back
in words before recording it. A sheet surveyed in 1885 establishes that a channel was there
*by* 1885 and nothing about when it began, so the tool says: *this says the channel existed by
1885, and nothing about when it began.* A free-text year field invites a guess, and a guess is
indistinguishable from evidence once it is in the file.
[How a date is recorded](epochs#how-a-date-is-recorded) is the model behind that.

**Where the sheet has no survey year, the tool says so.** That is the normal case for the
seamless layers, which are composites of many sheets and carry no single survey date. An
absent bound reads as *deliberately unbounded*, but what is true here is *nobody knows*, so
the tool records an explicit unknown.

**A computed date is not automatically an honest one.** Taking the typing away removes one
failure and opens another: the tool inventing a date on the contributor's behalf and
presenting it as measured. A missing survey year that coerces to zero yields a well-formed
bound asserting the channel existed by the year nought. It is plausible in shape, checkable
by nothing, and far more convincing on a screen than a guess a person typed. The refusals
have to be tested, not designed.

## Why snapping exists, and what it is not

**So that two people tracing the same channel produce substantially the same line.** That is
why the tool is a tool and not a form. Without it, geometry from different hands is not
comparable and cannot be pooled.

**That claim is currently untested**, and the entire volunteer strand rests on it. A
proportion of tasks would be assigned twice, **blind**, and the distance between the resulting
pairs of traces measured. Blindness is arranged by how the work is handed out, not by asking
people to tick a box, because an agreement figure is worthless if half the contributors
forgot. The distribution is a publishable result in its own right and a precondition for
trusting anything else contributed.

## Two people, one basin

**This section describes a design, not an artefact.** Neither the hold on a basin nor the queue
that would hand the basins out has been built. What follows is the specified shape and the
reasoning behind it, written down before building.

Work is handed out **a basin at a time**, and a contributor holds it while they are in it.

The basin is the unit because it is the unit a *person* learns: its drainage pattern, the
sheets that cover it, the local vocabulary for a mill channel. The second hour in a basin is
faster than the first. Forty places in forty valleys are forty unrelated ten-minute puzzles,
but forty places in one valley are an afternoon's work in a landscape you have come to know.

**The hold is real.** It is taken atomically, so two people cannot both believe they have it,
and it **lapses after thirty minutes without activity**. The timeout is long because the
drawing is quick and the deciding is slow: a shorter one would take a basin away from someone
in the middle of reading a sheet. A lapsed hold can be claimed by anyone, and the record says
who took it from whom, so an abandoned basin resolves itself.

Whether the screen shows a **name** or only *someone else* is a setting. Showing less is a
**courtesy, not a protection**: the record is readable by anyone with access to the
repository, so not rendering a name changes what is polite, not what is disclosed. A
contributor needs to know that someone holds the basin and for how long. The name is useful in
a small named group and is exposure in a large one.

**The interface never says *locked*.** It says who holds it and how long is left, because
that is what is known.

**Two people in one basin is sometimes correct.** The hold prevents *accidental* double-work.
The deliberate kind is [how the agreement between two tracings is
measured](#why-snapping-exists-and-what-it-is-not), and it is arranged when the work is handed
out. The tool does not forbid two people on one channel. It arranges that on purpose, blind,
and reports the distance between what they draw.

## How the ink is followed

**Most of these sheets are monochrome outline editions**, so a detector looking for blue
water finds nothing on them. The tool decides which method applies **from the pixels in front
of it, not from the sheet's name**. On a monochrome sheet the ink describes roads, railways
and parish boundaries as readily as rivers, so the tool may only search among ink the
contributor has already pointed at. It does not go looking.

**It does more than snap a line to the pixels.** Where the surveyor drew two banks, it finds
the middle between them and measures how wide the channel is at that point, across several
transects. Where there is no middle to find, it says so and leaves the vertex where the hand
put it. **Both answers are reported in words as the line is drawn.** A reach where the tool
keeps declining tells the contributor something about the sheet.

<figure class="sheet-figure narrow">
  <div class="frames">
    <img src="{{ '/assets/maps/tracer-lea-at-ware.jpg' | relative_url }}"
         alt="The tracer on the six-inch second edition at Ware: a traced line along the Lea past the wharves, seven of its vertices drawn solid where a hand placed them and six drawn hollow where the tool moved them to the middle of the channel, each ringed in white so it stays legible where it falls on printed ink.">
  </div>
  <figcaption><strong>The assist choosing itself, vertex by vertex.</strong> The Lea
  at Ware past the wharves, on the six-inch. <strong>Seven vertices are left where the hand put
  them; six are moved to the middle and drawn hollow.</strong> A frame in which every vertex
  had been moved would show a tool that had stopped discriminating.
  <strong>Ink-following produced nothing here, and was right not to:</strong>
  this reach is drawn as two banks, so the ink is the edges and not the middle. The clicks are
  the ones already recorded in the paired traces, replayed, not composed for the photograph. Printed under the map is the tool's own account of
  what it last did, in its own words: <em>Moved 0.7 m to the middle. The channel is 26.6 m
  wide here, measured across 7 transects.</em> Every marker carries a white ring, which is why the ones
  crossing the lettering of <em>Wharves</em> can still be read.
  <span class="credit">Reproduced with the permission of the National Library of
  Scotland.</span></figcaption>
</figure>

**Both operations belong on the six-inch**, chosen per reach, not per sheet. Ordnance Survey
draws a channel as one line below a certain *ground* width and as two banks above it, so a
single sheet carries both: a leat as one stroke, a navigable river as a pair of banks. A tool
that chose by which sheet was loaded would be wrong on every wide river.

**There are two reasons the six-inch is the surface**, and neither is resolution. The [work
queue](scale#old-courses-the-victorian-surveyors-labelled) is a transcription of the
six-inch's *own* labels, so every task points at something lettered on those sheets. On a
different survey a contributor would be hunting for a caption that is not there. And the
six-inch is served seamlessly across England and Wales where the 25-inch is county by county,
so a national queue meets a national sheet.

The interface says as much where a contributor will read it: *a leat is a single stroke and a
navigable river is a pair of banks, often on the same sheet.*

**The assist has a limit that cannot be tuned away.** Two roughly parallel lines a constant
distance apart are a channel, and are also a lane, a gap between terraces, a railway. **No
test of the local pixels separates them.** Asked for the strongest such feature anywhere in
Ware, the assist returns a railway, and is correct about the geometry in every particular. The
missing knowledge comes from the contributor, who knows they are following a watercourse.
Nothing in the raster does.

<figure class="sheet-figure narrow">
  <div class="frames">
    <img src="{{ '/assets/maps/centring-let-loose-at-ware.jpg' | relative_url }}"
         alt="A square of the six-inch second edition at Ware, three quarters of a kilometre across, with every point the centring assist accepts as a channel marked in blue. The marks follow the river and the New River, and equally follow the terraced streets, the railway and the ranges of malthouses.">
  </div>
  <figcaption><strong>The same assist, asked everywhere instead of where a contributor
  points.</strong> Every blue mark is a place it accepted as a channel and measured a width
  for. It finds the Lea and the New River, and also the terraces, the railway and the malthouse
  ranges, which are likewise two roughly parallel lines a constant distance apart.
  <strong>This is why it is confined.</strong> The knowledge that separates a channel from a
  street is the contributor's, so the assist may only search among ink they have already
  indicated.
  <span class="credit">Reproduced with the permission of the National Library of
  Scotland.</span></figcaption>
</figure>

**It is an assistant, not an interpreter**, and the interface says so. Three design rules
follow:

- **Snapping is a separate switch from tracing.** Ink runs out, forks, and is crossed by
  roads. Where it does, the only honest line is one a person draws, and the tool must let
  them draw it without pretending otherwise.
- **Blank paper is never snapped to.** Outside coverage, or where a tile is refused, a
  uniform field produces a confident-looking line and a false account of how it was made.
  The tool refuses.
- **Which vertices were placed by hand and which by the algorithm is visible while
  tracing**, not only recorded in the file. A machine-placed vertex looks more authoritative
  than a drawn one but is only a reading of ink a person pointed at. The contributor is the
  person most likely to over-trust it in the moment, and a provenance field only a later
  reader sees does nothing for them. **This one is built**: a hand's vertex, a moved one and a
  followed one each draw differently, and a machine-laid run is drawn to look like less of a
  judgement than a placed point.

## What happens between the clicks

A channel bends, and two clicks are two points. **Whatever the tool draws between them is an
assertion nobody made.** A straight segment says the channel runs straight from one click to
the other, which round a meander is false. The question was which inference is least wrong,
and how a reader is told which one was used.

**The first answer did not work.** A curve that guessed the bend from the neighbouring clicks
measured **between three per cent worse and seven per cent better** than plain straight
segments on two genuinely sinuous reaches. It did nothing and saved nobody a click. A guess
made from points a meander's width apart carries nothing about the bend between them. So the
tool now lets a contributor **state** the direction the water leaves a point instead of
inferring it, and that does measurably better. It is not a precision instrument. Pointing
roughly the right way is enough, and an interface that demanded more would put the tool out of
reach of the people it exists for. It cannot rescue clicking too sparsely, a limit that was
predicted before the gesture was built.

**A curve somebody shaped and a curve the tool guessed are kept apart in the record**, along
with the clicks and the drags as they were made. A point on the first derives from something a
person stated while looking at the sheet, a point on the second from an assumption nobody
checked. A later reader can rebuild the line instead of having to trust it.

**Whether any of this helps two people agree is unmeasured.** The whole volunteer strand rests
on that claim, and a drag is a new thing for two contributors to disagree about. Every
distance above is between the tool and the ink. The distance that matters is between one
person and another.

## Who may use it

At present, only the project. If it is opened, access would be controlled: invited contributors,
with their traces recorded [under their own names](aims). That is a disclosure as well
as a credit, and would be said when they sign up. How a contributor would be admitted is not
settled.

**That would not restrict access to the maps.** The historic sheets are served by the National
Library of Scotland, and controlling who uses this tool does nothing to protect them.

The terms on which those sheets are served [could not be traced](evidence#maps-that-show-the-valley-before-the-dam),
and what this project does about that is recorded.

## What a trace carries

Every contributed line records the sheet it was read from, which vertices a hand placed and
which the algorithm did, who drew it, and when. A reader can use these to weigh the line, and
[the terms on which traced lines can be
re-used](evidence#licensing-and-why-this-repository-is-structured-as-it-is) depend on what they
were drawn over, so the fields let them be treated separately.

Traces are kept as an append-only record, under the project's ordinary rule: **nothing is
deleted to correct it.** A trace supersedes, and the line it replaces stays in the record,
marked as superseded, so that a reader can tell a correction from an omission.

---

| | |
|---|---|
| [The scale of the work](scale) | why the tool exists, and how much there is |
| [Evidence](evidence) | what the sheets can say, and on what terms |
| [Temporality](epochs) | how a date is recorded, and why nobody types one |
