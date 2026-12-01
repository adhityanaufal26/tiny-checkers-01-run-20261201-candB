# tiny-checkers-01 (variant B)

A 4 KB checkers engine: bitboard alpha-beta with a transposition table,
killer/history move ordering, late-move reductions and capture
quiescence, fixed node budget (deterministic, no clock).

Fork of [ljiang9/checkers-lite](https://github.com/ljiang9/checkers-lite)
(MIT), rewritten from its move generator and eval into a bitboard search.
See LICENSE.
