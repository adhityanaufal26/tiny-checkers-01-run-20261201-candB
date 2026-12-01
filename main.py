# Tiny checkers engine for make.fun tiny-checkers-01-run-20261201.
# Fork of ljiang9/checkers-lite (MIT): same rules and move generation,
# rewritten as a bitboard alpha-beta engine with transposition table,
# killer/history ordering, LMR and capture quiescence.
import json, os, random, urllib.request, urllib.error

# ---- config (tuned by self-play; see HANDOFF.md) ----
KING = 130          # king value (100 = man); 130 beats 250/300 head-to-head
NODES = 6000        # node budget per move (fixed: deterministic, no clock)
LMR = True
TT_BITS = 16

ENV = os.environ.get("MAKEFUN_ENV_URL") or exit("MAKEFUN_ENV_URL is not set")
DR = (1, 1, -1, -1); DF = (-1, 1, -1, 1)
STEP = [-1] * 128; JUMP = [-1] * 128
for _sq in range(32):
    _r = _sq >> 2; _f = (_sq & 3) * 2 + (_r & 1)
    for _d in range(4):
        _r1, _f1 = _r + DR[_d], _f + DF[_d]
        if 0 <= _r1 < 8 and 0 <= _f1 < 8:
            STEP[_sq * 4 + _d] = _r1 * 4 + (_f1 >> 1)
        _r2, _f2 = _r + 2 * DR[_d], _f + 2 * DF[_d]
        if 0 <= _r2 < 8 and 0 <= _f2 < 8:
            JUMP[_sq * 4 + _d] = _r2 * 4 + (_f2 >> 1)
CROWN = (0xF0000000, 0xF)
BIT = [1 << i for i in range(32)]

BMAN = [99, 108, 104, 108, 100, 100, 100, 99, 101, 105, 105, 102, 104, 107, 107, 103, 106, 110, 110, 107, 111, 114, 114, 110, 115, 116, 116, 116, 100, 100, 100, 99]
BKING = [124, 130, 133, 127, 130, 136, 133, 127, 130, 136, 139, 133, 136, 142, 139, 133, 133, 139, 142, 136, 133, 139, 136, 130, 127, 133, 136, 130, 127, 133, 130, 124]
_rnd = random.Random(0xC0FFEE)
Z = [[_rnd.getrandbits(64) for _ in range(32)] for _ in range(4)]
ZS = _rnd.getrandbits(64)

