"""Design tokens - the single source of truth for colour, type, spacing and shape.

Everything visual (Streamlit CSS, Altair charts, pydeck maps, matplotlib fallbacks, PDF
accents) reads from here. ``.streamlit/config.toml`` mirrors the base colours; a test
checks that the two stay in sync.

Palette: provisional UGA-inspired accent (#B3122E) - not an official UGA identity.
"""
from __future__ import annotations

from harvestplanner import brand as B

COLOR = {
    # surfaces and text
    "bg": "#FAFAF8",            # off-white app background
    "surface": "#FFFFFF",       # cards and panels
    "subtle": B.SUBTLE,        # sidebar, table headers, quiet fills
    "row_hover": "#F7F7F4",     # table row under the mouse
    "grid": "#ECECE8",          # chart grid lines
    "border": B.RULE,        # neutral grey borders
    "border_strong": "#CFCFC8",
    "text": B.INK,          # charcoal
    "text2": B.INK2,
    "text3": "#6E737B",         # captions; 4.6:1 on white
    # brand (provisional)
    "accent": B.ACCENT,
    "accent_hover": "#930E25",
    "accent_tint": "#B3122E14",
    # status - one meaning each (grower words)
    "ready": B.STATUS["Ready"],         # muted agricultural green
    "dig": B.STATUS["Dig to check"],           # yellow - needs a test dig
    "hold": B.STATUS["Hold"],          # orange - crop ready, operations block it
    "notyet": B.STATUS["Not yet"],        # neutral grey
    "alert": "#B3122E",         # important alerts only
    "ready_text": "#24573A", "dig_text": "#6E5300", "hold_text": "#8F3F0F", "notyet_text": "#4B5058",
    # map
    "map_bg": "#ECEEE8",        # offline plain basemap
    "field_line": "#1F2328",
    "block_line": "#FFFFFF",
    "harvested": B.STATUS["Harvested"],     # already harvested (with hatch)
    "hatch": "#4A4840",
    "unplanned": "#DCDCD5",
    "highlight": "#B3122E",
    "sample": "#1F2328",
}

# Sequential ramps (validated: monotone lightness, visible steps, light end >= 2:1 on white)
NDVI_RAMP = ["#f1f4e6", "#d6e5b4", "#b3d17f", "#86b654", "#5a9437", "#3a7027", "#24511d"]   # NDVI, low -> high
FIELD_FILL = {"selected": "#9fbf87", "other": "#E3E3DE"}
# Growth phases (Crop growth page): the article's Fig. 4 colours - pale yellow, light green, dark green - muted.
RAIN_COLOR = "#5B8FC7"                     # daily rainfall bars (Weather page)
# NDVI classes (Vegetation page, "Classes" view): fixed 0.2-wide intervals, same for every date and field.
NDVI_CLASS_BREAKS = [0.2, 0.4, 0.6, 0.8]
NDVI_CLASS_LABELS = ["Below 0.2", "0.2 – 0.4", "0.4 – 0.6", "0.6 – 0.8", "0.8 and above"]
NDVI_CLASS_COLORS = ["#F6F3E4", "#C5DC7C", "#7DB24A", "#3F7A2A", "#163D14"]   # light -> dark green (validated: adjacent CVD dE >= 13, normal >= 15)
PHASE_COLORS = {"Initial": ("#EAD58F", "#FCF8EC"), "Growth": ("#A9C98F", "#F2F7EE"),
                "Stabilization": ("#4E7043", "#EEF3EC")}                     # (strip, background tint)          # research location map: chosen / other field
# Mapped yield, low -> high (v0.15.0): the "sweet potato" scale - cream and orange flesh (lower yield) to rose, purple
# and deep purple skin (higher yield). Same meaning on every page and in the PDF; lightness falls steadily from low to
# high, so it also reads in grey and for colour-vision deficiency (dataviz validator: adjacent CVD dE >= 13.6, normal
# vision >= 17.0); class labels are always shown as well. Fewer classes take evenly spread steps (4 classes: cream,
# orange, purple, deep purple). Chosen by the author from four tested options (traffic light, sweet potato, purple,
# yellow-green-blue).
YIELD_RAMP = ["#F7E6BD", "#EFA35A", "#C95C77", "#7B2F8B", "#3A1757"]
PLAN_RAMP = ["#9d8fe6", "#8172d8", "#6852c6", "#5242a8", "#3e3189"]      # planned day, first -> last
CERTAINTY_RAMP = ["#f3d9c9", "#e8b394", "#d98c5f", "#c4673a", "#9e4a22"]  # uncertainty, low -> high
GRADE_COLORS = {"U.S. No. 1": "#2E6B45", "Canner": "#7FA88A", "Jumbo": "#D0662A", "Cull": "#8C9097"}

