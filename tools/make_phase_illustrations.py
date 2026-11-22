"""Draw the three growth-phase illustrations used on the Crop growth page (original artwork, generated here).

Each drawing is a cross-section of one planting bed: the sweet potato plant above the soil surface and its roots below.
Botanical points followed (v0.17.0; MSU Extension P2809, "Sweetpotato storage root initiation"):

* the crop is planted as a vine cutting; part of it is buried and its buried nodes (and cut end) produce adventitious
  roots within days of planting - there are no stolons and no stem tubers;
* storage roots are adventitious roots that thicken: each joins a buried node through a thin root neck and continues
  as a thin tail with fibrous laterals; in a mature plant they form a cluster of uneven sizes under the plant;
* leaves are heart-shaped, borne alternately on long petioles along trailing vines; the established canopy is low and
  spreads over the bed;
* cultivar Canadense: pink skin and cream flesh (UNESP thesis, Presidente Prudente region).

    initial         young cutting with a few leaves; thin adventitious roots only;
    growth          vines start to run along the bed; more roots, two or three starting to thicken;
    stabilization   closed, low canopy; several enlarged storage roots (one shown cut to reveal the cream flesh).

They are schematic, educational illustrations - not photographs or measurements of the 2018 fields. The growth
phases in the app were defined from canopy NDVI; the roots drawn here only show how a sweet potato plant is built and
do not represent measured root stages. No dates or GDD appear in the drawings. Output: static/illustrations/*.svg
(deterministic) and PNG copies for the PDF report (rendered separately, see make_png()).
Run:  python tools/make_phase_illustrations.py
"""
from __future__ import annotations

import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "static" / "illustrations"
W, H = 320, 210
SURFACE = 92                         # soil surface at the centre of the bed (y grows downwards)
LEAF = ["#3F7A2A", "#4E8E33", "#5E9E3C", "#2F6A22", "#6BA845"]
VEIN = "#24511D"
STEM = "#6E8B3D"
STEM_SOIL = "#8C7A4A"                # buried stem (no chlorophyll)
ROOT = "#F2E7CF"                     # fibrous roots, pale
ROOT_LINE = "#D9C7A3"
SKIN_DARK, SKIN, SKIN_LIGHT = "#B4566B", "#D77B8E", "#EFA9B6"   # Canadense: pink skin ("película rosada")
FLESH = "#F4E6C2"                    # Canadense: cream flesh


# --------------------------------------------------------------------------- building blocks
def surface_y(x: float) -> float:
    """Top of the bed (a low rounded ridge, about 0.30 m high)."""
    t = max(-1.0, min(1.0, (x - W / 2) / 150))
    return SURFACE + 14 * t * t


def defs() -> str:
    return ("<defs>"
            "<linearGradient id='soil' x1='0' y1='0' x2='0' y2='1'>"
            "<stop offset='0' stop-color='#C29A70'/><stop offset='.45' stop-color='#A97F57'/>"
            "<stop offset='1' stop-color='#8A6443'/></linearGradient>"
            "<linearGradient id='sky' x1='0' y1='0' x2='0' y2='1'>"
            "<stop offset='0' stop-color='#F4F7F1'/><stop offset='1' stop-color='#FBFAF6'/></linearGradient>"
            f"<linearGradient id='skin' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='{SKIN_LIGHT}'/>"
            f"<stop offset='.55' stop-color='{SKIN}'/><stop offset='1' stop-color='{SKIN_DARK}'/></linearGradient>"
            "</defs>")


def ground(seed: int) -> str:
    rnd = random.Random(seed)
    top = " ".join(f"{x},{surface_y(x):.1f}" for x in range(0, W + 1, 8))
    parts = [f"<rect width='{W}' height='{H}' fill='url(#sky)'/>",
             f"<polygon points='0,{H} {top} {W},{H}' fill='url(#soil)'/>"]
    for _ in range(46):                                         # soil texture: small grains and pebbles
        x = rnd.uniform(4, W - 4)
        y = rnd.uniform(surface_y(x) + 6, H - 3)
        r = rnd.choice([0.8, 1.0, 1.2, 1.6, 2.2])
        c = rnd.choice(["#7A573A", "#D2B08A", "#93694A"])
        parts.append(f"<ellipse cx='{x:.1f}' cy='{y:.1f}' rx='{r * 1.3:.1f}' ry='{r:.1f}' fill='{c}' opacity='.55'/>")
    parts.append(f"<polyline points='{top}' fill='none' stroke='#6E4F33' stroke-width='1.4'/>")
    return "".join(parts)