class Engine:
    def __init__(self):
        tsz = 1 << TT_BITS
        self.TMASK = tsz - 1
        self.tt_key = [0] * tsz; self.tt_dep = [-1] * tsz
        self.tt_sco = [0] * tsz; self.tt_flg = [0] * tsz
        self.tt_mov = [0] * tsz; self.tt_cap = [0] * tsz
        self.MAXP = 130
        self.moves = [[0] * 256 for _ in range(self.MAXP)]
        self.caps = [[0] * 256 for _ in range(self.MAXP)]
        self.keys = [[0] * 256 for _ in range(self.MAXP)]
        self.kill = [[0, 0] for _ in range(self.MAXP)]
        self.killc = [[0, 0] for _ in range(self.MAXP)]
        self.hist = [0] * 2048
        self.undo = [0] * (self.MAXP * 9)
        self.nodes = 0; self.limit = 0; self.aborted = False

    def set_text(self, text):
        parts = text.split()
        sqs, side, quiet = parts[0], parts[1], int(parts[2])
        self.black = self.white = self.kings = 0
        for i, ch in enumerate(sqs):
            if ch == 'b': self.black |= 1 << i
            elif ch == 'B': self.black |= 1 << i; self.kings |= 1 << i
            elif ch == 'w': self.white |= 1 << i
            elif ch == 'W': self.white |= 1 << i; self.kings |= 1 << i
        self.side = 0 if side == 'b' else 1
        self.quiet = quiet
        self.game_ply = 0; self.ply_cap = 400
        self._hash(); self._eval_init()

    def _hash(self):
        h = 0
        m = self.black
        while m:
            l = m & -m; s = l.bit_length() - 1; m ^= l
            h ^= Z[0 if not (self.kings & l) else 1][s]
        m = self.white
        while m:
            l = m & -m; s = l.bit_length() - 1; m ^= l
            h ^= Z[2 if not (self.kings & l) else 3][s]
        if self.side: h ^= ZS
        self.hash = h

    def _eval_init(self):
        ev = 0; mat = 0; npc = 0
        m = self.black
        while m:
            l = m & -m; s = l.bit_length() - 1; m ^= l; npc += 1
            if self.kings & l: ev += BKING[s]; mat += KING
            else: ev += BMAN[s]; mat += 100
        m = self.white
        while m:
            l = m & -m; s = l.bit_length() - 1; m ^= l; npc += 1
            if self.kings & l: ev -= BKING[31 - s]; mat -= KING
            else: ev -= BMAN[31 - s]; mat -= 100
        self.ev = ev; self.mat = mat; self.npc = npc

    def evaluate(self):
        t = self.mat * (24 - self.npc)
        s = self.ev + (t // 96 if t >= 0 else -((-t) // 96))
        return s if self.side == 0 else -s

    def _add_jump(self, m, taken, ply, moves, caps, n):
        for i in range(n - 1, -1, -1):
            if (moves[i] & 31) != (m & 31): break
            if moves[i] == m and caps[i] == taken: return n
        moves[n] = m; caps[n] = taken
        return n + 1

    def _jumps(self, start, sq, king, first, last, occ, them, taken, crown, ply, moves, caps, n):
        anyc = False
        for d in range(first, last + 1):
            land = JUMP[sq * 4 + d]
            if land < 0 or occ & BIT[land]: continue
            mid = STEP[sq * 4 + d]
            if not them & BIT[mid]: continue
            anyc = True
            t = taken | (1 << mid)
            if not king and (crown >> land) & 1:
                n = self._add_jump(start | (land << 5) | 1024, t, ply, moves, caps, n)
            else:
                n = self._jumps(start, land, king, first, last, occ & ~(1 << mid), them & ~(1 << mid), t, crown, ply, moves, caps, n)
        if not anyc and taken:
            n = self._add_jump(start | (sq << 5), taken, ply, moves, caps, n)
        return n

    def gen(self, ply):
        us = self.black if self.side == 0 else self.white
        them = self.white if self.side == 0 else self.black
        kings = self.kings
        occ = us | them
        moves = self.moves[ply]; caps = self.caps[ply]
        n = 0
        m = us
        while m:
            l = m & -m; sq = l.bit_length() - 1; m ^= l
            king = kings & l
            if king: first, last = 0, 3
            elif self.side == 0: first, last = 0, 1
            else: first, last = 2, 3
            n = self._jumps(sq, sq, king, first, last, occ ^ l, them, 0, CROWN[self.side], ply, moves, caps, n)
        if n: return n
        m = us
        while m:
            l = m & -m; sq = l.bit_length() - 1; m ^= l
            king = kings & l
            first, last = (0, 3) if king else ((0, 1) if self.side == 0 else (2, 3))
            for d in range(first, last + 1):
                to = STEP[sq * 4 + d]
                if to < 0 or occ & BIT[to]: continue
                cr = 1024 if (not king and (CROWN[self.side] >> to) & 1) else 0
                moves[n] = sq | (to << 5) | cr; caps[n] = 0; n += 1
        return n

    def make(self, m, taken, ply):
        u = ply * 9
        self.undo[u:u+9] = [self.black, self.white, self.kings, self.side, self.quiet, self.hash, self.ev, self.mat, self.npc]
        frm = m & 31; to = (m >> 5) & 31; crowns = m & 1024
        us = self.side; them = us ^ 1
        was_king = (self.kings >> frm) & 1
        h = self.hash; ev = self.ev; mat = self.mat; npc = self.npc
        t = taken
        while t:
            l = t & -t; s = l.bit_length() - 1; t ^= l
            tk = (self.kings >> s) & 1
            if us == 0:
                h ^= Z[2 if not tk else 3][s]
                ev += BKING[31 - s] if tk else BMAN[31 - s]
                mat += KING if tk else 100
            else:
                h ^= Z[0 if not tk else 1][s]
                ev -= BKING[s] if tk else BMAN[s]
                mat -= KING if tk else 100
            npc -= 1
        if us == 0:
            h ^= Z[0 if not was_king else 1][frm]
            ev -= BKING[frm] if was_king else BMAN[frm]
            mat -= KING if was_king else 100
            now_king = was_king or crowns
            h ^= Z[0 if not now_king else 1][to]
            ev += BKING[to] if now_king else BMAN[to]
            mat += KING if now_king else 100
            self.black = (self.black ^ (1 << frm)) | (1 << to)
            self.white &= ~taken
        else:
            h ^= Z[2 if not was_king else 3][frm]
            ev -= BKING[31 - frm] if was_king else BMAN[31 - frm]
            mat -= KING if was_king else 100
            now_king = was_king or crowns
            h ^= Z[2 if not now_king else 3][to]
            ev += BKING[31 - to] if now_king else BMAN[31 - to]
            mat += KING if now_king else 100
            self.white = (self.white ^ (1 << frm)) | (1 << to)
            self.black &= ~taken
        kings = self.kings & ~taken
        if was_king: kings ^= (1 << frm) | (1 << to)
        elif crowns: kings |= 1 << to
        self.kings = kings
        self.quiet = 0 if taken else self.quiet + 1
        self.side = them
        self.hash = h ^ ZS
        self.ev = ev; self.mat = mat; self.npc = npc
        self.game_ply += 1

    def unmake(self, ply):
        u = ply * 9
        self.black, self.white, self.kings, self.side, self.quiet, self.hash, self.ev, self.mat, self.npc = self.undo[u:u+9]
        self.game_ply -= 1

    def order(self, ply, n, ttm, ttc):
        moves = self.moves[ply]; caps = self.caps[ply]; keys = self.keys[ply]
        k0, k1 = self.kill[ply]; c0, c1 = self.killc[ply]
        hist = self.hist
        hs = self.side * 1024
        kg = self.kings
        for i in range(n):
            m = moves[i]; c = caps[i]
            if m == ttm and c == ttc: s = 6000000
            elif c:
                s = 5000000 + (c.bit_count() * 4 + (c & kg).bit_count()) * 2 + (1 if m & 1024 else 0)
            elif m & 1024: s = 4000000
            elif m == k0 and c == c0: s = 3000001
            elif m == k1 and c == c1: s = 3000000
            else: s = hist[hs + (m & 1023)]
            keys[i] = s * 256 - i
        for i in range(1, n):
            m = moves[i]; c = caps[i]; k = keys[i]; j = i - 1
            while j >= 0 and keys[j] < k:
                moves[j + 1] = moves[j]; caps[j + 1] = caps[j]; keys[j + 1] = keys[j]; j -= 1
            moves[j + 1] = m; caps[j + 1] = c; keys[j + 1] = k

    def negamax(self, depth, alpha, beta, ply):
        self.nodes += 1
        if self.limit and self.nodes >= self.limit:
            self.aborted = True; return 0
        if self.quiet >= 40: return 0
        n = self.gen(ply)
        if n == 0: return -100000 + ply
        if self.game_ply >= self.ply_cap: return 0
        capture = self.caps[ply][0] != 0
        if ply >= self.MAXP or (depth <= 0 and not capture):
            return self.evaluate()
        if depth < 0: depth = 0
        ttm = -1; ttc = 0
        key = 0; slot = 0
        if depth > 0:
            left = self.ply_cap - self.game_ply
            key = (self.hash ^ (self.quiet * 2654435761) ^ (left if left <= 128 else 0)) & 0xFFFFFFFFFFFFFFFF
            slot = key & self.TMASK
            if self.tt_key[slot] == key:
                ttm = self.tt_mov[slot]; ttc = self.tt_cap[slot]
                if self.tt_dep[slot] >= depth:
                    s = self.tt_sco[slot]
                    if s > 100000 - 130: s -= ply
                    elif s < -100000 + 130: s += ply
                    fl = self.tt_flg[slot]
                    if fl == 1 or (fl == 2 and s >= beta) or (fl == 3 and s <= alpha):
                        return s
        self.order(ply, n, ttm, ttc)
        moves = self.moves[ply]; caps = self.caps[ply]
        a0 = alpha
        best = -100001; bm = moves[0]; bc = caps[0]
        for i in range(n):
            m = moves[i]; c = caps[i]
            self.make(m, c, ply)
            if LMR and depth >= 3 and i >= 3 and c == 0 and not (m & 1024):
                sc = -self.negamax(depth - 2, -beta, -alpha, ply + 1)
                if sc > alpha:
                    sc = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            else:
                sc = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            self.unmake(ply)
            if self.aborted: return 0
            if sc > best: best = sc; bm = m; bc = c
            if sc > alpha: alpha = sc
            if alpha >= beta:
                if c == 0 and not (m & 1024):
                    if not (self.kill[ply][0] == m and self.killc[ply][0] == 0):
                        self.kill[ply][1] = self.kill[ply][0]; self.killc[ply][1] = self.killc[ply][0]
                        self.kill[ply][0] = m; self.killc[ply][0] = 0
                    self.hist[self.side * 1024 + (m & 1023)] += depth * depth + 1
                break
        s = best
        if s > 100000 - 130: s += ply
        elif s < -100000 + 130: s -= ply
        self.tt_key[slot] = key; self.tt_dep[slot] = depth
        self.tt_sco[slot] = s; self.tt_mov[slot] = bm; self.tt_cap[slot] = bc
        self.tt_flg[slot] = 3 if best <= a0 else (2 if best >= beta else 1)
        return best

    def root(self):
        self.nodes = 0; self.aborted = False
        n = self.gen(0)
        if n == 0: return None
        order = [[self.moves[0][i], self.caps[0][i], 0] for i in range(n)]
        if n == 1:
            return (order[0][0], order[0][1], 0, 0, 1)
        best = (order[0][0], order[0][1], 0, 0)
        for d in range(1, 65):
            self.limit = 0 if d == 1 else NODES
            alpha = -100001
            for r in order:
                self.make(r[0], r[1], 0)
                sc = -self.negamax(d - 1, -100001, -alpha, 1)
                self.unmake(0)
                if self.aborted: break
                r[2] = sc
                if sc > alpha: alpha = sc
            if self.aborted: break
            order.sort(key=lambda r: -r[2])
            best = (order[0][0], order[0][1], order[0][2], d)
            if best[2] >= 100000 - 130: break
        return best + (self.nodes,)

def post(path, body):
    req = urllib.request.Request(
        ENV + path, data=json.dumps(body).encode(),
        headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=9) as res:
        return json.load(res)

def move_text(move):
    # legal move text -> (from, to, caps mask)
    sqs = [move[i:i + 2] for i in range(0, len(move), 2)]
    idx = []
    for s in sqs:
        r = int(s[1]) - 1
        idx.append(r * 4 + ("abcdefgh".index(s[0]) >> 1))
    caps = 0
    for a, b in zip(idx, idx[1:]):
        if abs((b >> 2) - (a >> 2)) == 2:
            mid_r = (a >> 2) + (1 if b > a else -1)
            # file of midpoint: average of the two files
            fa = (a & 3) * 2 + ((a >> 2) & 1)
            fb = (b & 3) * 2 + ((b >> 2) & 1)
            caps |= 1 << (mid_r * 4 + ((fa + fb) // 2 >> 1))
    return idx[0], idx[-1], caps

def choose(position, legal, plies=0, ply_cap=400):
    eng = ENG
    eng.set_text(position)
    eng.game_ply = plies
    eng.ply_cap = ply_cap
    r = eng.root()
    if r is None:
        return legal[0]
    want = (r[0] & 31, (r[0] >> 5) & 31, r[1])
    for mv in legal:
        if move_text(mv) == want:
            return mv
    return legal[0]

ENG = Engine()

def main():
    seen_game = -1
    while True:
        g = post("/game", {})
        if g.get("status") == "done":
            break
        if g.get("game") != seen_game:
            seen_game = g.get("game")
            _n = len(ENG.tt_key); ENG.tt_key = [0] * _n; ENG.tt_dep = [-1] * _n
        while g.get("status") == "your_move":
            mv = choose(g["position"], g["legal_moves"], g.get("plies", 0), g.get("max_plies", 400))
            try:
                g = post("/move", {"game": g["game"], "move": mv})
            except urllib.error.HTTPError:
                # refused move: fall back to the first legal move
                g = post("/move", {"game": g["game"], "move": g["legal_moves"][0]})

main()
