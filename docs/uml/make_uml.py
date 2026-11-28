"""Draw the five ThermaScope UML diagrams in standard UML notation (StarUML-like style).

White shapes, black outlines, Arial text, three-compartment classes, UML arrowheads.

    py docs/uml/make_uml.py
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyBboxPatch, Polygon, Rectangle

OUT = Path(__file__).resolve().parent
W, H = 1800, 820
LINE, FILL, TXT = "#000000", "#FFFFFF", "#000000"
plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
LW = 1.3


def canvas(w=W, h=H):
    fig = plt.figure(figsize=(w / 100, h / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(OUT / name, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def text(ax, x, y, s, size=13, ha="center", va="center", **kw):
    ax.text(x, y, s, fontsize=size, ha=ha, va=va, color=TXT, **kw)


# ---------- lines and UML arrowheads ----------

def _unit(p1, p2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    n = math.hypot(dx, dy) or 1.0
    return dx / n, dy / n


def line(ax, pts, dashed=False, lw=LW):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=LINE, lw=lw, ls=(0, (6, 4)) if dashed else "-", solid_capstyle="butt")


def open_head(ax, tip, frm, size=14):
    ux, uy = _unit(frm, tip)
    for s in (1, -1):
        a = math.atan2(uy, ux) + math.pi + s * math.radians(28)
        ax.plot([tip[0], tip[0] + size * math.cos(a)], [tip[1], tip[1] + size * math.sin(a)], color=LINE, lw=LW)


def filled_head(ax, tip, frm, size=14):
    ux, uy = _unit(frm, tip)
    a0 = math.atan2(uy, ux) + math.pi
    pts = [tip] + [(tip[0] + size * math.cos(a0 + s * math.radians(22)), tip[1] + size * math.sin(a0 + s * math.radians(22))) for s in (1, -1)]
    ax.add_patch(Polygon(pts, closed=True, fc=LINE, ec=LINE, lw=LW))


def triangle_head(ax, tip, frm, size=20):
    ux, uy = _unit(frm, tip)
    a0 = math.atan2(uy, ux) + math.pi
    pts = [tip] + [(tip[0] + size * math.cos(a0 + s * math.radians(30)), tip[1] + size * math.sin(a0 + s * math.radians(30))) for s in (1, -1)]
    ax.add_patch(Polygon(pts, closed=True, fc=FILL, ec=LINE, lw=LW, zorder=5))


def diamond(ax, at, toward, filled=True, size=22):
    ux, uy = _unit(at, toward)
    px, py = -uy, ux
    pts = [at, (at[0] + ux * size / 2 + px * size / 3.2, at[1] + uy * size / 2 + py * size / 3.2),
           (at[0] + ux * size, at[1] + uy * size), (at[0] + ux * size / 2 - px * size / 3.2, at[1] + uy * size / 2 - py * size / 3.2)]
    ax.add_patch(Polygon(pts, closed=True, fc=LINE if filled else FILL, ec=LINE, lw=LW, zorder=5))


def dependency(ax, pts, label=None, label_at=0.5, dx=0, dy=-12):
    line(ax, pts, dashed=True)
    open_head(ax, pts[-1], pts[-2])
    if label:
        a, b = pts[0], pts[-1]
        text(ax, a[0] + (b[0] - a[0]) * label_at + dx, a[1] + (b[1] - a[1]) * label_at + dy, label, size=11)


# ---------- class diagram ----------

LH = 19  # line height in px for compartment text


def uml_class(ax, x, y, w, name, attrs=(), ops=(), stereo=None, abstract=False):
    """Three-compartment UML class. ops: list of (text, flags) with flags in {"", "static", "abstract", "cont"}.

    "static" operations are underlined and "abstract" ones italic, as in UML; "cont" continues the previous line.
    """
    head_lines = (1 if stereo else 0) + 1
    hh = head_lines * LH + 12
    ah = max(len(attrs), 1) * LH + 10
    oh = max(len(ops), 1) * LH + 10
    h = hh + ah + oh
    ax.add_patch(Rectangle((x, y), w, h, fc=FILL, ec=LINE, lw=LW, zorder=2))
    ax.plot([x, x + w], [y + hh, y + hh], color=LINE, lw=LW, zorder=3)
    ax.plot([x, x + w], [y + hh + ah, y + hh + ah], color=LINE, lw=LW, zorder=3)
    ty = y + 6 + LH / 2
    if stereo:
        text(ax, x + w / 2, ty, f"«{stereo}»", size=11, zorder=4)
        ty += LH
    text(ax, x + w / 2, ty, name, size=13, weight="bold", style="italic" if abstract else "normal", zorder=4)
    for i, a in enumerate(attrs):
        text(ax, x + 8, y + hh + 5 + LH / 2 + i * LH, a, size=11, ha="left", zorder=4)
    renderer = ax.figure.canvas.get_renderer()
    static_run = False
    for i, (o, flag) in enumerate(ops):
        oy = y + hh + ah + 5 + LH / 2 + i * LH
        t = ax.text(x + 8 + (14 if flag == "cont" else 0), oy, o, fontsize=11, ha="left", va="center", color=TXT,
                    style="italic" if flag == "abstract" else "normal", zorder=4)
        static_run = flag == "static" or (flag == "cont" and static_run)
        if static_run:
            bb = t.get_window_extent(renderer)
            x0, _ = ax.transData.inverted().transform((bb.x0, 0))
            x1, _ = ax.transData.inverted().transform((bb.x1, 0))
            ax.plot([x0, x1], [oy + 7, oy + 7], color=LINE, lw=0.9, zorder=4)
    return {"l": x, "r": x + w, "t": y, "b": y + h, "cx": x + w / 2, "cy": y + h / 2}


def class_diagram():
    fig, ax = canvas(2000, 900)
    cw = 340
    X = [20, 430, 840, 1250, 1660]
    S, A, C = "static", "abstract", "cont"
    jobs = uml_class(ax, X[0], 20, cw, "JobRunner", (), [
        ("+ submit_job(mode: str, scene_id: str,", S), ("patch_id: str, num_patches: int,", C),
        ("seed: int): dict", C), ("+ get_job(job_id: str): dict", S)], stereo="utility")
    integ = uml_class(ax, X[1], 20, cw, "IntegratedPipeline", (), [
        ("+ run_integrated_patch(", S), ("config: FrozenExperimentConfig,", C), ("scene_id: str, patch_id: str,", C),
        ("model: ThermalSwinIR, output_dir: Path", C), ("): dict", C),
        ("+ run_validation_sample(", S), ("config: FrozenExperimentConfig,", C),
        ("model: ThermalSwinIR, output_dir: Path,", C), ("num_patches: int, seed: int): list", C)], stereo="utility")
    cfg = uml_class(ax, X[2], 20, cw, "FrozenExperimentConfig", (
        "- processed_root: Path", "- degradation: DegradationConfig", "- refinement_beta: float = 1.0", "- eval_seed: int = 42"),
        [("+ require_beta(value: float): None", "")])
    deg = uml_class(ax, X[3], 20, cw, "DegradationConfig", (
        "- scale: int = 2", "- blur_sigma_hr_pixels: float = 1.2", "- noise_std_kelvin: float = 0.05", "- base_seed: int = 42"),
        [("+ to_dict(): dict", "")])
    swin = uml_class(ax, X[0], 330, cw, "ThermalSwinIR", (
        "- config: ThermalSwinIRConfig", "- embed_dim: int = 60", "- upscale: int = 2"),
        [("+ forward(lr: Tensor): Tensor", "")])
    ref = uml_class(ax, X[1], 330, cw, "ConsistencyRefinement", (), [
        ("+ refine_hr_normalized(", S), ("swinir_z: ndarray, lr_z: ndarray,", C), ("lr_valid: ndarray,", C),
        ("stats: ChannelNormStats, config:", C), ("ConsistencyRefinementConfig): ndarray", C)], stereo="utility")
    colz = uml_class(ax, X[2], 330, cw, "Colorization", (), [
        ("+ apply_all_methods(", S), ("inputs: ColorizationInputs,", C), ("guided: GuidedColorizationConfig,", C),
        ("overlay: OverlayConfig): dict", C)], stereo="utility")
    cin = uml_class(ax, X[3], 330, cw, "ColorizationInputs", (
        "- thermal_kelvin: ndarray", "- rgb_reflectance: ndarray", "- valid_mask: ndarray"),
        [("+ __post_init__(): None", "")])
    dset = uml_class(ax, X[4], 330, cw, "Dataset", (), [
        ("+ __len__(): int", A), ("+ __getitem__(index: int): dict", A)], stereo="torch", abstract=True)
    mat = uml_class(ax, X[0], 640, cw, "PatchMaterializer", (), [
        ("+ materialize_patch(scene_id: str,", S), ("patch_id: str, root: Path): dict", C),
        ("+ process_window(dn_bands: dict,", S), ("nodata_values: dict, qa: ndarray,", C),
        ("normalization: dict): tuple", C)], stereo="utility")
    idx = uml_class(ax, X[1], 660, cw, "SceneIndex", (
        "- scene_id: str", "- windows: tuple", "- verified: bool"),
        [("+ window(patch_key: str): tuple", ""), ("+ patch_keys(): list", "")])
    sr = uml_class(ax, X[3], 660, cw, "ThermalSRDataset", (
        "- degradation: DegradationConfig", "- base_dataset: ThermalSatelliteDataset"),
        [("+ __len__(): int", ""), ("+ __getitem__(index: int): dict", "")])
    sat = uml_class(ax, X[4], 660, cw, "ThermalSatelliteDataset", (
        "- patch_refs: list", "- scene_metadata: dict"),
        [("+ __len__(): int", ""), ("+ __getitem__(index: int): dict", "")])

    dependency(ax, [(jobs["r"], 60), (integ["l"], 60)], "«call»")
    dependency(ax, [(integ["r"], 60), (cfg["l"], 60)], "«use»")
    line(ax, [(cfg["r"], 120), (deg["l"], 120)])
    open_head(ax, (deg["l"], 120), (cfg["r"], 120))
    text(ax, deg["l"] - 14, 107, "1", size=11)
    text(ax, deg["l"] - 4, 134, "degradation", size=10, ha="right")
    dependency(ax, [(integ["l"] + 40, integ["b"]), (swin["r"] - 60, swin["t"])], "«use»", dx=-24)
    dependency(ax, [(integ["cx"], integ["b"]), (ref["cx"], ref["t"])], "«use»", dx=30)
    dependency(ax, [(integ["r"] - 40, integ["b"]), (colz["l"] + 60, colz["t"])], "«call»", dx=30)
    dependency(ax, [(colz["r"], 400), (cin["l"], 400)], "«use»")
    # IntegratedPipeline ..> ThermalSRDataset, routed through the free column gap
    pts = [(integ["r"], integ["b"] - 20), (805, integ["b"] - 20), (805, 610), (sr["cx"], 610), (sr["cx"], sr["t"])]
    line(ax, pts, dashed=True)
    open_head(ax, pts[-1], pts[-2])
    text(ax, 1030, 598, "«use»", size=11)
    dependency(ax, [(mat["r"], 700), (idx["l"], 700)], "«use»")
    # composition ThermalSRDataset ◆— 1 ThermalSatelliteDataset
    line(ax, [(sr["r"], 740), (sat["l"], 740)])
    diamond(ax, (sr["r"], 740), (sat["l"], 740))
    text(ax, sat["l"] - 12, 728, "1", size=11)
    # generalization
    line(ax, [(sat["cx"], sat["t"]), (dset["cx"], dset["b"])])
    triangle_head(ax, (dset["cx"], dset["b"]), (sat["cx"], sat["t"]))
    line(ax, [(sr["r"] - 40, sr["t"]), (sr["r"] - 40, 620), (dset["l"] + 50, 620), (dset["l"] + 50, dset["b"])])
    triangle_head(ax, (dset["l"] + 50, dset["b"]), (dset["l"] + 50, 620))
    save(fig, "class_diagram.png")


# ---------- use case diagram ----------

def actor(ax, x, y, name):
    ax.add_patch(Ellipse((x, y), 30, 30, fc=FILL, ec=LINE, lw=LW))
    line(ax, [(x, y + 15), (x, y + 62)])
    line(ax, [(x - 26, y + 32), (x + 26, y + 32)])
    line(ax, [(x, y + 62), (x - 22, y + 96)])
    line(ax, [(x, y + 62), (x + 22, y + 96)])
    text(ax, x, y + 116, name, size=13)


def usecase(ax, cx, cy, label, w=300, h=62):
    ax.add_patch(Ellipse((cx, cy), w, h, fc=FILL, ec=LINE, lw=LW, zorder=2))
    text(ax, cx, cy, label, size=12, zorder=3)
    return {"cx": cx, "cy": cy, "l": cx - w / 2, "r": cx + w / 2, "t": cy - h / 2, "b": cy + h / 2}


def usecase_diagram():
    fig, ax = canvas()
    ax.add_patch(Rectangle((300, 20), 1200, 780, fc=FILL, ec=LINE, lw=LW))
    text(ax, 900, 46, "ThermaScope", size=14, weight="bold")
    actor(ax, 130, 330, "Researcher")
    actor(ax, 1660, 560, "Planetary Computer")
    text(ax, 1660, 530, "«system»", size=11)
    left = ["Select scene and patch", "Run SR pipeline", "View stage outputs", "Inspect error maps",
            "View scene overview", "Compare colorizations A/B/C", "View frozen results", "Export Kelvin / PNG"]
    ucs = [usecase(ax, 560, 105 + i * 90, t) for i, t in enumerate(left)]
    for u in ucs:
        line(ax, [(158, 375), (u["l"], u["cy"])])
    weights = usecase(ax, 1200, 100, "Load SwinIR weights")
    stream = usecase(ax, 1200, 195, "Stream patch window")
    index = usecase(ax, 1200, 300, "Build scene index")
    fetch = usecase(ax, 1200, 700, "Fetch scene overview")
    run, ovw = ucs[1], ucs[4]
    dependency(ax, [(run["r"], run["cy"]), (stream["l"], stream["cy"])], "«include»")
    dependency(ax, [(run["r"] - 30, run["cy"] - 20), (weights["l"] + 20, weights["cy"] + 20)], "«include»", dy=-16)
    dependency(ax, [(ovw["r"] - 4, ovw["cy"] + 14), (fetch["l"] + 14, fetch["cy"] - 14)], "«include»", dx=-34, dy=8)
    dependency(ax, [(stream["cx"], stream["b"]), (index["cx"], index["t"])], "«include»", dx=48, dy=0)
    # Actors associate only with base use cases; included steps are implied.
    for u in (run, ovw):
        line(ax, [(1632, 605), (u["r"], u["cy"])])
    save(fig, "usecase_diagram.png")


# ---------- sequence diagram ----------

def fragment(ax, x0, y0, x1, y1, op, guard=None):
    """UML combined fragment: frame with an operator pentagon (opt, par, loop...) and optional guard."""
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="none", ec=LINE, lw=LW, zorder=6))
    w = 14 + 9 * len(op)
    ax.add_patch(Polygon([(x0, y0), (x0 + w, y0), (x0 + w, y0 + 14), (x0 + w - 10, y0 + 24), (x0, y0 + 24)],
                         closed=True, fc=FILL, ec=LINE, lw=LW, zorder=6))
    text(ax, x0 + 7, y0 + 12, op, size=11, ha="left", weight="bold", zorder=7)
    if guard:
        text(ax, x0 + w + 10, y0 + 12, guard, size=10.5, ha="left", zorder=7)


def sequence_diagram():
    fig, ax = canvas(1800, 900)
    ax.add_patch(Rectangle((8, 8), 1784, 884, fc="none", ec=LINE, lw=LW))
    ax.add_patch(Polygon([(8, 8), (230, 8), (230, 30), (218, 42), (8, 42)], closed=True, fc=FILL, ec=LINE, lw=LW))
    text(ax, 18, 25, "sd RunPipeline", size=12, ha="left", weight="bold")
    xs = {"res": 100, "ui": 340, "api": 590, "jr": 840, "th": 1090, "ps": 1340, "sw": 1590}
    top, bottom = 60, 870

    def head(x, y, name):
        ax.add_patch(Rectangle((x - 100, y), 200, 46, fc=FILL, ec=LINE, lw=LW, zorder=3))
        t = ax.text(x, y + 23, name, fontsize=12, ha="center", va="center", color=TXT, zorder=4)
        bb = t.get_window_extent(ax.figure.canvas.get_renderer())
        x0, _ = ax.transData.inverted().transform((bb.x0, 0))
        x1, _ = ax.transData.inverted().transform((bb.x1, 0))
        ax.plot([x0, x1], [y + 33, y + 33], color=LINE, lw=0.9, zorder=4)

    actor_small(ax, xs["res"], top - 6)
    line(ax, [(xs["res"], top + 80), (xs["res"], bottom)], dashed=True, lw=1.0)
    for key, name in [("ui", ":ReactUI"), ("api", ":FastAPI"), ("jr", ":JobRunner"), ("ps", ":PatchStreamer"), ("sw", ":ThermalSwinIR")]:
        head(xs[key], top, name)
        line(ax, [(xs[key], top + 46), (xs[key], bottom)], dashed=True, lw=1.0)
    # :JobThread is created by message 4 and destroyed when the job ends
    th_top, th_end = 232, 605
    head(xs["th"], th_top, ":JobThread")
    line(ax, [(xs["th"], th_top + 46), (xs["th"], th_end)], dashed=True, lw=1.0)
    for d in (1, -1):
        ax.plot([xs["th"] - 12, xs["th"] + 12], [th_end - 12 * d, th_end + 12 * d], color=LINE, lw=2)

    for k, y0, y1 in [("ui", 160, 825), ("api", 178, 322), ("api", 680, 760), ("jr", 213, 292), ("jr", 705, 740),
                      ("th", 278, 595), ("ps", 418, 452), ("sw", 478, 513)]:
        ax.add_patch(Rectangle((xs[k] - 8, y0), 16, y1 - y0, fc=FILL, ec=LINE, lw=LW, zorder=5))

    def msg(y, a, b, label, kind="sync"):
        x1 = xs[a] + (8 if xs[b] > xs[a] else -8)
        x2 = xs[b] + (-8 if xs[b] > xs[a] else 8)
        line(ax, [(x1, y), (x2, y)], dashed=kind in ("return", "create"))
        if kind == "sync":
            filled_head(ax, (x2, y), (x1, y), size=12)
        else:
            open_head(ax, (x2, y), (x1, y), size=12)
        text(ax, (x1 + x2) / 2, y - 11, label, size=11)

    def self_msg(y, k, label):
        x = xs[k] + 8
        line(ax, [(x, y), (x + 50, y), (x + 50, y + 20), (x, y + 20)])
        filled_head(ax, (x, y + 20), (x + 50, y + 20), size=11)
        text(ax, x + 60, y + 10, label, size=11, ha="left")

    msg(172, "res", "ui", "1: runPipeline(scene_id, patch_id)")
    msg(196, "ui", "api", "2: POST /api/jobs")
    msg(220, "api", "jr", "3: submit_job(scene_id, patch_id)")
    # 4: create the background thread (UML create message ends on the new lifeline's head)
    line(ax, [(xs["jr"] + 8, 255), (xs["th"] - 100, 255)], dashed=True)
    open_head(ax, (xs["th"] - 100, 255), (xs["jr"] + 8, 255), size=12)
    text(ax, (xs["jr"] + xs["th"] - 92) / 2, 244, "4: «create» start()", size=11)
    msg(285, "jr", "api", "job_id", kind="return")
    msg(315, "api", "ui", "202: {job_id, status: queued}", kind="return")

    fragment(ax, 300, 340, 1720, 785, "par")
    text(ax, 360, 365, "[background job]", size=10.5, ha="left")
    fragment(ax, 1040, 372, 1440, 462, "opt", "[patch not cached]")
    msg(425, "th", "ps", "5: materialize_patch()")
    msg(448, "ps", "th", "patch .npy files", kind="return")
    msg(490, "th", "sw", "6: forward(lr)")
    msg(512, "sw", "th", "sr", kind="return")
    self_msg(528, "th", "7: refine_hr_normalized()")
    self_msg(562, "th", "8: metrics, error maps, A/B/C, manifest")
    line(ax, [(300, 618), (1720, 618)], dashed=True)
    text(ax, 360, 634, "[UI polling, concurrent with the job]", size=10.5, ha="left")
    fragment(ax, 315, 646, 930, 772, "loop", "[status ≠ completed]")
    msg(690, "ui", "api", "9: GET /api/jobs/{id}")
    msg(714, "api", "jr", "10: get_job(job_id)")
    msg(736, "jr", "api", "status", kind="return")
    msg(757, "api", "ui", "status", kind="return")
    msg(815, "ui", "res", "11: show outputs", kind="return")
    save(fig, "sequence_diagram.png")


def actor_small(ax, x, y):
    ax.add_patch(Ellipse((x, y + 10), 18, 18, fc=FILL, ec=LINE, lw=LW))
    line(ax, [(x, y + 19), (x, y + 44)])
    line(ax, [(x - 14, y + 28), (x + 14, y + 28)])
    line(ax, [(x, y + 44), (x - 12, y + 62)])
    line(ax, [(x, y + 44), (x + 12, y + 62)])
    text(ax, x, y + 76, ":Researcher", size=12)


# ---------- activity diagram ----------

def action(ax, cx, cy, label, w=170, h=64):
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0,rounding_size=18", fc=FILL, ec=LINE, lw=LW, zorder=2))
    text(ax, cx, cy, label, size=11.5, zorder=3, linespacing=1.15)
    return {"cx": cx, "cy": cy, "l": cx - w / 2, "r": cx + w / 2, "t": cy - h / 2, "b": cy + h / 2}


def flow(ax, pts, guard=None, gx=0, gy=-12):
    line(ax, pts)
    open_head(ax, pts[-1], pts[-2], size=12)
    if guard:
        text(ax, pts[0][0] + gx, pts[0][1] + gy, guard, size=11, ha="left")


def activity_diagram():
    fig, ax = canvas()
    lanes = [("Researcher", 20, 220), ("ThermaScope backend", 220, 560), ("Planetary Computer", 560, 800)]
    for name, y0, y1 in lanes:
        ax.add_patch(Rectangle((20, y0), W - 40, y1 - y0, fc="none", ec=LINE, lw=LW))
        ax.add_patch(Rectangle((20, y0), 46, y1 - y0, fc=FILL, ec=LINE, lw=LW))
        ax.text(43, (y0 + y1) / 2, name, fontsize=12, rotation=90, ha="center", va="center", weight="bold")
    # Researcher lane
    ax.add_patch(Ellipse((110, 120), 26, 26, fc=LINE, ec=LINE))
    sel = action(ax, 250, 120, "Select scene\nand patch")
    runb = action(ax, 470, 120, "Click\nRun pipeline")
    view = action(ax, 1560, 120, "View stages,\nerror maps, A/B/C")
    ax.add_patch(Ellipse((1730, 120), 30, 30, fc=FILL, ec=LINE, lw=LW))
    ax.add_patch(Ellipse((1730, 120), 18, 18, fc=LINE, ec=LINE))
    # backend lane
    val = action(ax, 470, 300, "Validate\npatch ID")
    dec = (680, 300)
    ax.add_patch(Polygon([(dec[0], 270), (dec[0] + 30, 300), (dec[0], 330), (dec[0] - 30, 300)], closed=True, fc=FILL, ec=LINE, lw=LW))
    mer = (870, 470)
    ax.add_patch(Polygon([(mer[0], 440), (mer[0] + 30, 470), (mer[0], 500), (mer[0] - 30, 470)], closed=True, fc=FILL, ec=LINE, lw=LW))
    lr = action(ax, 1040, 470, "Make synthetic LR\n(blur σ1.2, ↓2)")
    sw = action(ax, 1240, 470, "SwinIR ×2\ninference")
    rf = action(ax, 1440, 470, "Consistency\nrefinement β=1")
    met = action(ax, 1440, 320, "Compute metrics\nand error maps")
    colz = action(ax, 1240, 320, "Colorize\nA / B / C")
    # Planetary Computer lane
    st = action(ax, 870, 680, "Stream patch\nwindow (COG)", w=190)
    flow(ax, [(123, 120), (sel["l"], 120)])
    flow(ax, [(sel["r"], 120), (runb["l"], 120)])
    flow(ax, [(runb["cx"], runb["b"]), (val["cx"], val["t"])])
    flow(ax, [(val["r"], 300), (dec[0] - 30, 300)])
    flow(ax, [(dec[0] + 30, 300), (mer[0], 300), (mer[0], 440)], "[cached]", gx=8, gy=-14)
    flow(ax, [(dec[0], 330), (dec[0], 680), (st["l"], 680)], "[not cached]", gx=8, gy=30)
    flow(ax, [(st["cx"], st["t"]), (mer[0], 500)])
    flow(ax, [(mer[0] + 30, 470), (lr["l"], 470)])
    flow(ax, [(lr["r"], 470), (sw["l"], 470)])
    flow(ax, [(sw["r"], 470), (rf["l"], 470)])
    flow(ax, [(rf["cx"], rf["t"]), (met["cx"], met["b"])])
    flow(ax, [(met["l"], 320), (colz["r"], 320)])
    flow(ax, [(colz["cx"], colz["t"]), (colz["cx"], 120), (view["l"], 120)])
    flow(ax, [(view["r"], 120), (1715, 120)])
    save(fig, "activity_diagram.png")


# ---------- deployment diagram ----------

def node3d(ax, x, y, w, h, title, d=18):
    ax.add_patch(Polygon([(x, y), (x + d, y - d), (x + w + d, y - d), (x + w, y)], closed=True, fc=FILL, ec=LINE, lw=LW))
    ax.add_patch(Polygon([(x + w, y), (x + w + d, y - d), (x + w + d, y + h - d), (x + w, y + h)], closed=True, fc=FILL, ec=LINE, lw=LW))
    ax.add_patch(Rectangle((x, y), w, h, fc=FILL, ec=LINE, lw=LW))
    text(ax, x + w / 2, y + 22, title, size=12.5, weight="bold", linespacing=1.2, va="top")
    return {"l": x, "r": x + w, "t": y, "b": y + h, "cx": x + w / 2, "cy": y + h / 2}


def component(ax, x, y, w, h, name, stereo="component"):
    ax.add_patch(Rectangle((x, y), w, h, fc=FILL, ec=LINE, lw=LW, zorder=3))
    ix, iy = x + w - 34, y + 10
    ax.add_patch(Rectangle((ix, iy), 22, 26, fc=FILL, ec=LINE, lw=1.0, zorder=4))
    for k in (0, 1):
        ax.add_patch(Rectangle((ix - 6, iy + 5 + k * 10), 12, 6, fc=FILL, ec=LINE, lw=1.0, zorder=5))
    text(ax, x + (w - 30) / 2, y + h / 2 - 10, f"«{stereo}»", size=10.5, zorder=4)
    text(ax, x + (w - 30) / 2, y + h / 2 + 12, name, size=12, weight="bold", zorder=4)
    return {"l": x, "r": x + w, "t": y, "b": y + h, "cx": x + w / 2, "cy": y + h / 2}


def deployment_diagram():
    fig, ax = canvas()
    lap = node3d(ax, 30, 60, 1100, 730, "«device»\nPresenter Laptop (Windows 11, CPU)")
    br = node3d(ax, 70, 170, 420, 260, "«executionEnvironment»\nWeb Browser")
    py = node3d(ax, 560, 170, 520, 580, "«executionEnvironment»\nPython 3.14 runtime")
    ui = component(ax, 110, 290, 340, 100, "React UI (Vite :5173)")
    api = component(ax, 600, 280, 440, 90, "FastAPI backend (:8000)")
    model = component(ax, 600, 400, 440, 90, "ThermalSwinIR (PyTorch)")
    stream = component(ax, 600, 520, 440, 90, "PatchStreamer (rasterio)")
    ax.add_patch(Rectangle((600, 640), 440, 80, fc=FILL, ec=LINE, lw=LW, zorder=3))
    text(ax, 820, 664, "«artifact»", size=10.5, zorder=4)
    text(ax, 820, 690, "swinir_x2.pth · stream cache · ui_runs", size=11.5, weight="bold", zorder=4)
    pc = node3d(ax, 1300, 110, 460, 250, "«cloud»\nMicrosoft Planetary Computer")
    component(ax, 1340, 220, 380, 100, "STAC API + Landsat COGs", stereo="service")
    gh = node3d(ax, 1300, 520, 460, 200, "«cloud»\nGitHub Releases")
    ax.add_patch(Rectangle((1340, 615), 380, 70, fc=FILL, ec=LINE, lw=LW, zorder=3))
    text(ax, 1530, 636, "«artifact»", size=10.5, zorder=4)
    text(ax, 1530, 660, "SwinIR-S x2 weights (.pth)", size=11.5, weight="bold", zorder=4)
    # communication paths
    line(ax, [(ui["r"], 330), (api["l"], 330)])
    text(ax, 548, 312, "«HTTP / JSON»", size=10.5)
    line(ax, [(lap["r"] + 18, 260), (pc["l"], 260)])
    text(ax, 1215, 246, "«HTTPS range»", size=10.5)
    line(ax, [(lap["r"] + 18, 620), (gh["l"], 620)])
    text(ax, 1215, 606, "«HTTPS, first run»", size=10.5)
    dependency(ax, [(820, api["b"]), (820, model["t"])], "«use»", dx=34, dy=0)
    dependency(ax, [(api["r"], 325), (1062, 325), (1062, 565), (stream["r"], 565)])
    text(ax, 1064, 445, "«use»", size=10.5, ha="left", rotation=90)
    save(fig, "deployment_diagram.png")


if __name__ == "__main__":
    class_diagram()
    usecase_diagram()
    sequence_diagram()
    activity_diagram()
    deployment_diagram()
    print("saved to", OUT)
