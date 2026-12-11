"""Design tokens for the Bunkr Downloader GUI, adapted for Tk/CustomTkinter.

Same language as the OpenFlowFrames redesign: parchment canvas, white utility
cards with hairline borders, one near-black ink, and a single Action Blue for
anything interactive. Every colour is a (light, dark) pair so CustomTkinter can
repaint live when the appearance mode changes.
"""

import customtkinter as ctk

# ---------------------------------------------------------------- colours
PRIMARY = ("#0066cc", "#2997ff")          # links, outlines, progress, accents
PRIMARY_SOLID = ("#0066cc", "#0a84ff")    # filled primary button
PRIMARY_HOVER = ("#0071e3", "#3395ff")

DANGER = ("#c0392b", "#ff6961")           # destructive text / outline
DANGER_SOLID = ("#c0392b", "#d92d20")
DANGER_HOVER = ("#922b21", "#b42318")

# Traffic-light actions: green go, amber pause, red stop
SUCCESS = ("#1a7f37", "#238636")          # Download fill
SUCCESS_HOVER = ("#166f30", "#2ea043")
WARNING = ("#c26a00", "#ff9f0a")          # Pause outline

INK = ("#1d1d1f", "#f5f5f7")
INK_MUTED_80 = ("#333333", "#d2d2d7")     # section labels
INK_MUTED_48 = ("#7a7a7a", "#a1a1a6")     # captions, placeholders, disabled
BODY_ON_ACCENT = "#ffffff"

CANVAS = ("#ffffff", "#2a2a2c")           # cards
CANVAS_PARCHMENT = ("#f5f5f7", "#1c1c1e")  # page canvas
SEGMENT_TRACK = ("#ececf0", "#1c1c1e")    # segmented control track
SEGMENT_THUMB = ("#ffffff", "#3f3f41")    # selected segment (lighter than track on dark)

HAIRLINE = ("#e0e0e0", "#3d3d3f")
DIVIDER_SOFT = ("#f0f0f0", "#3a3a3c")
DISABLED_FILL = ("#e8e8ed", "#3f3f41")

# Log line colours, tuned to stay legible on both surfaces
LOG_HEADER = ("#0066cc", "#7cc4ff")
LOG_OK = ("#1a7f37", "#5ee08a")
LOG_FAIL = ("#b3261e", "#ff8a80")
LOG_SKIP = ("#6b7280", "#b8c0cc")
LOG_DIM = ("#8e8e93", "#8e8e93")

# ---------------------------------------------------------------- spacing
XXS, XS, SM, MD, LG, XL, XXL = 4, 8, 12, 17, 24, 32, 48

# ----------------------------------------------------------------- radius
R_SM = 8
R_MD = 11
R_LG = 18
R_PILL = 999

# ------------------------------------------------------------ typography
DISPLAY_FAMILY = "Segoe UI Variable Display"
TEXT_FAMILY = "Segoe UI Variable Text"
MONO_FAMILY = "Cascadia Mono"


def _pick_family(*candidates: str) -> str:
    import tkinter.font as tkfont
    try:
        available = set(tkfont.families())
    except Exception:
        return candidates[0]
    for name in candidates:
        if name in available:
            return name
    return candidates[-1]


def display(size: int, weight: str = "bold") -> ctk.CTkFont:
    return ctk.CTkFont(family=_pick_family(DISPLAY_FAMILY, TEXT_FAMILY, "Segoe UI"),
                       size=size, weight=weight)


def text(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=_pick_family(TEXT_FAMILY, DISPLAY_FAMILY, "Segoe UI"),
                       size=size, weight=weight)


def mono(size: int) -> ctk.CTkFont:
    return ctk.CTkFont(family=_pick_family(MONO_FAMILY, "Consolas", "Courier New"),
                       size=size)


def resolve(color):
    """Pick the hex for the active appearance mode.

    CustomTkinter widgets accept (light, dark) pairs, but plain Tk calls such as
    Text.tag_config do not, so those must be resolved first.
    """
    if isinstance(color, (tuple, list)):
        dark = ctk.get_appearance_mode().lower() == "dark"
        return color[1] if dark else color[0]
    return color


F_HERO = 28
F_DISPLAY = 22
F_BODY = 13
F_CAPTION = 12
F_FINE = 11

CONTROL_H = 36
PRIMARY_H = 38
ICON_BTN = 34
