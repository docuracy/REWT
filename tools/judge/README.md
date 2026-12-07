# Judging page

    .venv/bin/python tools/judge/server.py      # http://127.0.0.1:8031/

Work down the dead ends, largest first. For each, look, then say which it is: a connector,
a link drawn backwards, two lines that already meet, or a real end. Give a reason and the
evidence; for the six-inch first edition, name the sheet. The map is evidence for where
water passes today, never for when (INLAND.md).

**Preview** shows what the saved judgements and this one would free. **Save** keeps it
under `data/interim/pending/`. **Apply** adds the saved ones to `data/curated/`; then run
`bin/rewt build`, review the diff and commit. The page shows the network of the last build.

Local only: it uses NLS layers that stay off the public viewer (D-043).
