"""Draw a snake that visits active days on a GitHub contribution calendar."""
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


def path_for(columns):
    """Walk through occupied rows in each week without jumping between cells."""
    row = 3
    route = [(x, row) for x in range(-12, 0)]
    for x, days in enumerate(columns):
        route.append((x, row))
        rows = sorted(y for y, _, n in days if n)
        if rows:
            target = rows if abs(row - rows[0]) <= abs(row - rows[-1]) else rows[::-1]
        elif x % 8 == 5:
            target = [1 if row >= 3 else 5]
        else:
            continue
        for dest in target:
            while row != dest:
                row += 1 if dest > row else -1
                route.append((x, row))
    route.extend((x, row) for x in range(len(columns), len(columns) + 13))
    return route


def render(weeks, owner):
    columns = []
    for week in weeks:
        days = []
        for item in week["contributionDays"]:
            d = date.fromisoformat(item["date"])
            count = item["contributionCount"]
            if not isinstance(count, int) or count < 0:
                raise ValueError("Unexpected contribution count")
            days.append(((d.weekday() + 1) % 7, d, count))
        if days:
            columns.append(days)
    days = [day for column in columns for day in column]
    if not 50 <= len(columns) <= 54 or len(days) < 350:
        raise ValueError("Incomplete GitHub calendar, keeping the previous SVG")
    active = [(d, n) for _, d, n in days if n]
    route = path_for(columns)
    width = 680 / len(columns)
    step = min(0.14, 29 / len(route))
    duration = f"{len(route) * step:.3f}s"
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="708", height="192",
                     viewBox="0 0 708 192", role="img")
    ET.SubElement(svg, "title").text = f"{owner} on GitHub, {sum(n for _, n in active)} contributions"

    def rect(parent, x, y, w, h, fill, r=2):
        return ET.SubElement(parent, "rect", x=str(x), y=str(y), width=str(w),
                             height=str(h), rx=str(r), fill=fill)

    def label(x, y, value, color="#b6c6d6", end=False):
        node = ET.SubElement(svg, "text", x=str(x), y=str(y), fill=color,
                             style="font: 12px ui-monospace, monospace")
        node.set("text-anchor", "end" if end else "start")
        node.text = value

    rect(svg, 0, 0, 708, 192, "#0d1925", 8)
    label(16, 23, owner.upper(), "#80efab")
    label(692, 23, days[0][1].strftime("%b %Y") + " - " + days[-1][1].strftime("%b %Y"), end=True)
    last = -4
    for x, column in enumerate(columns):
        if (x == 0 or any(d.day == 1 for _, d, _ in column)) and x - last >= 3 and x < len(columns)-2:
            label(round(14 + x * width), 47, column[-1][1].strftime("%b"))
            last = x

    clip = ET.SubElement(ET.SubElement(svg, "defs"), "clipPath", id="grid")
    rect(clip, 14, 52, 680, 96, "white", 0)
    grid = ET.SubElement(svg, "g", {"clip-path": "url(#grid)"})
    colors = ["#20343e", "#2dbb73", "#67f5a8", "#a0ffd1"]
    for x, column in enumerate(columns):
        for y, d, n in column:
            tile = rect(grid, round(15 + width*x, 2), 55+13*y, 11, 11, colors[min(n, 3)])
            if n:
                seen = route.index((x, y)) / len(route)
                ET.SubElement(tile, "animate", attributeName="fill", dur=duration,
                              repeatCount="indefinite", calcMode="discrete",
                              values=colors[min(n, 3)] + ";#20343e;" + colors[min(n, 3)],
                              keyTimes=f"0;{seen:.6f};1")

    values = ";".join(f"{15+width*x:.2f} {55+13*y}" for x, y in route)
    for i in reversed(range(11)):
        segment = ET.SubElement(grid, "g", transform="translate(-24 0)")
        ET.SubElement(segment, "animateTransform", attributeName="transform", type="translate",
                      values=values, calcMode="discrete", repeatCount="indefinite",
                      dur=duration, begin=f"{i*step:.3f}s")
        color = ["#f1eaff", "#d6bbff", "#b28af4", "#9566e2", "#784ec1"][min(4,(i+2)//3)]
        rect(segment, 0, 0, 11, 11, color, 3)
        if i == 0:
            for y in (3, 8):
                ET.SubElement(segment, "circle", cx="8", cy=str(y), r="1.1", fill="#211638")

    if active:
        for i, (d, n) in enumerate(active[-2:][::-1]):
            x = 510 - i * 200
            rect(svg, x, 165, 9, 9, colors[min(n, 3)])
            label(x + 16, 174, f"{d:%b} {d.day}  /  {n} contribution" + ("s" if n != 1 else ""))
    else:
        label(16, 174, "No contributions in this period")
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    image = render(calendar(owner), owner)
    output = Path(__file__).resolve().parents[1] / "assets" / "contribution-snake.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(image, encoding="utf-8")