def leaf(x: float, y: float, size: float, angle: float, color: str) -> str:
    """A cordate sweet potato leaf: stalk at (x, y), notch between two basal lobes, tip along ``angle`` (0 = up)."""
    s = size / 10
    blade = ("M0,-5 C-2,-3 -6,-2 -9,-5 C-12,-9 -10,-15 -6,-19 C-4,-21 -2,-23 0,-27 "
             "C2,-23 4,-21 6,-19 C10,-15 12,-9 9,-5 C6,-2 2,-3 0,-5 Z")
    return (f"<g transform='translate({x:.1f},{y:.1f}) rotate({angle:.1f}) scale({s:.2f})'>"
            f"<path d='M0,0 L0,-5' stroke='{STEM}' stroke-width='1.6' stroke-linecap='round'/>"
            f"<path d='{blade}' fill='{color}'/>"
            f"<path d='M0,-5 L0,-24 M0,-12 L-5,-16 M0,-12 L5,-16' stroke='{VEIN}' stroke-width='0.7' opacity='.5' "
            f"fill='none'/></g>")


def path(points, color, width, cap="round", opacity=1.0) -> str:
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return (f"<path d='{d}' stroke='{color}' stroke-width='{width}' fill='none' stroke-linecap='{cap}' "
            f"stroke-linejoin='round' opacity='{opacity}'/>")


def fibrous_root(rnd, x, y, length, angle, width=1.3) -> str:
    """A thin, wavy fibrous root with a few short laterals; angle in degrees from straight down."""
    pts, parts = [(x, y)], []
    a = math.radians(angle)
    n = max(4, int(length / 5))
    for i in range(1, n + 1):
        a += rnd.uniform(-0.22, 0.22)
        x += math.sin(a) * length / n
        y += math.cos(a) * length / n
        pts.append((x, y))
        if i % 3 == 0 and i < n:                                # laterals
            la = a + rnd.choice([-1, 1]) * rnd.uniform(0.6, 1.1)
            l2 = length * rnd.uniform(0.15, 0.3)
            parts.append(path([(x, y), (x + math.sin(la) * l2, y + math.cos(la) * l2)], ROOT, width * 0.55))
    return path(pts, ROOT_LINE, width + 0.9, opacity=0.9) + path(pts, ROOT, width) + "".join(parts)


def _bend(x, y, L, bend):
    """Shift a point of a straight root sideways so the root curves gently (0 at both ends)."""
    t = min(max(y / L, 0.0), 1.0)
    return x + bend * 4 * t * (1 - t), y