FONT = "Inter"
FONT_STACK = "Inter, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
FONT_DIR = "static/fonts"          # Inter (SIL OFL 1.1) served by Streamlit: no internet needed (v0.12.0)
TYPE = {"display": 30, "h1": 24, "h2": 18, "h3": 15, "body": 15, "small": 13, "micro": 11.5}
SPACE = [0, 4, 8, 12, 16, 24, 32, 48, 64]
MAP_H = 520                       # px: maximum height of the field maps on the farmer pages (v0.12.0)
MAP_SPLIT = [6, 5]                 # map : panel proportion on every map page
NARROW_PX = 1200                   # below this width maps and panels stack and the sidebar narrows
RADIUS = {"sm": 6, "md": 10, "lg": 14}

# Grower words (farmer-facing) for engine states (research words stay in Analysis)
GROWER = dict(B.GROWER)
GROWER_HELP = {
    "Ready": "Test digs meet your harvest target and field, crew and capacity allow harvesting.",
    "Dig to check": "The area may be close to ready, but more test-dig samples are needed first.",
    "Hold": "The crop may be ready, but weather, labour, equipment or storage prevent harvesting now.",
    "Not yet": "The crop has not reached your target. Keep monitoring and check again later.",
    "Harvested": "Already harvested (from your harvest records).",
}
STATUS_COLOR = {"Ready": COLOR["ready"], "Dig to check": COLOR["dig"], "Hold": COLOR["hold"],
                "Not yet": COLOR["notyet"], "Harvested": COLOR["harvested"]}
STATUS_TEXT = {"Ready": COLOR["ready_text"], "Dig to check": COLOR["dig_text"], "Hold": COLOR["hold_text"],
               "Not yet": COLOR["notyet_text"], "Harvested": COLOR["text2"]}

# Evidence vocabulary: (grower word, research word, glyph css class)
EVIDENCE = {
    "observed": ("Measured", "Observed"),
    "predicted": ("Estimate from your digs", "Calibrated estimate"),
    "ndvi": ("NDVI-based estimate", "NDVI-based estimate (Random Forest)"),      # v0.13.0
    "simulated": ("Simulation", "Simulated"),
    "interpolated": ("Estimated", "Interpolated (kriged) estimate"),
    "assumed": ("Your setting", "Assumed"),
    "literature": ("Textbook range", "Literature sensitivity"),
    "synthetic": ("Demo data", "Synthetic demo data"),
}


def hex_rgb(h: str, a: int = 255):
    h = h.lstrip("#")
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a]


