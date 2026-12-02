"""All colour rules of the graph. Edit the colours or the rules here; app.py only calls `node_color` and shows `LEGEND`.

Rules, checked from top to bottom (the first that matches wins):
    1. the account belongs to the PSP chosen in the filter      -> red
    2. the account belongs to another PSP                       -> yellow
    3. any other account (not at a PSP), flagged as sample      -> dark blue
    4. any other account (not at a PSP), not a sample           -> light blue

Each account is described by `n`, a dict:
    n["psp"]        set of PSP names of the account (empty if it is not at a PSP)
    n["sample"]     True if the account is in at least one sample transaction (as sender or receiver)
    n["is_chosen"]  True for the searched account
and `ctx` = {"psp": the PSP chosen in the filter}.
"""

# --- page
SIDEBAR_BG = "#14532d"     # sidebar background (dark green)
SIDEBAR_TEXT = "#ffffff"   # sidebar titles and labels (white)
SIDEBAR_TITLE_SIZE = "30px"   # "Filters" at the top of the sidebar
SIDEBAR_LABEL_SIZE = "18px"   # titles above each filter (PSP, Account, Transactions, time window)
LEGEND_BORDER = "#d0d7d2"   # border of the "Colour code" box above the graph
LEGEND_TITLE = SIDEBAR_BG    # its title (same green as the sidebar)

# --- nodes
RED = "#e03b3b"
YELLOW = "#f5c518"
DARK_BLUE = "#1d4e89"
LIGHT_BLUE = "#9cc9ec"

# --- edges
SAMPLE_EDGE = "#2ca02c"   # connections with sample transactions (green); the others stay grey

LEGEND = [   # (colour, text) shown above the graph, in this order
    (RED, "selected PSP"),
    (YELLOW, "other PSP"),
    (DARK_BLUE, "no PSP, sample"),
    (LIGHT_BLUE, "no PSP, not sample"),
]


def node_color(n, ctx):
    if ctx["psp"] in n["psp"]:
        return RED
    if n["psp"]:
        return YELLOW
    return DARK_BLUE if n["sample"] else LIGHT_BLUE