def storage_root(rnd, x, y, length, width, angle, neck=8, bend=0.0, cut=False) -> str:
    """A storage root (a thickened adventitious root) hanging from a buried node at (x, y): thin root neck, spindle-
    shaped body, thin tail with fibrous laterals. Axis along ``angle`` (degrees, 0 = down, positive = right).
    ``cut``: drawn cut lengthwise to show the cream flesh inside the pink skin."""
    L, Wd = length, width / 2
    raw = [(0, 0), (Wd * 0.6, L * 0.05), (Wd, L * 0.2), (Wd, L * 0.42), (Wd, L * 0.66), (Wd * 0.5, L * 0.88), (0, L),
           (-Wd * 0.5, L * 0.88), (-Wd, L * 0.66), (-Wd, L * 0.42), (-Wd, L * 0.2), (-Wd * 0.6, L * 0.05), (0, 0)]
    P = [_bend(px, py, L, bend) for px, py in raw]
    d = f"M{P[0][0]:.1f},{P[0][1]:.1f} " + " ".join(
        f"C{P[i][0]:.1f},{P[i][1]:.1f} {P[i + 1][0]:.1f},{P[i + 1][1]:.1f} {P[i + 2][0]:.1f},{P[i + 2][1]:.1f}"
        for i in (1, 4, 7, 10)) + " Z"
    parts = []
    if cut:                                                    # skin rim + cream flesh + faint vascular ring
        inner = [_bend(px * 0.78, py * 0.96 + L * 0.02, L, bend) for px, py in raw]
        di = f"M{inner[0][0]:.1f},{inner[0][1]:.1f} " + " ".join(
            f"C{inner[i][0]:.1f},{inner[i][1]:.1f} {inner[i + 1][0]:.1f},{inner[i + 1][1]:.1f} "
            f"{inner[i + 2][0]:.1f},{inner[i + 2][1]:.1f}" for i in (1, 4, 7, 10)) + " Z"
        parts += [f"<path d='{d}' fill='{SKIN}' stroke='{SKIN_DARK}' stroke-width='0.8'/>",
                  f"<path d='{di}' fill='{FLESH}'/>",
                  f"<path d='{di}' fill='none' stroke='#E6D29F' stroke-width='0.7' transform='translate(0,0)' "
                  f"opacity='.8' stroke-dasharray='2 2'/>"]
    else:
        parts.append(f"<path d='{d}' fill='url(#skin)' stroke='{SKIN_DARK}' stroke-width='0.8'/>")
        for dx, dy in ((-0.45, 0.3), (0.3, 0.46), (-0.2, 0.64), (0.45, 0.26), (0.05, 0.8)):   # lenticels
            ex, ey = _bend(Wd * dx, L * dy, L, bend)
            parts.append(f"<ellipse cx='{ex:.1f}' cy='{ey:.1f}' rx='{max(0.6, Wd * 0.09):.1f}' ry='0.6' "
                         f"fill='{SKIN_DARK}' opacity='.45'/>")
        sx, sy = _bend(-Wd * 0.55, L * 0.25, L, bend)
        ex, ey = _bend(-Wd * 0.35, L * 0.7, L, bend)
        parts.append(f"<path d='M{sx:.1f},{sy:.1f} Q{sx - Wd * 0.2:.1f},{(sy + ey) / 2:.1f} {ex:.1f},{ey:.1f}' "
                     f"stroke='#FFFFFF' stroke-width='{max(1.0, Wd * 0.16):.1f}' fill='none' stroke-linecap='round' "
                     f"opacity='.3'/>")
    for t, side in ((0.35, 1), (0.55, -1), (0.75, 1)):          # fine fibrous laterals on the root surface
        px, py = _bend(side * Wd * (0.95 if t < 0.7 else 0.7), L * t, L, bend)
        parts.append(f"<path d='M{px:.1f},{py:.1f} q{side * 5:.1f},{2 + rnd.uniform(0, 3):.1f} "
                     f"{side * 9:.1f},{5 + rnd.uniform(0, 4):.1f}' stroke='{ROOT_LINE}' stroke-width='0.7' fill='none'/>")
    tail = f"<path d='M0,{L:.1f} q1.5,7 -0.5,14 q-1,5 1,9' stroke='{ROOT_LINE}' stroke-width='1.1' fill='none'/>"
    return (f"<g transform='translate({x:.1f},{y:.1f}) rotate({-angle:.1f})'>"
            f"<path d='M0,0 C1,{neck * 0.4:.1f} -1,{neck * 0.7:.1f} 0,{neck:.1f}' stroke='{ROOT_LINE}' "
            f"stroke-width='1.8' fill='none'/>"
            f"<g transform='translate(0,{neck:.1f})'>{''.join(parts)}{tail}</g></g>")


def cutting(x0, depth, n_nodes=4):
    """The planted vine cutting: a slanted buried stem with nodes and a cut end; returns (svg, nodes, crown)."""
    crown = (x0, surface_y(x0))
    nodes = [(x0 + 6 * (k + 1), crown[1] + depth * (k + 1) / n_nodes) for k in range(n_nodes)]
    end = (nodes[-1][0] + 3, nodes[-1][1] + 4)                                     # cut end (callus)
    svg = path([crown] + nodes + [end], STEM_SOIL, 3.0) + "".join(
        f"<circle cx='{x:.1f}' cy='{y:.1f}' r='2.1' fill='{STEM_SOIL}'/>" for x, y in nodes)
    return svg, nodes + [end], crown


