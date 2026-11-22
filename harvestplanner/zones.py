"""Yield-based harvest blocks: contiguous, compact, reasonably balanced (v0.7.0).

Method - seeded region growing with an area cap, refined like k-means (a spatially constrained
regionalisation; cf. Duque et al. 2007, "max-p"/region-growing family):

1. Each valid cell gets an attribute vector: standardised estimated yield, plus standardised
   position (x, y) weighted by ``spatial_weight``. Yield makes blocks follow the yield pattern;
   position keeps them compact.
2. k seeds are chosen (k-means++ on the attributes, fixed random seed - deterministic).
3. All blocks grow at the same time from their seeds through the 4 orthogonal neighbours, each
   cell joining the block whose attribute mean it is closest to. A block stops growing at
   ``(1 + area_tolerance) x`` an equal share of the area, so blocks stay balanced. Growing through
   neighbours makes every block contiguous; every cell ends in exactly one block.
4. Block means are recomputed and the growth repeated from the cells closest to the new means.
   Over several restarts the division kept is the most homogeneous one among those where every
   block has at least ``(1 - area_tolerance) x`` an equal share (otherwise the most balanced).
5. Boundary smoothing moves cells surrounded mostly by another block, only if both blocks stay
   connected and within the area limits (removes one-cell teeth).

Deterministic: the same field and k always give the same blocks.
"""
from __future__ import annotations

from collections import deque
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import minimum_spanning_tree



def _neighbours(cells: pd.DataFrame) -> List[List[int]]:
    pos = {(int(i), int(j)): n for n, (i, j) in enumerate(zip(cells["ix"], cells["iy"]))}
    nb = [[] for _ in range(len(cells))]
    for (i, j), n in pos.items():
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            m = pos.get((i + di, j + dj))
            if m is not None:
                nb[n].append(m)
    return nb


def _features(cells: pd.DataFrame, spatial_weight: float) -> np.ndarray:
    y = cells["yield_kg_ha"].to_numpy(float)
    z = (y - y.mean()) / (y.std() or 1.0)
    x, yy = cells["cx"].to_numpy(float), cells["cy"].to_numpy(float)
    s = np.sqrt(((x - x.mean()) ** 2 + (yy - yy.mean()) ** 2).mean()) or 1.0
    return np.column_stack([z, spatial_weight * (x - x.mean()) / s, spatial_weight * (yy - yy.mean()) / s])


def _mst(nb: List[List[int]], X: np.ndarray) -> List[List[int]]:
    rows, cols, w = [], [], []
    for a, ns in enumerate(nb):
        for b in ns:
            if a < b:
                rows.append(a)
                cols.append(b)
                w.append(float(np.linalg.norm(X[a] - X[b])) + 1e-9)
    n = len(nb)
    t = minimum_spanning_tree(coo_matrix((w, (rows, cols)), shape=(n, n))).tocoo()
    adj = [[] for _ in range(n)]
    for a, b in zip(t.row, t.col):
        adj[a].append(int(b))
        adj[b].append(int(a))
    return adj


def _ssd(cnt, s, ss) -> float:
    return float(ss - (s @ s) / cnt) if cnt > 0 else 0.0


def _best_cut(nodes: List[int], adj, X, sq, area, min_area):
    """Best edge to cut inside one tree component: (gain, child_node, parent_node) or None."""
    root = nodes[0]
    order, parent = [root], {root: -1}
    q = deque([root])
    while q:
        v = q.popleft()
        for u in adj[v]:
            if u not in parent:
                parent[u] = v
                order.append(u)
                q.append(u)
    cnt = {v: 1 for v in order}
    ar = {v: area[v] for v in order}
    s = {v: X[v].copy() for v in order}
    ss = {v: sq[v] for v in order}
    for v in reversed(order[1:]):
        p = parent[v]
        cnt[p] += cnt[v]
        ar[p] += ar[v]
        s[p] = s[p] + s[v]
        ss[p] += ss[v]
    N, A, S, SS = cnt[root], ar[root], s[root], ss[root]
    base = _ssd(N, S, SS)
    best = None
    for v in order[1:]:
        a1 = ar[v]
        if a1 < min_area or A - a1 < min_area:
            continue
        gain = base - _ssd(cnt[v], s[v], ss[v]) - _ssd(N - cnt[v], S - s[v], SS - ss[v])
        if best is None or gain > best[0]:
            best = (gain, v, parent[v])
    return best


def _component(start: int, adj, removed: set) -> List[int]:
    seen, q = {start}, deque([start])
    while q:
        v = q.popleft()
        for u in adj[v]:
            if u not in seen and frozenset((u, v)) not in removed:
                seen.add(u)
                q.append(u)
    return sorted(seen)


def _connected(members: set, nb) -> bool:
    if not members:
        return False
    start = next(iter(members))
    seen, q = {start}, deque([start])
    while q:
        v = q.popleft()
        for u in nb[v]:
            if u in members and u not in seen:
                seen.add(u)
                q.append(u)
    return len(seen) == len(members)


