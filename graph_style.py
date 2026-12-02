"""Look of the graph (vis.js options). Change the numbers here to tune it."""
import json
import math

OPTIONS = {
    "nodes": {
        "shape": "dot",
        "borderWidth": 1,
        "scaling": {"min": 12, "max": 55, "label": {"enabled": True, "min": 16, "max": 34, "drawThreshold": 1, "maxVisible": 40}},
        "font": {"size": 14, "face": "Helvetica, Arial, sans-serif", "color": "#222222", "strokeWidth": 4, "strokeColor": "#ffffff"},
        "shadow": {"enabled": True, "size": 6, "x": 0, "y": 2, "color": "rgba(0,0,0,0.18)"},
    },
    "edges": {
        "color": {"color": "rgba(120,130,150,0.35)", "highlight": "#222222", "hover": "#222222"},
        "arrows": {"to": {"enabled": True, "scaleFactor": 0.45}},
        "smooth": {"enabled": True, "type": "continuous"},
        "scaling": {"min": 1, "max": 7},
        "selectionWidth": 2,
    },
    "physics": {
        "solver": "forceAtlas2Based",
        "forceAtlas2Based": {"gravitationalConstant": -70, "centralGravity": 0.012, "springLength": 120,
                             "springConstant": 0.06, "damping": 0.6, "avoidOverlap": 0.6},
        "stabilization": {"enabled": True, "iterations": 1000, "updateInterval": 25, "fit": True},   # layout computed before showing
        "minVelocity": 0.75,
    },
    "layout": {"randomSeed": 42, "improvedLayout": True},   # same graph -> same layout every time the page redraws
    "interaction": {"hover": True, "tooltipDelay": 80, "hideEdgesOnDrag": True, "navigationButtons": False,
                    "zoomView": True, "multiselect": False},
}

N_LABELS = 25   # only the biggest accounts get a permanent label (the others show their name on hover)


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
