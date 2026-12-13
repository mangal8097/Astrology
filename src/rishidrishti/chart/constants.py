"""Static Jyotisha tables (Parashari tradition as commonly tabulated).

SOURCE STATUS: these tables are standard in Parashari-derived practice, but this project has
NOT yet verified them verse-by-verse against a specific edition of Brihat Parashara Hora Shastra.
Each table is tagged UNVERIFIED_EDITION until Phase 3 attaches verified citations. Where schools
differ (node dignities, combustion orbs, node aspects) the choice is a configurable convention.
"""
from __future__ import annotations

SOURCE_STATUS = "UNVERIFIED_EDITION"  # standard Parashari tables; no verse citation attached yet

SEVEN = ("sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn")
NINE = (*SEVEN, "rahu", "ketu")

# Rashi index 0=Mesha .. 11=Meena
RASHI_LORD = ("mars", "venus", "mercury", "moon", "sun", "mercury",
              "venus", "mars", "jupiter", "saturn", "saturn", "jupiter")
MOVABLE, FIXED, DUAL = (0, 3, 6, 9), (1, 4, 7, 10), (2, 5, 8, 11)

# Exaltation: (rashi index, degree within sign). Nodes intentionally absent (school-dependent).
EXALTATION = {"sun": (0, 10.0), "moon": (1, 3.0), "mars": (9, 28.0), "mercury": (5, 15.0),
              "jupiter": (3, 5.0), "venus": (11, 27.0), "saturn": (6, 20.0)}
DEBILITATION = {p: ((r + 6) % 12, d) for p, (r, d) in EXALTATION.items()}

OWN_SIGNS = {"sun": (4,), "moon": (3,), "mars": (0, 7), "mercury": (2, 5),
             "jupiter": (8, 11), "venus": (1, 6), "saturn": (9, 10)}

# Moolatrikona: (rashi, from_deg, to_deg)
MOOLATRIKONA = {"sun": (4, 0.0, 20.0), "moon": (1, 3.0, 30.0), "mars": (0, 0.0, 12.0),
                "mercury": (5, 15.0, 20.0), "jupiter": (8, 0.0, 10.0),
                "venus": (6, 0.0, 15.0), "saturn": (10, 0.0, 20.0)}

# Naisargika (natural) relationships among the seven grahas.
NATURAL_FRIENDS = {
    "sun": {"moon", "mars", "jupiter"}, "moon": {"sun", "mercury"},
    "mars": {"sun", "moon", "jupiter"}, "mercury": {"sun", "venus"},
    "jupiter": {"sun", "moon", "mars"}, "venus": {"mercury", "saturn"},
    "saturn": {"mercury", "venus"},
}
NATURAL_ENEMIES = {
    "sun": {"venus", "saturn"}, "moon": set(), "mars": {"mercury"},
    "mercury": {"moon"}, "jupiter": {"mercury", "venus"},
    "venus": {"sun", "moon"}, "saturn": {"sun", "moon", "mars"},
}

# Combustion orbs in degrees from the Sun: (direct, retrograde). Convention; varies by author.
DEFAULT_COMBUSTION_ORBS = {"moon": (12.0, 12.0), "mars": (17.0, 17.0), "mercury": (14.0, 12.0),
                           "jupiter": (11.0, 11.0), "venus": (10.0, 8.0), "saturn": (15.0, 15.0)}

# Vimshottari: sequence from Ketu, years, total 120.
VIMSHOTTARI_ORDER = ("ketu", "venus", "sun", "moon", "mars", "rahu", "jupiter", "saturn", "mercury")
VIMSHOTTARI_YEARS = {"ketu": 7, "venus": 20, "sun": 6, "moon": 10, "mars": 7,
                     "rahu": 18, "jupiter": 16, "saturn": 19, "mercury": 17}
assert sum(VIMSHOTTARI_YEARS.values()) == 120
