"""All colour rules of the graph. To add a rule: write a function node -> colour, register it in MODES.

Each function receives `n`, a dict describing one account of the graph:
    n["psp"]     set of PSP names of the account        n["hops"]    distance from the searched account (0 = itself)
    n["amount"]  total amount of its connections shown  n["is_chosen"]  True for the searched account
and `ctx`: {"psp": selected PSP, "max_amount": biggest n["amount"] in the graph}.
It returns a hex colour. The legend text is the second element in MODES.
"""
import math

RED, YELLOW, ORANGE, BLUE, GREY = "#e4572e", "#f2c230", "#f28e2b", "#4c78a8", "#bbbbbb"
PSP_COLORS = {}          # optional colour per PSP name, e.g. {"PSP3": "#2ca02c"}


def by_psp(n, ctx):
    if ctx["psp"] in n["psp"]:
        return RED
    return next((PSP_COLORS[p] for p in sorted(n["psp"]) if p in PSP_COLORS), YELLOW)


def by_hops(n, ctx):
    if n["is_chosen"]:
        return RED
    return ORANGE if n["hops"] == 1 else BLUE          # direct = 1 hop, indirect = 2 hops or more


def by_amount(n, ctx):
    """Light yellow -> red on a log scale: small amounts pale, the biggest one in the graph red."""
    if ctx["max_amount"] <= 0:
        return GREY
    t = math.log1p(n["amount"]) / math.log1p(ctx["max_amount"])
    lo, hi = (255, 240, 170), (200, 30, 30)
    return "#%02x%02x%02x" % tuple(int(a + (b - a) * t) for a, b in zip(lo, hi))


# --- to add a risk flag: put a `risk` value in the node dict (app.py) and write, for example:
# def by_risk(n, ctx):
#     return RED if n["risk"] else GREY

MODES = {   # name shown in the app: (function, legend)
    "PSP": (by_psp, "red = selected PSP, yellow = other PSP"),
    "Direct / indirect": (by_hops, "red = searched account, orange = direct connection, blue = indirect"),
    "Amount": (by_amount, "pale yellow = small amount, red = biggest amount of the graph"),
}
