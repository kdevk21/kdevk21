"""Move a snake through every box on a GitHub contribution calendar."""
from datetime import date
import json
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET

QUERY = """query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def calendar(owner):
    data = subprocess.check_output(
        ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "login=" + owner]
    )
    return json.loads(data)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]


PITCH = 16
TOP = 84
WIDTH, HEIGHT = 960, 236
BASE_LENGTH = 11
STEP_SECONDS = 0.1
LEVELS = ("#212b40", "#31c48d", "#5fe6a7", "#91f6ba", "#c0ffcf")


def grid_route(columns):
    """Cover the calendar once, one neighboring day box per move."""
    # The first week may start after Sunday. Finish it on Saturday.
    for row, _, _ in sorted(columns[0]):
        yield 0, row

    # Sweep short rows so the turns stay visible. An odd number of strips
    # ends on Sunday, where the final (possibly partial) week starts.
    width = len(columns) - 2
    strips = 5
    for strip in range(strips):
        start = 1 + strip * width // strips
        stop = 1 + (strip + 1) * width // strips
        for offset in range(7):
            row = offset if strip % 2 else 6 - offset
            xs = range(start, stop)
            for x in reversed(xs) if offset % 2 else xs:
                yield x, row

    for row, _, _ in sorted(columns[-1]):
        yield len(columns) - 1, row


def animation_frames(columns, left, segments):
    route = list(grid_route(columns))
    expected = {(x, y) for x, col in enumerate(columns) for y, _, _ in col}
    markers = {cell: i for i, cell in enumerate(route)}
    if markers.keys() != expected or len(markers) != len(route):
        raise ValueError("Route must visit each calendar box exactly once")

    # Only cardinal moves are legal. The head faces the next cell.
    angles = {(1, 0): 0, (0, 1): 90, (-1, 0): 180, (0, -1): 270}
    positions, directions = [], []
    for i, (x, y) in enumerate(route):
        cx = left + (x + .5) * PITCH
        cy = TOP + y * PITCH
        positions.append(f"{cx:g} {cy:g}")
        nx, ny = route[i + 1] if i + 1 < len(route) else (x + 1, y)
        directions.append(str(angles[nx - x, ny - y]))

    # Let every segment leave the grid before the next lap.
    rest = segments + 2
    positions.extend(["-32 -32"] * rest)
    directions.extend(["0"] * rest)
    return ";".join(positions), ";".join(directions), markers, len(positions)


def node(parent, name, **attrs):
    return ET.SubElement(parent, name, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def box(parent, x, y, w, h, color, radius=0, **attrs):
    return node(parent, "rect", x=x, y=y, width=w, height=h, fill=color, rx=radius, **attrs)


def label(parent, x, y, text, color="#b5bfd5", size=15, weight=500, anchor="start"):
    node(parent, "text", x=x, y=y, fill=color, font_size=size, font_weight=weight,
         text_anchor=anchor).text = text


def render(weeks, owner):
    columns = []
    for week in weeks:
        days = []
        for item in week["contributionDays"]:
            d = date.fromisoformat(item["date"])
            count = item["contributionCount"]
            if type(count) is not int or count < 0:
                raise ValueError("Unexpected contribution count")
            days.append(((d.weekday() + 1) % 7, d, count))
        if days:
            columns.append(days)
    days = [day for column in columns for day in column]
    if not 50 <= len(columns) <= 54 or len(days) < 350:
        raise ValueError("Incomplete GitHub calendar, keeping the previous SVG")
    active = [(d, n) for _, d, n in days if n]
    total = sum(n for _, n in active)
    left = (WIDTH - len(columns) * PITCH) / 2
    segments = BASE_LENGTH + min(4, len(active))
    positions, directions, marker, frames = animation_frames(columns, left, segments)
    duration = frames * STEP_SECONDS
    timing = dict(dur=f"{duration:.4f}s", repeatCount="indefinite")

    def begin(step):
        return f"{step * STEP_SECONDS:.5f}s"

    def fade(target, start, values, times):
        node(target, "animate", attributeName="opacity", begin=begin(start),
             values=values, keyTimes=";".join(f"{t:.6f}" for t in times), **timing)

    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(WIDTH),
                     height=str(HEIGHT), viewBox=f"0 0 {WIDTH} {HEIGHT}", role="img")
    svg.set("font-family", "Segoe UI, Helvetica, Arial, sans-serif")
    noun = "contribution" if total == 1 else "contributions"
    node(svg, "title").text = f"{owner} on GitHub, {total} {noun}"
    node(svg, "desc").text = "A violet snake moves one square at a time, visiting every day in the calendar."
    node(svg, "style").text = "@media (prefers-reduced-motion: reduce){.motion{display:none}}"
    defs = node(svg, "defs")
    glow = node(defs, "radialGradient", id="glow")
    node(glow, "stop", offset="0%", stop_color="#d5b1ff", stop_opacity=".46")
    node(glow, "stop", offset="100%", stop_color="#b886ff", stop_opacity="0")
    bg = node(defs, "linearGradient", id="dusk", x2="0%", y2="100%")
    node(bg, "stop", offset="0%", stop_color="#181529")
    node(bg, "stop", offset="65%", stop_color="#0d1220")
    box(svg, 1, 1, WIDTH-2, HEIGHT-2, "url(#dusk)", 15, stroke="#303348", stroke_width=2)
    label(svg, left, 34, "@" + owner, "#ebdfff", 19, 650)
    label(svg, WIDTH - left, 34, f"{days[0][1]:%b %Y} \u2013 {days[-1][1]:%b %Y}", anchor="end")
    last = -4
    for x, col in enumerate(columns):
        if (not x or any(d.day == 1 for _, d, _ in col)) and x-last >= 3 and x < len(columns)-1:
            label(svg, left+PITCH*x, 64, f"{col[-1][1]:%b}", "#9da9c2", 14)
            last = x
    tiles = node(svg, "g")
    events = []
    for x, col in enumerate(columns):
        for y, d, n in col:
            cx, cy = left + (x + .5)*PITCH, TOP + y*PITCH
            color = LEVELS[min(n, 4)]
            box(tiles, cx-7, cy-7, 14, 14, color, 3)
            if n:
                events.append((marker[x, y], cx, cy))

    # Clip the moving parts inside the card, including segments awaiting their start.
    clip = node(defs, "clipPath", id="lane")
    node(clip, "rect", x=2, y=TOP-18, width=WIDTH-4, height=6*PITCH+36)
    fx = node(svg, "g", clip_path="url(#lane)", **{"class": "motion"})
    hits = sorted(step for step, _, _ in events)
    recovery = segments / frames
    for step, cx, cy in events:
        cover = box(fx, cx-7, cy-7, 14, 14, LEVELS[0], 3, opacity=0)
        fade(cover, step, "1;1;0;0", [0, recovery, recovery + 2/frames, 1])

    for i in reversed(range(segments)):
        segment = node(fx, "g")
        node(segment, "animateTransform", attributeName="transform", type="translate",
             calcMode="discrete", begin=begin(i), values=positions, **timing)
        if i >= BASE_LENGTH:
            # Grow at the first pickups and reset only while the tail is offscreen.
            hit = hits[i-BASE_LENGTH]
            fade(segment, 0, "0;0;1;1", [0, hit/frames, (hit+1)/frames, 1])
        if i:
            size = round(max(7.5, 14.0 - .022*i*i - .1*i), 2)
            color = ("#d8c3ff", "#c6a6ff", "#b58aff", "#a775ff", "#965cf6",
                     "#874ae9", "#7941d3", "#6d3abf", "#6136ab")[min(i-1, 8)]
            box(segment, -size/2, -size/2, size, size, color, round(size*.31, 2))
            box(segment, round(-size*.26, 2), round(-size*.34, 2), round(size*.52, 2), 1.3, "#ffffff", .65, opacity=.25)
        else:
            head = node(segment, "g")
            node(head, "animateTransform", attributeName="transform", type="rotate",
                 calcMode="discrete", values=directions, **timing)
            node(head, "circle", r=20, fill="url(#glow)")
            tongue = node(head, "path", d="M6 0H12M12 0L15 -2M12 0L15 2", fill="none",
                          stroke="#ff91b1", stroke_width=1.7, stroke_linecap="round")
            node(tongue, "animate", attributeName="opacity", values="0;0;1;1;0;0",
                 keyTimes="0;.56;.61;.72;.78;1", dur="1.7s", repeatCount="indefinite")
            box(head, -7, -7, 14, 14, "#f6efff", 4.5)
            for y in (-3.6, 3.6):
                node(head, "circle", cx=3, cy=y, r=1.85, fill="#29174c")

    # A small, timed spark at each pickup, above the head and below the labels.
    for step, cx, cy in events:
        origin = node(fx, "g", transform=f"translate({cx} {cy})")
        burst = node(origin, "g", opacity=0)
        flash = .48 / duration
        fade(burst, step, "0;1;.85;0;0", [0, flash*.12, flash*.44, flash, 1])
        node(burst, "animateTransform", attributeName="transform", type="scale",
             begin=begin(step), values=".55;1.6;1.6", keyTimes=f"0;{flash:.6f};1", **timing)
        node(burst, "circle", r=12, stroke="#81ffcf", stroke_width=1.6, fill="none")
        for x, y in ((-15, -11), (12, -14), (15, 11), (-12, 14)):
            box(burst, x-1.7, y-1.7, 3.4, 3.4, "#d6ffcb", .6)

    label(svg, left, 218, f"{total:,} {noun}", "#cdb2ff", 16, 600)
    for i, (d, n) in enumerate(reversed(active[-2:])):
        x = WIDTH-left-218*(i+1)
        box(svg, x, 207, 11, 11, LEVELS[min(n, 4)], 3)
        text = f"{d:%b} {d.day} \u00b7 {n:,} contribution" + ("s" if n != 1 else "")
        label(svg, x+19, 218, text, "#cad4e6")
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    image = render(calendar(owner), owner)
    output = Path(__file__).resolve().parents[1] / "assets" / "contribution-snake.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(image, encoding="utf-8")