def _smooth(lab: np.ndarray, cells: pd.DataFrame, nb, area: np.ndarray, min_area: float, iters: int,
            cap: float = np.inf) -> np.ndarray:
    pos = {(int(i), int(j)): n for n, (i, j) in enumerate(zip(cells["ix"], cells["iy"]))}
    ij = list(zip(cells["ix"].astype(int), cells["iy"].astype(int)))
    nb8 = [[pos[(i + a, j + b)] for a in (-1, 0, 1) for b in (-1, 0, 1)
            if (a or b) and (i + a, j + b) in pos] for i, j in ij]
    for _ in range(iters):
        moved = 0
        for n in range(len(lab)):
            own = lab[n]
            labs = [lab[m] for m in nb8[n]]
            if not labs:
                continue
            vals, counts = np.unique(labs, return_counts=True)
            k = int(np.argmax(counts))
            tgt, c = vals[k], counts[k]
            if tgt == own or c < 5 or not any(lab[m] == tgt for m in nb[n]):
                continue
            members = set(np.flatnonzero(lab == own)) - {n}
            if area[list(members)].sum() < min_area or area[lab == tgt].sum() + area[n] > cap \
                    or not _connected(members, nb):
                continue
            lab[n] = tgt
            moved += 1
        if not moved:
            break
    return lab


def _grow(seeds: List[int], X: np.ndarray, nb, area: np.ndarray, cap: float, means: np.ndarray) -> np.ndarray:
    import heapq
    n = len(X)
    lab = np.full(n, -1, dtype=int)
    tot = np.zeros(len(seeds))
    heap: list = []
    for r, sd in enumerate(seeds):
        heapq.heappush(heap, (0.0, sd, r))
    limit = cap
    while True:
        deferred = []
        while heap:
            cost, v, r = heapq.heappop(heap)
            if lab[v] != -1:
                continue
            if tot[r] + area[v] > limit + 1e-12:
                deferred.append((cost, v, r))
                continue
            lab[v] = r
            tot[r] += area[v]
            for u in nb[v]:
                if lab[u] == -1:
                    d = X[u] - means[r]
                    heapq.heappush(heap, (float(d @ d), u, r))
        left = [d for d in deferred if lab[d[1]] == -1]
        if not left:
            break
        limit *= 1.05                       # a block must take the remaining cells: relax the cap a little
        heap = left
        heapq.heapify(heap)
    if (lab == -1).any():                   # cells not reachable from any seed (separate patch)
        for v in np.flatnonzero(lab == -1):
            lab[v] = int(np.argmin(((means - X[v]) ** 2).sum(1)))
    return lab


def _kpp(X: np.ndarray, k: int, rng) -> List[int]:
    first = int(np.argmin(((X - X.mean(0)) ** 2).sum(1)))
    seeds = [first]
    for _ in range(1, k):
        d = np.min([((X - X[s_]) ** 2).sum(1) for s_ in seeds], axis=0)
        seeds.append(int(rng.choice(len(X), p=d / d.sum())))
    return seeds


def _wss(X, lab) -> float:
    return float(sum(((X[lab == b] - X[lab == b].mean(0)) ** 2).sum() for b in np.unique(lab)))


def delineate(cells: pd.DataFrame, k: int, spatial_weight: float = 1.6, area_tolerance: float = 0.25,
              restarts: int = 10, iterations: int = 8, smooth_iter: int = 8) -> np.ndarray:
    """Integer block label (0..k-1) per cell, in ``cells`` order."""
    n = len(cells)
    if k <= 1 or n < 2 * k:
        return np.zeros(n, dtype=int)
    nb = _neighbours(cells)
    X = _features(cells, spatial_weight)
    area = cells["area_ha"].to_numpy(float)
    share = area.sum() / k
    cap = (1 + area_tolerance) * share
    rng = np.random.default_rng(20261119)
    min_area = (1 - area_tolerance) * share
    best, best_key = None, None
    for _ in range(restarts):
        seeds = _kpp(X, k, rng)
        means = X[seeds].copy()
        lab = None
        for _ in range(iterations):
            new = _grow(seeds, X, nb, area, cap, means)
            means = np.array([X[new == r].mean(0) for r in range(k)])
            seeds = [int(np.flatnonzero(new == r)[np.argmin(((X[new == r] - means[r]) ** 2).sum(1))])
                     for r in range(k)]
            if lab is not None and (new == lab).all():
                break
            lab = new
        smallest = min(area[lab == r].sum() for r in range(k))
        # prefer divisions where every block reaches the minimum area, then the most homogeneous
        key = (smallest < min_area - 1e-9, _wss(X, lab) if smallest >= min_area - 1e-9 else -smallest)
        if best_key is None or key < best_key:
            best, best_key = lab.copy(), key
    return _smooth(best, cells, nb, area, min_area, smooth_iter, cap=cap * 1.05)


def block_names(cells: pd.DataFrame, lab: np.ndarray) -> Dict[int, str]:
    """Block A = highest estimated average yield, then B, C, D."""
    y = cells["yield_kg_ha"].to_numpy(float)
    a = cells["area_ha"].to_numpy(float)
    mean = {b: float((y[lab == b] * a[lab == b]).sum() / a[lab == b].sum()) for b in np.unique(lab)}
    return {b: f"Block {chr(65 + i)}" for i, b in enumerate(sorted(mean, key=mean.get, reverse=True))}


def yield_blocks(cells: pd.DataFrame, k: int, **kw) -> pd.Series:
    """Block name per cell (index aligned with ``cells``)."""
    lab = delineate(cells, k, **kw)
    names = block_names(cells, lab)
    return pd.Series([names[v] for v in lab], index=cells.index, name="block")


def check_blocks(cells: pd.DataFrame, block_col: str = "block") -> Dict[str, bool]:
    """Every block 4-connected (diagnostic used by tests and the app)."""
    nb = _neighbours(cells)
    lab = cells[block_col].to_numpy()
    return {b: _connected(set(np.flatnonzero(lab == b)), nb) for b in np.unique(lab)}