def css(large_text: bool = False) -> str:
    c = COLOR
    scale = 1.08 if large_text else 1.0
    return f"""
<style>
:root {{
  --bg:{c['bg']}; --surface:{c['surface']}; --subtle:{c['subtle']}; --border:{c['border']}; --border2:{c['border_strong']};
  --text:{c['text']}; --text2:{c['text2']}; --text3:{c['text3']}; --accent:{c['accent']}; --accentH:{c['accent_hover']};
  --ready:{c['ready']}; --dig:{c['dig']}; --hold:{c['hold']}; --notyet:{c['notyet']};
  --r-sm:{RADIUS['sm']}px; --r-md:{RADIUS['md']}px; --r-lg:{RADIUS['lg']}px;
}}
html {{ font-size:{16 * scale:.1f}px; }}
.stApp {{ background:var(--bg); }}
.block-container {{ padding-top:3.4rem; padding-bottom:3rem; max-width:1320px; }}
h1, h2, h3, h4 {{ letter-spacing:-0.012em; color:var(--text); }}
h1 {{ font-size:{TYPE['h1']}px !important; font-weight:650 !important; padding:0 !important; }}
h3 {{ font-size:{TYPE['h2']}px !important; font-weight:600 !important; }}
[data-testid="stSidebar"] {{ background:var(--subtle); border-right:1px solid var(--border); }}
[data-testid="stSidebarNav"] a span {{ font-size:14px; }}
[data-testid="stSidebarLogo"], [data-testid="stLogo"] {{ height:2.3rem; max-width:15rem; }}
[data-testid="stSidebarUserContent"] {{ padding-top:.5rem; }}
[data-testid="stSidebarNavSeparator"] {{ margin:6px 0; }}
[data-testid="stNavSectionHeader"] {{ white-space:normal !important; overflow:visible !important; text-overflow:clip !important; }}
[data-testid="stNavSectionHeader"] * {{ white-space:normal !important; overflow:visible !important; text-overflow:clip !important; }}
[data-testid="stMetricValue"] {{ font-variant-numeric:tabular-nums; }}
div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:var(--r-lg); }}
.hp-top {{ display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:2px; }}
.hp-eyebrow {{ font-size:12px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:var(--text3); }}
.hp-title {{ font-size:{TYPE['h1']}px; font-weight:650; color:var(--text); letter-spacing:-.015em; line-height:1.2; margin:2px 0 2px; }}
.hp-q {{ color:var(--text2); font-size:{TYPE['body']}px; margin:0 0 10px; }}
.hp-ctx {{ display:flex; gap:6px; flex-wrap:wrap; align-items:center; }}
.hp-chip {{ font-size:12.5px; color:var(--text2); background:var(--surface); border:1px solid var(--border); border-radius:999px; padding:3px 10px; white-space:nowrap; }}
.hp-demo {{ font-size:11px; font-weight:700; letter-spacing:.06em; color:{c['accent']}; border:1px solid {c['accent']};
  border-radius:6px; padding:3px 8px; background:repeating-linear-gradient(45deg,{c['accent']}14 0 5px,transparent 5px 10px); white-space:nowrap; }}
.hp-card {{ background:var(--surface); border:1px solid var(--border); border-radius:var(--r-lg); padding:18px 20px; }}
.hp-hero {{ background:var(--surface); border:1px solid var(--border); border-radius:var(--r-lg); padding:20px 22px; border-top:4px solid var(--hstat, var(--border)); }}
.hp-hero .t {{ font-size:{TYPE['display']}px; font-weight:700; letter-spacing:-.02em; line-height:1.1; margin:4px 0 6px; color:var(--text); }}
.hp-hero .why {{ color:var(--text2); font-size:14.5px; margin:8px 0 12px; line-height:1.45; }}
.hp-badge {{ display:inline-flex; align-items:center; gap:6px; font-size:12.5px; font-weight:600; border-radius:999px; padding:3px 10px 3px 8px; }}
.hp-badge i {{ width:9px; height:9px; border-radius:50%; display:inline-block; }}
.hp-badge.hatch i {{ background-image:repeating-linear-gradient(45deg,rgba(255,255,255,.75) 0 2px,transparent 2px 4px) !important; }}
.hp-check {{ display:grid; grid-template-columns:110px 1fr; gap:4px 10px; font-size:13.5px; padding:10px 0; border-top:1px solid var(--border); border-bottom:1px solid var(--border); margin:6px 0 12px; }}
.hp-check .k {{ color:var(--text3); }}
.hp-check .ok {{ color:{c['ready_text']}; font-weight:600; }} .hp-check .no {{ color:{c['hold_text']}; font-weight:600; }}
.hp-check .na {{ color:{c['dig_text']}; font-weight:600; }}
.hp-nums {{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }}
.hp-num .k {{ font-size:12px; color:var(--text3); text-transform:uppercase; letter-spacing:.06em; }}
.hp-num .v {{ font-size:22px; font-weight:650; font-variant-numeric:tabular-nums; color:var(--text); line-height:1.25; }}
.hp-num .s {{ font-size:13px; color:var(--text3); }}
.hp-ev {{ display:inline-flex; align-items:center; gap:5px; font-size:11.5px; color:var(--text3); margin-top:2px; }}
.hp-ev i {{ display:inline-block; width:16px; height:8px; }}
.ev-observed {{ background:radial-gradient(circle,{c['text']} 3px,transparent 3.5px); }}
.ev-ndvi {{ background:linear-gradient(90deg,{NDVI_RAMP[1]},{NDVI_RAMP[-2]}); border-radius:2px; }}
.ev-predicted {{ border-top:2px solid {c['ready']}; background:{c['ready']}22; }}
.ev-simulated {{ border-top:2px dashed {PLAN_RAMP[2]}; height:2px !important; margin-top:4px; }}
.ev-interpolated {{ background:linear-gradient(90deg,{YIELD_RAMP[0]},{YIELD_RAMP[-1]}); border-radius:2px; }}
.ev-assumed {{ border:1.5px solid {c['text3']}; border-radius:2px; }}
.ev-literature {{ border-top:2px dotted {c['text3']}; height:2px !important; margin-top:4px; }}
.ev-synthetic {{ background:repeating-linear-gradient(45deg,{c['accent']} 0 2px,transparent 2px 4px); border:1px solid {c['accent']}; }}
.hp-footer {{ display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-top:36px; padding-top:10px; border-top:1px solid var(--border); font-size:12.5px; color:var(--text3); }}
.hp-legend {{ display:flex; flex-wrap:wrap; gap:6px 16px; align-items:center; font-size:12.5px; color:var(--text2); margin:6px 0 4px; }}
.hp-legend .sw {{ width:12px; height:12px; border-radius:3px; display:inline-block; margin-right:6px; vertical-align:-2px; }}
.hp-legend .sw.thin {{ height:6px; vertical-align:1px; border-radius:2px; }}
.hp-legend .sw.hatch {{ background-image:repeating-linear-gradient(45deg,{c['hatch']} 0 1.5px,transparent 1.5px 4px); }}
.hp-legend .ramp {{ width:96px; height:9px; border-radius:2px; display:inline-block; vertical-align:middle; margin:0 6px; }}
.hp-note {{ border:1px solid var(--border); border-left:3px solid var(--text3); background:var(--surface); border-radius:var(--r-md); padding:10px 14px; font-size:13.5px; color:var(--text2); margin:6px 0 10px; }}
.hp-note.alert {{ border-left-color:var(--accent); }}
.hp-note.demo {{ border-left-color:var(--accent); background:repeating-linear-gradient(45deg,{c['accent']}08 0 8px,transparent 8px 16px), var(--surface); }}
.hp-note b {{ color:var(--text); }}
.hp-sec {{ font-size:12px; font-weight:600; letter-spacing:.07em; text-transform:uppercase; color:var(--text3); margin:18px 0 6px; }}
.hp-row {{ display:grid; grid-template-columns:14px 1fr auto; gap:10px; align-items:center; padding:9px 0; border-top:1px solid var(--border); font-size:14px; }}
.hp-row .dot {{ width:10px; height:10px; border-radius:50%; }}
.hp-row .m {{ color:var(--text3); font-size:12.5px; }}
.hp-bar {{ height:8px; background:var(--subtle); border-radius:4px; overflow:hidden; margin-top:4px; }}
.hp-bar > span {{ display:block; height:100%; background:{c['harvested']}; background-image:repeating-linear-gradient(45deg,{c['hatch']}55 0 1.5px,transparent 1.5px 4px); }}
.hp-tiles {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }}
.hp-tile {{ border:1px solid var(--border); border-radius:var(--r-md); padding:8px 10px; background:var(--surface); }}
.hp-tab {{ width:100%; border-collapse:collapse; font-size:15.5px; }}
.hp-tab th {{ font-size:12.5px; font-weight:600; color:var(--text3); text-transform:none; letter-spacing:0;
  padding:8px 10px; border-bottom:1.5px solid var(--border2); vertical-align:bottom; }}
.hp-tab td {{ padding:9px 10px; border-bottom:1px solid var(--border); color:var(--text); white-space:nowrap; }}
.hp-tabwrap {{ overflow-x:auto; }}
.hp-tab tr.tot td {{ border-top:1.5px solid var(--border2); border-bottom:none; background:var(--subtle); }}
.hp-tile.on {{ border-color:var(--accent); box-shadow:inset 0 0 0 1px var(--accent); }}
.hp-tile .k {{ font-size:11.5px; color:var(--text3); }} .hp-tile .v {{ font-size:16px; font-weight:650; font-variant-numeric:tabular-nums; }}
.hp-tile .s {{ font-size:11.5px; color:var(--text3); }}
.hp-cmp {{ display:grid; grid-template-columns:1.3fr 1fr 1fr; font-size:14px; }}
.hp-cmp > div {{ padding:8px 10px; border-bottom:1px solid var(--border); }}
.hp-cmp .h {{ font-size:11.5px; color:var(--text3); text-transform:uppercase; letter-spacing:.06em; }}
.hp-cmp .v {{ font-weight:600; font-variant-numeric:tabular-nums; }}
.hp-wordmark {{ display:flex; align-items:center; gap:10px; padding:2px 0 10px; }}
.hp-wordmark .n {{ font-weight:700; font-size:15px; letter-spacing:-.01em; color:var(--text); line-height:1.1; }}
.hp-wordmark .s {{ font-size:11px; color:var(--text3); }}
/* ---- v0.12.0: consistency and small screens ---- */
.hp-cap {{ font-size:13px; color:var(--text3); line-height:1.45; margin:2px 0 6px; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ font-size:13px !important; color:var(--text3) !important; }}
.hp-note {{ font-size:14px; }}
.hp-legend .sw.line {{ background:{c['surface']} !important; height:6px; border:1.5px solid {c['field_line']}; border-radius:2px; vertical-align:1px; }}
.hp-legend .sw.ring {{ background:{c['surface']} !important; border:1.5px solid {c['text']}; border-radius:50%; }}
.hp-legend .sw.dot {{ border-radius:50%; box-shadow:0 0 0 1.5px {c['surface']}, 0 0 0 2.5px {c['border_strong']}; }}
.hp-step {{ font-size:12px; font-weight:600; letter-spacing:.07em; text-transform:uppercase; color:var(--text3); }}
/* choices are neutral; the red accent is kept for actions (primary buttons, focus) */
button[data-variant="segmented_control"][aria-checked="true"] {{ background:#ECECE8 !important; border-color:{c['text']} !important;
  color:{c['text']} !important; box-shadow:inset 0 0 0 1px {c['text']}; }}
button[data-variant="segmented_control"][aria-checked="true"] p {{ color:{c['text']} !important; font-weight:600; }}
button[data-variant="segmented_control"]:hover {{ border-color:{c['text2']} !important; color:{c['text']} !important; }}
button[data-variant="segmented_control"]:hover p {{ color:{c['text']} !important; }}
/* header: area selector on the right edge, top-aligned with the title */
.st-key-hp_area [role="radiogroup"] {{ justify-content:flex-end; }}
.st-key-hp_area {{ align-items:flex-end; }}
/* wide grids (schedule, crop condition): never squeezed, scroll sideways if the window is narrow */
[class*="st-key-wide_"] {{ overflow-x:auto; overflow-y:hidden; padding-bottom:6px; }}
.st-key-wide_sched [data-testid="stHorizontalBlock"] {{ min-width:860px; }}
.st-key-wide_cond [data-testid="stHorizontalBlock"] {{ min-width:920px; }}
[class*="st-key-wide_"]::-webkit-scrollbar {{ height:9px; }}
[class*="st-key-wide_"]::-webkit-scrollbar-thumb {{ background:{c['border_strong']}; border-radius:6px; }}
[class*="st-key-wide_"]::-webkit-scrollbar-track {{ background:{c['subtle']}; border-radius:6px; }}
[class*="st-key-wide_"] {{ scrollbar-color:{c['border_strong']} {c['subtle']}; }}
.hp-narrow {{ display:none; }}
.st-key-wide_sched [data-testid="stHorizontalBlock"], .st-key-wide_cond [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; }}
.st-key-wide_sched [data-testid="stColumn"], .st-key-wide_cond [data-testid="stColumn"] {{ min-width:0 !important; }}
.hp-nums4 {{ grid-template-columns:repeat(4,1fr); }}
.hp-num.hl .v {{ font-size:26px; }} .hp-num.hl {{ border-left:3px solid var(--text); padding-left:12px; }}
@media (max-width: 1100px) {{ .hp-nums, .hp-nums4 {{ grid-template-columns:1fr 1fr; }} }}
.hp-nums.hp-nums3 {{ grid-template-columns:repeat(3,1fr); gap:12px 28px; }}
/* v0.17.0 - touch screens and narrow windows only; nothing here applies to a desktop with a mouse */
.hp-hint-touch {{ display:none; }}
@media (hover: none) and (pointer: coarse) {{ .hp-hint-mouse {{ display:none; }} .hp-hint-touch {{ display:inline; }} }}
@media (max-width: 1200px) {{
  [data-testid="stSidebarNavLink"] > span:last-child, [data-testid="stSidebarNavLink"] [data-testid="stMarkdownContainer"],
  [data-testid="stSidebarNavLink"] p {{ white-space:normal; text-overflow:clip; overflow:visible; line-height:1.25; }}
}}
@media (max-width: 760px) {{ .hp-nums.hp-nums3 {{ grid-template-columns:1fr; }} }}
@media (max-width: {NARROW_PX}px) {{
  section[data-testid="stSidebar"] {{ width:232px !important; min-width:232px !important; max-width:232px !important; }}
  [data-testid="stMainBlockContainer"] {{ padding-left:1.5rem !important; padding-right:1.5rem !important; }}
  [class*="st-key-split_"] [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; row-gap:1rem; }}
  [class*="st-key-split_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ flex:1 1 100% !important; min-width:100% !important; }}
  .hp-title {{ font-size:22px; }}
  .hp-narrow {{ display:block; }}
}}
</style>
"""