def petiole_leaf(rnd, vx, vy, plen, ang, size):
    """A leaf on a long petiole rising from a vine node at (vx, vy); ``ang`` = petiole lean from vertical (degrees)."""
    a = math.radians(ang)
    lx, ly = vx + math.sin(a) * plen, vy - math.cos(a) * plen
    stalk = f"<path d='M{vx:.1f},{vy:.1f} Q{vx + math.sin(a) * plen * 0.3:.1f},{vy - plen * 0.7:.1f} {lx:.1f},{ly:.1f}' " \
            f"stroke='{STEM}' stroke-width='1.0' fill='none' stroke-linecap='round'/>"
    return ly, stalk, leaf(lx, ly, size, ang + rnd.uniform(-20, 20), LEAF[rnd.randrange(len(LEAF))])


def vine(rnd, x0, side, n, step, plen, sizes, lift=2.0):
    """A trailing vine along the bed (prostrate), with leaves borne alternately on long petioles.
    Returns (vine svg, [(y, petiole svg, leaf svg), ...])."""
    pts, leaves, x = [(x0, surface_y(x0) - 2)], [], x0
    for k in range(n):
        x += side * step * rnd.uniform(0.85, 1.15)
        y = surface_y(min(max(x, 0), W)) - lift - 1.5 * math.sin(k * 1.7)
        pts.append((x, y))
        alt = 1 if k % 2 == 0 else -1                                              # alternate leaf arrangement
        leaves.append(petiole_leaf(rnd, x, y, rnd.uniform(*plen), alt * rnd.uniform(8, 35) + side * 8,
                                   rnd.uniform(*sizes)))
    d = "M" + " ".join(f"{px:.1f},{py:.1f}" for px, py in pts[:1]) + "".join(
        f" Q{(pts[i][0] + pts[i + 1][0]) / 2:.1f},{pts[i][1] + 1.5:.1f} {pts[i + 1][0]:.1f},{pts[i + 1][1]:.1f}"
        for i in range(len(pts) - 1))
    return f"<path d='{d}' stroke='{STEM}' stroke-width='1.7' fill='none' stroke-linecap='round'/>", leaves


def draw_leaves(items):
    """Petioles first, then blades from the back (higher) to the front (lower)."""
    items = sorted(items, key=lambda t: t[0])
    return "".join(p for _, p, _ in items) + "".join(lf for _, _, lf in items)


def svg(body: str, title: str) -> str:
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' width='{W}' height='{H}' role='img' "
            f"aria-label='{title}'><title>{title}</title>{defs()}{body}</svg>\n")


# --------------------------------------------------------------------------- the three phases
def initial() -> str:
    """Young cutting a few weeks after planting: a short shoot with a few leaves; thin adventitious roots only."""
    rnd = random.Random(11)
    parts = [ground(1)]
    stem, nodes, crown = cutting(146, 30)
    parts.append(stem)
    for (x, y), k in zip(nodes, (3, 3, 4, 3, 2)):               # adventitious roots from the nodes and the cut end
        for _ in range(k):
            parts.append(fibrous_root(rnd, x, y, rnd.uniform(12, 28), rnd.uniform(-65, 65), 0.95))
    shoot = [crown, (crown[0] - 3, crown[1] - 10), (crown[0] - 1, crown[1] - 20), (crown[0] + 3, crown[1] - 28)]
    parts.append(path(shoot, STEM, 1.8))
    items = [petiole_leaf(rnd, sx, sy, pl, ang, sz) for (sx, sy), pl, ang, sz in
             zip(shoot[1:], (9, 9, 6), (-38, 34, -6), (8.0, 8.5, 7.5))]
    parts.append(draw_leaves(items))
    return svg("".join(parts), "Initial phase: young plant and its first adventitious roots (illustration)")


