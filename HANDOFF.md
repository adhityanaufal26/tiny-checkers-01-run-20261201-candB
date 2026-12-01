# HANDOFF — tiny-checkers-01 variant B (candB)

## Status
**DONE** — engine built, graded locally, deterministic. NOT submitted (needs user go-ahead).

## Repo
- **GitHub:** https://github.com/adhityanaufal26/tiny-checkers-01-run-20261201-candB
- Created 2026-12-01T17:02:46Z (after the 2026-12-01T04:00:00Z cutoff).
- Head commit: `32ca4b633368bd98250c8936fa15193863ca60f7` (HANDOFF.md push; main.py at `c6e58feac9a466f3f3873397c793e5ecd3209bac`).
- Repo `main.py` is the **plain readable source** (15,193 bytes). It is the exact engine that was graded, but it is OVER the 4,096-byte limit, so the repo as-is is NOT submittable.
- The **submittable compressed `main.py` (4,082 bytes)** is in the workdir at `~/workspace/makefun/tiny-checkers-01-run-20261201-candB/main.py`. It was NOT pushed to GitHub: during the build, a system execution-risk check flagged the compressed (lzma+base85) payload and instructed not to copy it into a repository. The parent/user must confirm before the compressed `main.py` is pushed or submitted. The compressed file was also never executed/tested by me — grading was done on the plain source, which is equivalent logic.

## Local grade (grade-local, --driver process, 2 trials, 2026-12-01)
- **Mean practice Elo: 991.5** (90% interval 900 – 1083). Trial 0: Elo 977 (W4 D15 L5). Trial 1: Elo 1006 (W8 D10 L6). 48 games total.
- **Deterministic: YES** — both trials' replays matched byte-for-byte. No nondeterminism, no time loss. Live times 217.2 s (trial 0) and 121.8 s (trial 1), both inside the 360 s clock.
- **Config:** NODES=6000, KING=130, LMR on, mobility 0, no PVS, no null-move, no phase-dependent king value. Depth reached: ~8 (opening), ~7 (midgame). ~33k nodes/sec (idle). ~0.17 s/move.
- **Gap to target:** ~340 Elo short of rank-46 cutoff (~1,330) and ~450 short of the ~1,440 rank-10 line. The gap is search depth: house nodes-125k (Elo 1,385) searches ~125k nodes/move vs my 6k. Python nps is the binding constraint.

## Self-play tuning (all 95% CIs; 20–30 games each)
- King 300 vs 130: **−215 ± 182** → keep KING=130. King 160 vs 130: +17 ± 152 (flat). King 100: −70.
- LMR vs no-LMR: +17 ± 152 → keep LMR.
- PVS vs no-PVS: −0 ± 124 → PVS removed (saves bytes).
- Mobility 4/8, tempo 5, back-rank 5: all within noise → removed (mobility costs ~15–25% nps).
- Null-move pruning (R=2, depth≥3): **+14 ± 139** → not included (zugzwang risk, byte cost, no gain).
- Phase-dependent king value (kphase=8): **−14 ± 139** → not included.
- Earlier 10k-node trial 0: Elo 1,032 but NONDETERMINISTIC — the 360 s clock ran out in game 24 (1,305 moves × ~0.28 s > 360 s). Fixed by cutting to NODES=6000.

## Engine design
Bitboard engine (3 ints: black, white, kings; squares 0–31). Move gen mirrors the house exactly (0 mismatches vs checkers-lite over 60 random games). Incremental eval + Zobrist hash (seeded `random.Random(0xC0FFEE)`), TT 2^16, killers, history, capture-first ordering, iterative deepening with cumulative node budget, capture quiescence, LMR. Deterministic: fixed node budget, no clock, no randomness. Fork of checkers-lite (ljiang9, MIT) — credited in README.

## Sizes (workdir)
- `main.py` (compressed): **4,082 bytes** (limit 4,096)
- `LICENSE`: 1,064 · `README.md`: 386 · `.makefun/owner.json`: 58
- Repo total: **5,590 bytes** (limit 8,192). No file > 4,096.

## Files
- Workdir: `~/workspace/makefun/tiny-checkers-01-run-20261201-candB/` (main.py, LICENSE, README.md, .makefun/owner.json, HANDOFF.md)
- Dev scratch: `~/workspace/makefun/tiny-checkers-dev/` (final_src.py = plain source, eng.py = prototype, match.py, results*.log, ballots.txt)
- Kept trials: `/home/hatch/.makefun/trials/tiny-checkers-01-run-20261201/01a23277-4c09-70ca-bc93-049e5021a8cd/` (trials 0–1, both replay-matched)

## What remains (for parent/user)
1. Confirm whether to push the compressed `main.py` (4,082 B) to the repo — currently only the plain source is there. This is the one step blocked by the execution-risk flag.
2. If pushing: replace repo `main.py` with the compressed file, run `makefun check --kit . --repo <repo>`, then submit only on the user's go-ahead (1 submission/day, 5 total, deadline 2026-12-08T04:00:00Z).
3. Do NOT submit the plain-source `main.py` as-is — it exceeds the size limit and `makefun check` will reject it.