ICON_SVG = (
    '<svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">'
    f'<rect width="32" height="32" rx="8" fill="{COLOR["accent"]}"/>'
    '<path d="M6 21c4-3 8-3 12 0s7 3 8 2" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".55"/>'
    '<path d="M6 16c4-3 8-3 12 0s7 3 8 2" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".8"/>'
    '<circle cx="21" cy="10.5" r="3.4" fill="#fff"/><path d="M21 14v3" stroke="#fff" stroke-width="2" stroke-linecap="round"/>'
    '</svg>')


# Farmer names for the within-area yield classes (equal-count classes, lowest to highest)
CLASS_NAMES = {2: ["Lower", "Higher"], 3: ["Low", "Medium", "High"], 4: ["Low", "Medium", "High", "Very high"],
               5: ["Very low", "Low", "Medium", "High", "Very high"]}


def class_name(k: int, q: int) -> str:
    names = CLASS_NAMES.get(q)
    return names[k - 1] if names and 1 <= k <= len(names) else f"Class {k}"


# Harvest blocks A-D (categorical; checked for colour-vision deficiency, always shown with the block name)
BLOCK_COLORS = ["#1F77B4", "#E08A1E", "#7B4FA0", "#2A9D8F"]
# Harvest scenarios 1-4 (categorical, validated with the dataviz palette checker; always labelled)
SCENARIO_COLORS = ["#B3122E", "#2F6FAD", "#D08A1A", "#3F8F5E"]
# kept for the research code (v0.7 strategy comparison; no longer on the farmer pages)
STRATEGY_COLORS = {"conventional": "#6E737B", "progressive": "#B3122E"}
PLANNED_WAIT_COLOR = "#D5A83C"   # harvest calendar: the farmer's planned wait between zones
WAITING_COLOR = "#D9D9D4"          # a block still in the field (timeline charts)