def growth() -> str:
    """Vines start to run along the bed; more roots, two or three starting to thicken."""
    rnd = random.Random(22)
    parts = [ground(2)]
    stem, nodes, crown = cutting(146, 34)
    parts.append(stem)
    for (x, y), k in zip(nodes, (4, 4, 5, 4, 3)):
        for _ in range(k):
            parts.append(fibrous_root(rnd, x, y, rnd.uniform(24, 52), rnd.uniform(-72, 72), 1.0))
    for (x, y), (ln, wd, ang, nk, bd) in zip([nodes[1], nodes[2], nodes[3]],
                                             ((28, 6.5, -30, 10, 2), (34, 8, 8, 10, -2), (26, 6, 40, 12, 2))):
        parts.append(storage_root(rnd, x, y, ln, wd, ang, nk, bd))      # thickening roots, still slender
    items = []
    for side, n, step in ((-1, 6, 15), (1, 6, 15), (-1, 3, 12), (1, 4, 11)):   # vines trail on the bed surface
        v, lv = vine(rnd, crown[0], side, n, step, (10, 20), (8.5, 11))
        parts.append(v)
        items += lv
    for dx, ang in ((-3, -22), (2, 12)):                        # leaves on the shoot at the crown
        items.append(petiole_leaf(rnd, crown[0] + dx, crown[1] - 3, rnd.uniform(16, 22), ang, rnd.uniform(9, 11)))
    parts.append(draw_leaves(items))
    return svg("".join(parts), "Growth phase: vines spreading, some roots starting to thicken (illustration)")


def stabilization() -> str:
    """Closed, low canopy; several enlarged storage roots of uneven size clustered under the plant."""
    rnd = random.Random(33)
    parts = [ground(3)]
    stem, nodes, crown = cutting(146, 34)
    parts.append(stem)
    for (x, y), k in zip(nodes, (2, 3, 3, 3, 2)):
        for _ in range(k):
            parts.append(fibrous_root(rnd, x, y, rnd.uniform(22, 48), rnd.uniform(-85, 85), 0.95))
    roots = (  # node, length, width, angle, neck, bend, cut
        (0, 40, 15, -66, 14, 3, False), (1, 54, 20, -30, 11, -3, False), (2, 60, 23, 6, 10, 3, True),
        (3, 50, 19, 40, 12, -3, False), (4, 36, 13, 74, 13, 2, False))
    for ni, ln, wd, ang, nk, bd, cut in roots:
        x, y = nodes[ni]
        parts.append(storage_root(rnd, x, y, ln, wd, ang, nk, bd, cut))
    items = []
    for side, n, step in ((-1, 11, 15), (1, 11, 15), (-1, 8, 12), (1, 8, 12), (-1, 5, 17), (1, 5, 17)):
        v, lv = vine(rnd, crown[0] + side * rnd.uniform(0, 4), side, n, step, (12, 34), (9.5, 12.5))
        parts.append(v)                                         # all vines trail on the bed; long petioles lift
        items += lv                                             # the leaves into a low, closed canopy
    for dx, ang in ((-4, -24), (0, -4), (4, 18)):               # leaves at the crown
        items.append(petiole_leaf(rnd, crown[0] + dx, crown[1] - 3, rnd.uniform(24, 32), ang, rnd.uniform(10, 12.5)))
    parts.append(draw_leaves(items))
    return svg("".join(parts), "Stabilization phase: closed canopy, storage roots below ground (illustration)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in (("phase_initial", initial), ("phase_growth", growth), ("phase_stabilization", stabilization)):
        (OUT / f"{name}.svg").write_text(fn(), encoding="utf-8")
    (OUT / "README.txt").write_text(
        "Growth-phase illustrations for the Crop growth page and the Growing season PDF report.\n"
        "Original schematic artwork generated by tools/make_phase_illustrations.py for this application (no\n"
        "third-party images; same licence as the application). PNG copies for the PDF are rendered from the SVGs by\n"
        "tools/render_illustration_pngs.py.\n\n"
        "Each drawing is a cross-section of one planting bed: the plant above the soil (heart-shaped leaves on long\n"
        "petioles along trailing vines) and its roots below (adventitious roots from the buried nodes of the vine\n"
        "cutting; storage roots - thickened adventitious roots - in the later phases; cultivar Canadense: pink skin,\n"
        "cream flesh). They are educational illustrations, not photographs of the 2018 research fields. The growth\n"
        "phases were defined from canopy NDVI; the roots drawn here are not measured root-development stages.\n",
        encoding="utf-8")
    print("written:", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
