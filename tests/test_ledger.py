from tools.flowmodel import ledger as L


def test_ids_are_unique_checked_and_survive_corrections_splits_and_deletion():
    rows, c = L.update(["a", "b", "c"], "v1", rows=[])
    assert c == {"kept": 0, "born": 3, "retired": 0}
    ids = {r["link_key"]: r["rewt_id"] for r in rows}
    assert len(set(ids.values())) == 3 and all(L.valid(i) for i in ids.values())
    assert not L.valid(ids["a"][:-1] + ("0" if ids["a"][-1] != "0" else "1"))
    # a correction changes nothing about the key, so nothing about the id; b is deleted; c splits
    rows2, c = L.update(["a", "c~x", "c~y", "d"], "v2", rows=rows)
    assert c == {"kept": 1, "born": 3, "retired": 2}
    live = {r["link_key"]: r for r in rows2 if r["status"] == "live"}
    assert live["a"]["rewt_id"] == ids["a"]
    assert live["c~x"]["parents"] == ids["c"] and live["c~y"]["parents"] == ids["c"]
    old = {r["link_key"]: r for r in rows2 if r["status"] == "retired"}
    assert old["c"]["reason"] == "split" and old["b"]["retired"] == "v2"
    # an id is never reused, and no row is ever dropped
    rows3, _ = L.update(["a", "e"], "v3", rows=rows2)
    all_ids = [r["rewt_id"] for r in rows3]
    assert len(all_ids) == len(set(all_ids)) == len(rows3) and len(rows3) > len(rows2)
    assert {r["rewt_id"] for r in rows2} <= set(all_ids)
