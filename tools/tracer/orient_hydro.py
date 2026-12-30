"""Direction of every link: the hydrological replacement for the link-count Dijkstra of flow.orient().

Why. Counting links as the cost of a route is arbitrary: the survey cuts tidal reaches into many short links,
so an estuary looks far away and a run of long traced links looks near. It decided the Don below Stainforth
the wrong way (the north branch ran INTO the Don). Here the cost is metres of channel, the tide is the base
level, a channel is one unit, heights and the survey's own directions weigh in, and a short table of
documented directions (conf/directions.csv) overrides the rest. Every decision is labelled with its rule.

Order of evidence:
  0  hard: every link drains, no cycle, no sink; the sea gives no water to a channel
  1  a documented direction (a ruling) stands; so does the survey's, turning one costs far more than any
     length, tilted by the chain's heights and by how much surveyed river lies upstream of it (a main river
     is dearer to turn than a ditch)
  2  a free link does not leave the head of a surveyed river (a head has no upstream, so water joins it);
     a free chain does not climb a height difference beyond 3 sigma
  3  within those, a node's exit is the shortest route to base level in METRES, tidal water counting at
     TIDAL_F, so the number of links an estuary is cut into does not matter
  4  a chain (links in series through two-link nodes) is one channel and runs one way
  5  an open free chain (both ends drain without it) is decided by height if decisive, else it runs INTO an
     end with no other inflow, else towards the end nearer base level; the last of these is for review
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra


def chains(n, u, v, brk):
    """As flow.chains, but a chain also ends at any node in `brk` (the outlets: a channel does not run through the sea)."""
    m = len(u)
    deg = np.bincount(np.concatenate([u, v]), minlength=n)
    thru = (deg == 2) & ~brk
    at = [[] for _ in range(n)]
    for i in range(m):
        at[int(u[i])].append(i); at[int(v[i])].append(i)
    cid = np.full(m, -1); sign = np.zeros(m, int); ends = []
    for start in np.flatnonzero(~thru & (deg > 0)).tolist():
        for i0 in at[start]:
            if cid[i0] >= 0:
                continue
            c = len(ends); node = start; i = i0
            while True:
                cid[i] = c
                fwd = int(u[i]) == node
                sign[i] = 1 if fwd else -1
                nxt = int(v[i]) if fwd else int(u[i])
                if not thru[nxt] or u[i] == v[i]:
                    ends.append((start, nxt)); break
                node = nxt
                i = next(j for j in at[node] if j != i)
                if cid[i] >= 0:
                    ends.append((start, nxt)); break
    return cid, sign, ends

FLIP = 1e8; RULED = 1e13; HEAD = 1e7; UPHILL = 1e7; TIDAL_F = 0.01; KSIG = 3.0


def chain_fall(n, u, v, z, sig, bad_link, brk):
    """(cid, sign, ends, fall per chain a->b, sigma per chain); NaN where a chain has a `bad_link` or no height."""
    cid, sign, ends = chains(n, u, v, brk)
    nc = len(ends)
    a = np.array([e[0] for e in ends]); b = np.array([e[1] for e in ends])
    fall = z[a] - z[b]; s = np.hypot(sig[a], sig[b])
    bad = np.zeros(nc, bool); ok = cid >= 0
    np.logical_or.at(bad, cid[ok], bad_link[ok])
    fall[bad] = np.nan
    return cid, sign, a, b, fall, s


def orient_hydro(n, u, v, fixed, length, tidal, z, sig, zsrc, outlets, lake, ruled=None):
    """For links u -> v (the stored direction; `fixed` where the survey or a ruling gives it), the flow direction.
    `ruled` marks documented directions: never turned. Returns flip, tree, dist, why, rule, stats, root."""
    from flow import check
    m = len(u); fixed = np.asarray(fixed, bool)
    ruled = np.zeros(m, bool) if ruled is None else np.asarray(ruled, bool)
    isout = np.zeros(n, bool); isout[outlets] = True
    # --- chain heights. Not used on tidal water or lakes (level), nor where an end height is assumed or interpolated
    soft = np.isin(zsrc, ["sea-assumed", "interpolated"]) | ~np.isfinite(z)
    bad_link = tidal | lake
    cid, sign, ca, cb, cfall, csig = chain_fall(n, u, v, z, sig, bad_link, isout)
    cfall[soft[ca] | soft[cb]] = np.nan
    lf = np.where(cid >= 0, cfall[cid] * sign, np.nan)          # fall along the stored direction, per link
    ls = np.where(cid >= 0, csig[cid], np.nan)
    agree = np.isfinite(lf) & (lf > KSIG * ls); contra = np.isfinite(lf) & (lf < -KSIG * ls)
    # --- how much surveyed river lies above each fixed link, in the survey's own directions (km): a proxy for area
    up = np.zeros(m)
    if True:
        fi = np.flatnonzero(fixed); fu_, fv_ = u[fi], v[fi]
        indeg = np.bincount(fv_, minlength=n); outd = np.bincount(fu_, minlength=n)
        order = np.argsort(fu_, kind="stable"); st = np.searchsorted(fu_[order], np.arange(n + 1))
        inflow = np.zeros(n); stack = np.flatnonzero((indeg == 0) & (outd > 0)).tolist()
        while stack:
            a = stack.pop()
            for k in order[st[a]:st[a + 1]]:
                i = fi[k]; up[i] = inflow[a] / outd[a] + length[i] / 1000
                b = fv_[k]; inflow[b] += up[i]; indeg[b] -= 1
                if indeg[b] == 0:
                    stack.append(b)
    flipc = FLIP * np.where(contra, 0.2, np.where(agree, 3.0, 1.0)) * (1.0 + np.log10(1.0 + up))
    flipc = np.where(ruled, RULED, flipc)
    # --- the search, from the outlets upstream, in metres
    leff = np.maximum(length, 1.0) * np.where(tidal, TIDAL_F, 1.0)
    n_out = np.bincount(u[fixed], minlength=n); n_in = np.bincount(v[fixed], minlength=n)
    head = (n_out > 0) & (n_in == 0) & ~isout
    # arc p -> c means water runs c -> p. Stored direction u -> v: arc (v, u) is WITH the flow.
    w_with = leff + np.where(~fixed, np.where(head[u], HEAD, 0.0) + np.where(contra, UPHILL, 0.0), 0.0)
    w_agst = leff + np.where(fixed, flipc, np.where(head[v], HEAD, 0.0) + np.where(agree, UPHILL, 0.0))
    df = pd.DataFrame({"a": np.concatenate([v, u]), "b": np.concatenate([u, v]),
                       "w": np.concatenate([w_with, w_agst]), "l": np.concatenate([np.arange(m)] * 2)})
    df = df[df.a != df.b].sort_values("w").drop_duplicates(["a", "b"])
    g = coo_matrix((df.w.to_numpy(), (df.a.to_numpy(), df.b.to_numpy())), shape=(n, n)).tocsr()
    src = np.unique(outlets)
    dist, pred, srcs = dijkstra(g, directed=True, indices=src, min_only=True, return_predecessors=True)
    arc = dict(zip(zip(df.a.tolist(), df.b.tolist()), df.l.tolist()))
    flip = np.zeros(m, bool); tree = np.zeros(m, bool)
    for c in np.flatnonzero(pred >= 0).tolist():
        p = int(pred[c]); i = arc[(p, c)]
        tree[i] = True; flip[i] = int(u[i]) == p and int(v[i]) == c
    why = np.full(m, "", object)
    why[tree & fixed & flip] = "topology"
    off = ~tree & ~fixed
    flip[off] = (dist[v[off]] > dist[u[off]]) & np.isfinite(dist[u[off]])
    rule = np.full(m, "", object)
    rule[tree & ~fixed] = "tree"; rule[off] = "base-level"
    # --- chains as units
    nc = len(ca)
    rows_of = [[] for _ in range(nc)]
    for i in np.flatnonzero(cid >= 0).tolist():
        rows_of[cid[i]].append(i)
    stats = dict(series=0, height=0, dry_end=0, base_level=0, open_chains=0, reverted=0)
    along = lambda i: (sign[i] > 0) != bool(flip[i])            # True when link i now runs a -> b of its chain
    # 4: a chain with surveyed links that all run one way: its free links run with them
    open_chains = []
    for c in range(nc):
        r = rows_of[c]
        if ca[c] == cb[c] or not r:
            continue
        fx = [i for i in r if fixed[i]]; fr = [i for i in r if not fixed[i]]
        if not fr:
            continue
        if fx:
            d = {along(i) for i in fx}
            if len(d) == 1:
                want = d.pop()
                if isout[ca[c] if want else cb[c]]:              # the sea gives no water to a channel
                    continue
                for i in fr:
                    if along(i) != want:
                        flip[i] = ~flip[i]; rule[i] = "series"; stats["series"] += 1
            continue
        # wholly free. Committed when an end's only way out (its tree link) lies in the chain.
        d = {along(i) for i in r if tree[i]}
        tr = [i for i in r if tree[i]]
        first_a = [i for i in r if (u[i] == ca[c] or v[i] == ca[c])]
        first_b = [i for i in r if (u[i] == cb[c] or v[i] == cb[c])]
        a_exit_in = any(tree[i] and along(i) for i in first_a)          # a drains into the chain
        b_exit_in = any(tree[i] and not along(i) for i in first_b)
        if a_exit_in or b_exit_in:
            want = a_exit_in
            for i in r:
                if along(i) != want:
                    flip[i] = ~flip[i]; rule[i] = "series"; stats["series"] += 1
            continue
        open_chains.append(c)
    stats["open_chains"] = len(open_chains)
    # 5: open free chains
    deg = np.bincount(np.concatenate([u, v]), minlength=n)
    open_chains = [c for c in open_chains if deg[ca[c]] > 1 and deg[cb[c]] > 1 or isout[ca[c]] or isout[cb[c]]]
    inchain = np.full(m, -1); 
    for c in open_chains:
        inchain[rows_of[c]] = c
    def set_chain(c, want, name):
        for i in rows_of[c]:
            if along(i) != want:
                flip[i] = ~flip[i]
            rule[i] = name
    decided = {}
    for c in open_chains:                                       # heights first
        if np.isfinite(cfall[c]) and abs(cfall[c]) > KSIG * csig[c]:
            set_chain(c, cfall[c] > 0, "height"); decided[c] = "height"
    for _ in range(20):                                          # then dry ends, to a fixed point
        fu = np.where(flip, v, u); fv = np.where(flip, u, v)
        changed = False
        for c in open_chains:
            if decided.get(c) == "height":
                continue
            mask = inchain != c
            ina = np.count_nonzero((fv == ca[c]) & mask); inb = np.count_nonzero((fv == cb[c]) & mask)
            if isout[ca[c]] != isout[cb[c]]:
                want, nm = bool(isout[cb[c]]), "base-level"
            elif (ina == 0) != (inb == 0):
                want, nm = inb == 0, "dry-end"
            else:
                want, nm = bool(dist[ca[c]] > dist[cb[c]]) if dist[ca[c]] != dist[cb[c]] else bool(ca[c] > cb[c]), "base-level"
            cur = {along(i) for i in rows_of[c]}
            if cur != {want} or decided.get(c) != nm:
                changed = changed or cur != {want}
                set_chain(c, want, nm); decided[c] = nm
        if not changed:
            break
    for c, nm in decided.items():
        stats[{"height": "height", "dry-end": "dry_end", "base-level": "base_level"}[nm]] += 1
    # 0: cycles. Turn back, to the base-level order, the rule-5 chains found in cycles; then the survey's own loops as before
    for _ in range(50):
        fu = np.where(flip, v, u); fv = np.where(flip, u, v)
        cyc = check(n, fu, fv, src)["cycle"]
        if not cyc.any():
            break
        cs = {int(inchain[i]) for i in np.flatnonzero(cyc & (inchain >= 0)) if decided.get(int(inchain[i])) in ("height", "dry-end")}
        if cs:
            for c in cs:
                set_chain(c, bool(dist[ca[c]] > dist[cb[c]]), "base-level (cycle)"); decided[c] = "reverted"; stats["reverted"] += 1
            continue
        up_ = ((dist[fu] < dist[fv]) | ((dist[fu] == dist[fv]) & (fu < fv))) & ~tree & cyc
        if not up_.any():
            up_ = np.zeros(m, bool); up_[np.flatnonzero(cyc & ~tree & ~ruled)[0]] = True
        up_ &= ~ruled
        why[up_ & fixed] = "cycle"; flip ^= up_
    return dict(flip=flip, tree=tree, dist=dist, why=why, rule=rule, stats=stats, srcs=srcs)
