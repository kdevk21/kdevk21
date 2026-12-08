"""Generate the README's technology badges and public GitHub language breakdown."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET


# These badges describe my stack. The chart uses GitHub's byte counts instead.
STACK = [
    [("C++", 75), ("Java", 79), ("Python", 99), ("SQL", 76)],
    [("Spring Boot", 139), ("Git", 69), ("GitHub", 99)],
]
COLORS = {
    "C++": "#f06491", "Java": "#f6a04c", "Python": "#559bdb", "SQL": "#60d2ce",
    "Spring Boot": "#9bda65", "Git": "#fa755c", "GitHub": "#c5cedb",
    "JavaScript": "#f1e05a", "TypeScript": "#438aca", "C": "#a3a3af",
    "HTML": "#ea634a", "CSS": "#b58af3", "Shell": "#a2d86b", "Other": "#979da6",
}
EXTRA = ["#c09cf3", "#5bcfb3", "#f1b76e", "#d697c9", "#97b8ff"]


def public_code(owner):
    """Count only code in public repositories owned by this account, excluding forks."""
    raw = subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", f"users/{owner}/repos?type=owner&per_page=100"
    ])
    totals = Counter()
    repos = 0
    for page in json.loads(raw):
        for repo in page:
            if repo["fork"] or repo["private"] or repo["owner"]["login"].lower() != owner.lower():
                continue
            counts = json.loads(subprocess.check_output([
                "gh", "api", f"repos/{repo['full_name']}/languages"
            ]))
            if any(type(n) is not int or n < 0 for n in counts.values()):
                raise ValueError("Invalid language data from GitHub")
            totals.update(counts)
            repos += 1
    if not repos:
        raise ValueError("No public repositories returned, retaining the previous graphic")
    return +totals, repos


def size_label(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:,} B" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1000


def render(counts, repos):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="960", height="218",
                     viewBox="0 0 960 218", role="img")
    ET.SubElement(svg, "title").text = "Core technologies and language usage by public code size"
    ET.SubElement(svg, "style").text = (
        "text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif}"
        ".slice{animation:reveal .9s ease-out both;transform-origin:575px 90px}"
        "@keyframes reveal{from{opacity:.2;transform:rotate(-118deg)}to{opacity:1;transform:rotate(-90deg)}}"
        ".badge{animation:arrive 16s ease-in-out infinite backwards}"
        "@keyframes arrive{0%,100%{opacity:0;transform:translateY(5px)}"
        "2.5%,98.75%{opacity:1;transform:translateY(0)}}"
        "@media(prefers-reduced-motion:reduce){.slice,.badge{animation:none}}"
    )

    def shape(tag, parent=svg, **attrs):
        return ET.SubElement(parent, tag, {k.replace('_', '-'): str(v) for k, v in attrs.items()})

    def label(x, y, text, size=16, color="#e7e7eb", anchor="start", **kwargs):
        shape("text", x=x, y=y, font_size=size, fill=color, text_anchor=anchor, **kwargs).text = text

    for x in (1, 490):
        shape("rect", x=x, y=1, width=469, height=216, rx=10, fill="#0b0b0c", stroke="#303035")
    label(21, 36, "CORE TECHNOLOGIES", 13, "#a3a3ad", font_weight=600, letter_spacing=1)
    delay = 0
    for row, badges in enumerate(STACK):
        x, y = 21, 56 + row * 42
        for name, width in badges:
            color = COLORS[name]
            badge = shape("g", style=f"animation-delay:{delay}ms", **{"class": "badge"})
            delay += 190
            shape("rect", parent=badge, x=x, y=y, width=width, height=31, rx=15.5, fill=color,
                  fill_opacity=.105, stroke=color, stroke_opacity=.33)
            shape("circle", parent=badge, cx=x+17, cy=y+15.5, r=4.5, fill=color)
            label(x+29, y+21, name, 15, color, font_weight=500, parent=badge)
            x += width + 10

    total = sum(counts.values())
    rows = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    if len(rows) > 5:
        rows = rows[:4] + [("Other", sum(n for _, n in rows[4:]))]
    ring = dict(cx=575, cy=90, r=54, fill="none", stroke_width=22)
    shape("circle", **ring, stroke="#24252a")
    offset = 0
    for i, (name, n) in enumerate(rows):
        percent = n * 100 / total
        color = COLORS.get(name, EXTRA[i])
        arc = shape("circle", **ring, stroke=color, pathLength=100,
                    stroke_dasharray=f"{percent:.7f} {100-percent:.7f}",
                    stroke_dashoffset=f"{-offset:.7f}", transform="rotate(-90 575 90)")
        arc.set("class", "slice")
        offset += percent
        y = 90 + (i - (len(rows)-1)/2) * 30
        shape("circle", cx=675, cy=y, r=6, fill=color)
        label(691, y+5, name if len(name) <= 19 else name[:18] + "…")
        value = "<0.1%" if percent < .1 else f"{percent:.1f}".removesuffix(".0") + "%"
        label(938, y+5, value, 16, "#c5c5cd", "end")
    if not rows:
        label(669, 95, "Waiting for language data", 15, "#c5c5cd")
    label(575, 95, f"{len(counts)} lang" + ("" if len(counts) == 1 else "s"),
          14, "#d1d1d7", "middle")
    scope = "repository" if repos == 1 else "repositories"
    label(510, 194, f"Based on {size_label(total)} of code across {repos} public {scope}",
          14, "#a0a0aa")
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    result = render(*public_code(os.environ["GITHUB_REPOSITORY_OWNER"]))
    destination = Path(__file__).resolve().parents[1] / "assets" / "tech-stack.svg"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(result, encoding="utf-8")
