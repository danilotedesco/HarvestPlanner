"""Harvest blocks: simple, grower-recognisable field divisions for test digs and readiness.

A block is the unit the grower will actually test-dig and harvest (e.g. "North 8 acres").
Blocks can be uploaded, or generated here as equal-area bands across the row direction.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def band_blocks(cells: pd.DataFrame, n_blocks: int = 3, row_bearing_deg: float = 90.0,
                names=None) -> pd.Series:
    """Split a field into ``n_blocks`` equal-area bands perpendicular to the rows' across axis.

    For east-west rows (bearing 90) the bands run north -> south.
    """
    b = math.radians(row_bearing_deg)
    vx, vy = math.cos(b), -math.sin(b)
    across = cells["cx"].to_numpy() * vx + cells["cy"].to_numpy() * vy
    order = np.argsort(across, kind="mergesort")
    cum = np.cumsum(cells["area_ha"].to_numpy()[order])
    k = np.minimum((cum / cum[-1] * n_blocks - 1e-9).astype(int), n_blocks - 1)
    lab = np.empty(len(cells), dtype=int)
    lab[order] = k
    if names is None:
        names = default_band_names(n_blocks, row_bearing_deg)
    return pd.Series([names[i] for i in lab], index=cells.index, name="block")


def default_band_names(n: int, row_bearing_deg: float = 90.0):
    from .engine import start_edge_name
    first, last = start_edge_name(row_bearing_deg, False), start_edge_name(row_bearing_deg, True)
    if n == 2:
        return [first.capitalize(), last.capitalize()]
    if n == 3:
        return [first.capitalize(), "Middle", last.capitalize()]
    if n == 4:
        return [first.capitalize(), f"{first.capitalize()} middle", f"{last.capitalize()} middle", last.capitalize()]
    return [f"Block {i + 1}" for i in range(n)]


def block_summary(cells: pd.DataFrame) -> pd.DataFrame:
    return cells.groupby(["field", "block"], as_index=False).agg(
        area_ha=("area_ha", "sum"), cells=("cell_id", "count"),
        mapped_mean_kg_ha=("yield_kg_ha", "mean"), cx=("cx", "mean"), cy=("cy", "mean"))
