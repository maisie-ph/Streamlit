"""Look of the graph (vis.js options). Change the numbers here to tune it."""
import json
import math

OPTIONS = {
    "nodes": {
        "shape": "dot",
        "borderWidth": 1.5,
        "scaling": {"min": 14, "max": 36, "label": {"enabled": False}},        # node size follows its number of connections
        "font": {"size": 20, "face": "Helvetica, Arial, sans-serif", "color": "#2b2b2b", "strokeWidth": 3, "strokeColor": "#ffffff",
                 "vadjust": -3},
        "shadow": {"enabled": True, "size": 4, "x": 0, "y": 1, "color": "rgba(0,0,0,0.12)"},
    },
    "edges": {
        "color": {"color": "rgba(140,150,165,0.45)", "highlight": "#1f2937", "hover": "#1f2937"},
        "arrows": {"to": {"enabled": True, "scaleFactor": 0.5}},
        "arrowStrikethrough": False,
        "smooth": {"enabled": True, "type": "curvedCW", "roundness": 0.12},  # A->B and B->A curve apart instead of overlapping
        "scaling": {"min": 1, "max": 5},                                 # edge width follows the amount
        "selectionWidth": 1.5,
        "hoverWidth": 0.5,
    },
    "physics": {
        "solver": "forceAtlas2Based",
        "forceAtlas2Based": {"gravitationalConstant": -110, "centralGravity": 0.008, "springLength": 140,
                             "springConstant": 0.05, "damping": 0.6, "avoidOverlap": 1},
        "stabilization": {"enabled": True, "iterations": 1000, "updateInterval": 25, "fit": True},   # layout computed before showing
        "minVelocity": 0.75,
    },
    "layout": {"randomSeed": 42, "improvedLayout": True},   # same graph -> same layout every time the page redraws
    "interaction": {"hover": True, "tooltipDelay": 80, "hideEdgesOnDrag": True, "navigationButtons": False,
                    "zoomView": True, "multiselect": False},
}

N_LABELS = 12   # only the pair and the best connected accounts get a permanent label (the others show their name on hover)
PAIR_FONT = {"size": 24, "color": "#000000", "strokeWidth": 4, "strokeColor": "#ffffff", "bold": {"mod": "bold"}}   # names of the pair
PAIR_BORDER = 4   # black ring around the accounts of the pair
EDGE_OPACITY = 0.8   # coloured (sample) edges


FREEZE_AFTER_LAYOUT = False  # True: physics off after the layout (a dragged node moves alone)
                             # False: dragging a node pulls its neighbours along, then the graph settles and stops
SETTLE_SECONDS = 2           # with False: how long neighbours keep moving after you release a dragged node

# runs in the graph page, once the first layout is finished
FREEZE_JS = """<script>
network.once("stabilizationIterationsDone", function () { network.setOptions({physics: false}); });
</script>"""
SETTLE_JS = """<script>
var settleTimer;
function settle() { clearTimeout(settleTimer); settleTimer = setTimeout(function () { network.stopSimulation(); }, %d); }
network.once("stabilizationIterationsDone", function () { network.stopSimulation(); });
network.on("dragStart", function () { clearTimeout(settleTimer); });   // vis restarts the simulation on drag
network.on("dragEnd", settle);
</script>"""


def add_freeze(html: str) -> str:
    js = FREEZE_JS if FREEZE_AFTER_LAYOUT else SETTLE_JS % (SETTLE_SECONDS * 1000)
    return html.replace("</body>", js + "</body>", 1)


def options_json() -> str:
    return json.dumps(OPTIONS)


def labelled(degree: dict, chosen: str) -> set:
    """Accounts that get a visible name: the chosen one and the best connected ones."""
    top = sorted(degree, key=degree.get, reverse=True)[:N_LABELS]
    return set(top) | {chosen}


def edge_value(amount: float) -> float:
    return math.log1p(max(amount, 0))
