"""Core brand values shared by the engine's outputs (PDF reports, static maps) and the app.

``views/theme.py`` builds the full design-token set on top of these, so the app and the
reports cannot drift apart. Provisional UGA-inspired accent - not an official UGA identity.
"""
ACCENT = "#B3122E"
INK = "#1F2328"
INK2 = "#4B5058"
RULE = "#E3E3DE"
SUBTLE = "#F3F3F0"

# Status colours, keyed by the grower words (colour is never used without the word)
STATUS = {"Ready": "#2E6B45", "Dig to check": "#E2BD3E", "Hold": "#D0662A", "Not yet": "#8C9097",
          "Harvested": "#B9B7AE"}
# Engine states -> grower words
GROWER = {"Harvest candidate": "Ready", "Test-dig": "Dig to check", "Revisit / defer": "Hold", "Monitor": "Not yet"}
STATE_COLORS = {state: STATUS[word] for state, word in GROWER.items()}