def block_color(name: str, order=None) -> str:
    """Colour of a block: by its letter (Block A..D) or by its position in ``order``."""
    last = name.split()[-1]
    if len(last) == 1 and last.isalpha():
        return BLOCK_COLORS[(ord(last.upper()) - 65) % len(BLOCK_COLORS)]
    i = list(order).index(name) if order is not None and name in order else 0
    return BLOCK_COLORS[i % len(BLOCK_COLORS)]


def ramp_pick(ramp, k: int, n: int) -> str:
    """k-th of n ordered steps (0-based) spread over a ramp."""
    return ramp[int(round(k * (len(ramp) - 1) / max(n - 1, 1)))]


def wordmark_svg() -> str:
    """Typographic wordmark (original icon + name) for the sidebar logo slot."""
    icon = ICON_SVG.replace('<svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">',
                            '<g transform="translate(0,2) scale(0.9375)">').replace("</svg>", "</g>")
    txt = (f'font-family="Inter, Helvetica, Arial, sans-serif" font-size="13.5" font-weight="700" '
           f'fill="{COLOR["text"]}"')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="250" height="34" viewBox="0 0 250 34">{icon}'
            f'<text x="38" y="15" {txt}>Sweet Potato</text><text x="38" y="30" {txt}>Harvest Planner</text></svg>')


def altair_config(chart):
    """Apply the shared chart look (call last, then render with theme=None)."""
    return (chart.configure(font=FONT_STACK, background="transparent")
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=COLOR["text2"], titleColor=COLOR["text2"], gridColor="#ECECE8",
                            domainColor=COLOR["border_strong"], tickColor=COLOR["border_strong"], labelFontSize=12,
                            titleFontSize=12, titleFontWeight=500)
            .configure_legend(labelColor=COLOR["text2"], titleColor=COLOR["text2"], labelFontSize=12, orient="top",
                              title=None)
            .configure_header(labelColor=COLOR["text"], labelFontSize=13, labelFontWeight=600, title=None))
