"""Build the README graphics from public GitHub activity and language byte counts."""

import json
import os
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

USER = "muhammadali382"
OUTPUT = Path("assets")
COLORS = {
    "TypeScript": "#3178c6", "Python": "#3572a5", "JavaScript": "#e8b723",
    "CSS": "#663399", "HTML": "#e34c26", "Jupyter Notebook": "#da5b0b",
    "C++": "#f34b7d", "Shell": "#65a30d", "Dart": "#008b89",
}


def fetch(url):
    request = Request(url, headers={"User-Agent": "profile-stats"})
    if url.startswith("https://api.github.com/") and os.getenv("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urlopen(request, timeout=30) as response:
        return response.read().decode()


def languages():
    totals = Counter()
    page = 1
    while True:
        repos = json.loads(fetch(f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}"))
        for repo in repos:
            if not repo["fork"]:
                totals.update(json.loads(fetch(repo["languages_url"])))
        if len(repos) < 100:
            break
        page += 1
    if not totals.total():
        raise ValueError("No language data returned")
    return totals


def contributions():
    html = fetch(f"https://github.com/users/{USER}/contributions")
    # Calendar cells are grouped by weekday. Join their accessible labels by ID.
    labels = dict(re.findall(r'<tool-tip [^>]*for="([^"]+)"[^>]*>(No|[\d,]+) contributions? on', html))
    days = {}
    for day, cell in re.findall(r'<td [^>]*data-date="([\d-]+)"[^>]*id="([^"]+)"', html):
        count = labels[cell]
        days[date.fromisoformat(day)] = 0 if count == "No" else int(count.replace(",", ""))
    if not days or abs((date.today() - max(days)).days) > 1:
        raise ValueError("Missing or stale contribution calendar")
    end = max(days)
    return [(end - timedelta(days=i), days[end - timedelta(days=i)]) for i in reversed(range(365))]


def element(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def text(svg, x, y, value, size=16, color="#172337", weight=500, anchor="start"):
    element(svg, "text", x=x, y=y, fill=color, font_size=size,
            font_weight=weight, text_anchor=anchor).text = str(value)


def panel(title, height):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 640 {height}")
    svg.set("font-family", "Arial, sans-serif")
    element(svg, "title").text = title
    element(svg, "rect", x=1, y=1, width=638, height=height-2, rx=14, fill="white", stroke="#d9e2ec")
    text(svg, 26, 39, title, 21, weight=700)
    return svg


def activity_chart(days):
    svg = panel("GitHub activity", 318)
    text(svg, 614, 38, "Last 365 days", 15, "#526379", anchor="end")
    counts = [count for _, count in days]
    for x, label, value in [(112, "Contributions", sum(counts)), (320, "Active days", sum(c > 0 for c in counts)),
                            (528, "Best day", max(counts))]:
        text(svg, x, 89, f"{value:,}", 34, weight=700, anchor="middle")
        text(svg, x, 114, label, 16, "#45566d", anchor="middle")
    for x in (216, 424):
        element(svg, "path", d=f"M{x} 62v54", stroke="#d9e2ec")
    recent = days[-30:]
    text(svg, 26, 158, "Daily contributions", 17, weight=700)
    text(svg, 614, 158, f"{sum(counts[-30:])} in 30 days", 16, "#526379", anchor="end")
    peak = max(1, max(counts[-30:]))
    for y in (200, 235, 270):
        element(svg, "path", d=f"M26 {y}H614", stroke="#e6edf3")
    for i, (day, count) in enumerate(recent):
        x = 30 + i * 19.9
        height = 70 * count / peak
        bar = element(svg, "rect", x=round(x, 1), y=round(270-max(height, 3), 1),
                      width=13, height=round(max(height, 3), 1), rx=3,
                      fill="#0a946e" if count else "#dbe4eb")
        element(bar, "title").text = f"{day}: {count}"
        if count == peak and i == counts[-30:].index(peak):
            text(svg, x + 6, 194, count, 14, "#087359", 700, "middle")
        if i in (0, 7, 14, 21, 29):
            label_x = min(589, max(51, x + 6))
            text(svg, label_x, 297, day.strftime("%b %d"), 15, "#526379", anchor="middle")
    return svg


def language_chart(totals):
    top = totals.most_common(8)
    rows = (len(top)+1)//2
    svg = panel("Most used languages", 96 + rows*35)
    text(svg, 614, 38, "By code size", 15, "#526379", anchor="end")
    x = 26
    for i, (name, size) in enumerate(totals.most_common()):
        share = size / totals.total()
        color = COLORS.get(name, "#64748b")
        width = 588 * share
        element(svg, "rect", x=round(x, 2), y=60, width=round(width, 2), height=12, fill=color)
        x += width
        if i < len(top):
            left = 32 + (i // rows)*303
            y = 106 + (i % rows)*35
            element(svg, "circle", cx=left, cy=y-5, r=6, fill=color)
            text(svg, left+16, y, name, 17)
            text(svg, left+272, y, f"{share:.2%}", 16, "#45566d", anchor="end")
    return svg


if __name__ == "__main__":
    charts = {"github-activity": activity_chart(contributions()), "languages": language_chart(languages())}
    for name, chart in charts.items():
        ET.indent(chart)
        ET.ElementTree(chart).write(OUTPUT / f"{name}.svg", encoding="utf-8")
