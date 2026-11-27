"""Sampling, durable session storage, and reports; no display dependency."""
import csv
import html
import json
import math
import os
from pathlib import Path
import random
import statistics

SCHEMA_VERSION = 1
GRID = 9


class QuitGame(Exception):
    pass


class PauseGame(Exception):
    def __init__(self, open_report=False):
        self.open_report = open_report


FIELDS = ["trial", "phase", "kind", "cell", "x", "y", "a", "b", "sampling", "zero_symbol", "question_text",
          "exposure_ms", "actual_exposure_ms", "response", "outcome",
          "correct", "response_ms"]


def question(rng, allow_zero=False):
    """Balance totals; new sessions require adding two nonzero operands."""
    total = rng.randrange(10) if allow_zero else rng.randrange(2, 10)
    a = rng.randrange(total + 1) if allow_zero else rng.randrange(1, total)
    return a, total - a


def question_text(target):
    zero = target.get('zero_symbol', '0')
    return '+'.join(zero if value == 0 else str(value) for value in (target['a'],target['b']))


def make_schedule(width, height, text_width, text_height, repeats, seed, grid=GRID,
                  allow_zero=False, zero_symbol='0'):
    """Positions are text centers. Each pass visits every peripheral cell once."""
    if grid < 3 or grid % 2 == 0:
        raise ValueError("Grid size must be an odd number of at least 3")
    if repeats < 1:
        raise ValueError("Answers per region must be positive")
    if width / grid < text_width + 16 or height / grid < text_height + 16:
        raise ValueError("Window is too small for the grid and question font")
    rng = random.Random(seed)
    schedule = []
    for _ in range(repeats):
        cells = [c for c in range(grid * grid) if c != grid * grid // 2]
        rng.shuffle(cells)
        for cell in cells:
            for kind in ("center", "peripheral"):
                target = grid * grid // 2 if kind == "center" else cell
                row, col = divmod(target, grid)
                if kind == "center":
                    x, y = width // 2, height // 2
                else:
                    x = rng.randint(math.ceil(col * width / grid + text_width / 2 + 8),
                                    math.floor((col + 1) * width / grid - text_width / 2 - 8))
                    y = rng.randint(math.ceil(row * height / grid + text_height / 2 + 8),
                                    math.floor((row + 1) * height / grid - text_height / 2 - 8))
                a, b = question(rng, allow_zero=allow_zero)
                schedule.append(dict(kind=kind, cell=target, x=x, y=y, a=a, b=b,
                                     zero_symbol=zero_symbol))
    return schedule


def choose_exposure(blocks):
    """Fastest practice block with >=90% correct; None if none passed."""
    passed = [b["exposure_ms"] for b in blocks
              if b["correct"] >= math.ceil(b["count"] * .9)]
    return min(passed) if passed else None


def layout(session):
    """Legacy sessions use a square grid; adaptive sessions use square pixel cells."""
    return session.get("columns", session["grid"]), session.get("rows", session["grid"])


def trial_budget(session):
    return session.get("trial_budget", len(session["schedule"]))


def adaptive_layout(width, height, text_width, text_height, spacing):
    if spacing < max(text_width / 2, text_height / 2) + 8:
        raise ValueError("Spacing is too small to separate the question from fixation")
    columns = int((width-text_width-16) // spacing) + 1
    rows = int((height-text_height-16) // spacing) + 1
    columns -= 1 - columns % 2
    rows -= 1 - rows % 2
    if min(columns, rows) < 3:
        raise ValueError("Window is too small for peripheral sampling")
    return dict(columns=columns, rows=rows, spacing=spacing,
                grid_left=width/2-columns*spacing/2,
                grid_top=height/2-rows*spacing/2)


def adaptive_pair(session):
    """Version 2 expands only from reliable neighbors, with no distant probes.

    Preserve version 1 rules when resuming older sessions.
    """
    local_only = session.get("adaptive_version", 1) >= 2
    columns, rows = layout(session)
    middle = rows//2 * columns + columns//2
    stats = cell_stats(session)
    peripheral_count = sum(v["n"] for c, v in stats.items() if c != middle)
    if peripheral_count >= 24 and not any(v["successes"] for c, v in stats.items() if c != middle):
        return []
    rng = random.Random(session["seed"] + peripheral_count * 104729)
    candidates = set()
    for cell, stat in stats.items():
        if cell != middle:
            if local_only:
                if stat["successes"] < 3 or stat["accuracy"] < .75:
                    continue
            elif stat["successes"] < 2:
                continue
        row, col = divmod(cell, columns)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nr, nc = row+dr, col+dc
                if 0 <= nr < rows and 0 <= nc < columns:
                    candidate = nr*columns+nc
                    data = stats[candidate]
                    if candidate != middle and data["n"] < session["repeats"] and not (
                            data["n"] >= 3 and data["successes"] == 0):
                        candidates.add(candidate)
    if local_only and not candidates:
        return []
    wide = not local_only and peripheral_count >= 24 and (peripheral_count-24) % 10 == 0
    if wide or not candidates:
        candidates = {c for c, v in stats.items()
                      if c != middle and v["n"] < session["repeats"]}
        if not candidates:
            return []
        minimum = min(stats[c]["n"] for c in candidates)
        candidates = {c for c in candidates if stats[c]["n"] == minimum}
        chosen = rng.choice(sorted(candidates))
        sampling = "wide_probe"
    else:
        # Prefer under-sampled frontier cells, then those closest to fixation.
        def priority(c):
            row, col = divmod(c, columns)
            return stats[c]["n"], (row-rows//2)**2+(col-columns//2)**2
        best = min(priority(c) for c in candidates)
        chosen = rng.choice(sorted(c for c in candidates if priority(c) == best))
        sampling = "frontier"
    pair = []
    for kind, cell in (("center", middle), ("peripheral", chosen)):
        row, col = divmod(cell, columns)
        x = round(session["width"]/2 + (col-columns//2)*session["spacing"])
        y = round(session["height"]/2 + (row-rows//2)*session["spacing"])
        a, b = question(rng, allow_zero=session.get("question_pool", "legacy") != "nonzero")
        pair.append(dict(kind=kind, cell=cell, x=x, y=y, a=a, b=b,
                         zero_symbol=session.get('zero_symbol','0'),
                         sampling="baseline" if kind == "center" else sampling))
    return pair


def save_session(path, session):
    """JSON is authoritative; replace atomically before refreshing CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(session, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    csv_path = path.with_suffix(".csv")
    csv_temp = path.with_suffix(".csv.tmp")
    with csv_temp.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(session["trials"])
    os.replace(csv_temp, csv_path)


def load_session(path):
    session = json.loads(Path(path).read_text(encoding="utf-8"))
    if session.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported session format (legacy CSV files cannot be resumed)")
    return session


def measured_trials(session):
    return [r for r in session["trials"] if r["phase"] == "measurement"]


def cell_stats(session):
    columns, row_count = layout(session)
    grouped = {}
    for record in measured_trials(session):
        grouped.setdefault(record["cell"], []).append(record)
    cells = {}
    for cell in range(columns * row_count):
        rows = grouped.get(cell, [])
        correct = [r for r in rows if r["correct"]]
        cells[cell] = dict(n=len(rows), successes=len(correct), accuracy=len(correct) / len(rows) if rows else None,
                           response_ms=statistics.median(r["response_ms"] for r in correct)
                           if correct else None)
    return cells


def write_heatmap(path, session):
    """Standalone SVG: discrete measured cells, without spatial interpolation."""
    columns, rows = layout(session)
    middle = rows//2 * columns + columns//2
    map_width = 550
    map_height = map_width * session["height"] / session["width"]
    adaptive = session.get("sampling") == "adaptive"
    scale = map_width / session["width"]
    step_x = session["spacing"] * scale if adaptive else map_width / columns
    step_y = session["spacing"] * scale if adaptive else map_height / rows
    offset_x = session["grid_left"] * scale if adaptive else 0
    offset_y = session["grid_top"] * scale if adaptive else 0
    bottom = 125 + map_height
    canvas_height = bottom + (650 if adaptive else 110)
    stats = cell_stats(session)
    n = len(measured_trials(session))
    complete = n == trial_budget(session) or session.get("status") == "complete"
    status = "Complete" if complete else "Partial"
    if adaptive and complete:
        status = "Sampling finished (partial screen coverage)"
    if session.get("status") == "no_peripheral_success":
        status = "Partial - no nearby successes"
    title = html.escape(str(session["player"]))
    exposure = session.get("exposure_ms")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1800" height="{canvas_height}" viewBox="0 0 1800 {canvas_height}">',
             f'<rect width="1800" height="{canvas_height}" fill="#101827"/>',
             '<g font-family="Arial,sans-serif" fill="#edf2fa">',
             f'<text x="28" y="36" font-size="24">{title} — {status} results</text>',
             f'<text x="28" y="65" font-size="15">{n} / {trial_budget(session)} question budget · exposure {exposure or "not selected"} ms</text>']
    for panel, label in enumerate(("Accuracy", "Median correct response", "Coverage")):
        left = 28 + panel * 590
        parts.append(f'<text x="{left}" y="105" font-size="20">{label}</text>')
        for cell, stat in stats.items():
            row, col = divmod(cell, columns)
            x, y = left + offset_x + col * step_x, 125 + offset_y + row * step_y
            fill, value = "#293446", "—"
            if cell == middle:
                value = "Center"
            elif stat["n"]:
                if panel == 0:
                    acc = stat["accuracy"]
                    fill = f'rgb({int(175 * (1-acc)+25)},{int(65+105*acc)},100)'
                    value = f'{acc:.0%}'
                elif panel == 1 and stat["response_ms"] is not None:
                    value = f'{stat["response_ms"]/1000:.2f} s'
                    strength = min(stat["response_ms"] / 3000, 1)
                    fill = f'rgb({int(35+130*strength)},80,{int(175-65*strength)})'
                elif panel == 2:
                    value = f'{stat["n"]}/{session["repeats"]}'
                    strength = min(stat["n"] / session["repeats"], 1)
                    fill = f'rgb(30,{int(65+100*strength)},{int(85+105*strength)})'
            gap = 1 if adaptive else 3
            accuracy_label = f'{stat["accuracy"]:.0%}' if stat["n"] else "untested"
            parts.append(f'<g><title>Row {row+1}, column {col+1}: {accuracy_label}; n={stat["n"]}; median correct response {stat["response_ms"]} ms</title>')
            parts.append(f'<rect x="{x}" y="{y}" width="{max(.1,step_x-gap)}" height="{max(.1,step_y-gap)}" rx="1" fill="{fill}"/>')
            if not adaptive:
                parts.append(f'<text x="{x+(step_x-3)/2}" y="{y+step_y*.45}" text-anchor="middle" font-size="{min(14,min(step_x,step_y)*.3)}">{value}</text>')
            if not adaptive and panel != 2 and cell != middle and stat["n"]:
                suffix = "*" if stat["n"] < 10 else ""
                parts.append(f'<text x="{x+(step_x-3)/2}" y="{y+step_y*.80}" text-anchor="middle" font-size="{min(10,min(step_x,step_y)*.23)}">n={stat["n"]}{suffix}</text>')
            parts.append('</g>')
        caption = ("Red: lower accuracy. Green: higher accuracy.",
                   "Blue: faster. Purple: slower (scale 0–3 s).",
                   "Brighter: more answers. Hover a location for counts.")[panel]
        parts.append(f'<text x="{left}" y="{bottom+28}" font-size="13">{caption}</text>')
    center = stats[middle]
    baseline = f'{center["accuracy"]:.0%}' if center["n"] else "—"
    parts.append(f'<text x="28" y="{bottom+58}" font-size="14">Center baseline: {baseline} across {center["n"]} answers. Gray: no estimate. * fewer than 10 answers. Practice excluded.</text>')
    parts.append(f'<text x="28" y="{bottom+84}" font-size="13">Exploratory screen-region performance; gaze is not verified. Screen aspect ratio preserved; no spatial smoothing.</text>')
    if adaptive:
        parts.append(f'<text x="28" y="{bottom+119}" font-size="20">Central detail: accuracy and answer count</text>')
        explored = [max(abs(c//columns-rows//2),abs(c%columns-columns//2))
                    for c,v in stats.items() if v["n"]]
        radius = min(max(4,max(explored,default=0)+1),10,rows//2,columns//2)
        zoom_step = min(44,460/(2*radius+1))
        for dr in range(-radius, radius+1):
            for dc in range(-radius, radius+1):
                cell = (rows//2+dr)*columns+columns//2+dc
                stat = stats[cell]
                x, y = 28+(dc+radius)*zoom_step, bottom+140+(dr+radius)*zoom_step
                fill, value = "#293446", "—"
                if cell == middle:
                    value = "Center"
                elif stat["n"]:
                    acc = stat["accuracy"]
                    fill = f'rgb({int(175*(1-acc)+25)},{int(65+105*acc)},100)'
                    value = f'{acc:.0%}'
                parts.append(f'<rect x="{x}" y="{y}" width="{zoom_step-2}" height="{zoom_step-2}" fill="{fill}"/>')
                parts.append(f'<text x="{x+(zoom_step-2)/2}" y="{y+zoom_step*.42}" text-anchor="middle" font-size="{min(12,zoom_step*.3)}">{value}</text>')
                if stat["n"] and cell != middle:
                    parts.append(f'<text x="{x+(zoom_step-2)/2}" y="{y+zoom_step*.78}" text-anchor="middle" font-size="{min(10,zoom_step*.24)}">n={stat["n"]}</text>')
        parts.append(f'<text x="530" y="{bottom+160}" font-size="15">Locations are {session["spacing"]} pixels apart. Gray means untested, not failed.</text>')
        if session.get("adaptive_version", 1) >= 2:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Three successes and at least 75% accuracy open neighboring locations. No distant probes.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Untested areas beyond the frontier remain unknown. Counts vary; small samples remain uncertain.</text>')
        else:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Two successes open neighboring locations. Three failures without a success stop local expansion there.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Occasional wider probes check outside the frontier. Counts vary; small samples remain uncertain.</text>')
        parts.append(f'<text x="530" y="{bottom+250}" font-size="15">Colored tiles represent tested locations, not proof that every point within a tile performs the same.</text>')
    parts.append('</g></svg>')
    output = Path(path).with_suffix(".svg")
    output.write_text("\n".join(parts), encoding="utf-8")
    return output


def export_heatmaps(path, session):
    """Generate the browser report and a portable PNG of the same report."""
    import resvg_py
    svg = write_heatmap(path, session)
    png = svg.with_suffix('.png')
    png.write_bytes(resvg_py.svg_to_bytes(svg_path=str(svg)))
    return svg, png
