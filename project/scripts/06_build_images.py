"""Draw the page backgrounds and campaign icons used by the Tableau workbook (needs Google Chrome).

They hold decoration only: cards, menu bar, icons. Every number and label in the workbook is live text.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path
from cleaning import ROOT
from dashboard_figures import BG, CARD, TRACK, LIME, GREY, WHITE, CAMPAIGNS, icon, figures

OUT = ROOT / "tableau/images"; OUT.mkdir(parents=True, exist_ok=True)
CHROME = shutil.which("google-chrome") or shutil.which("chrome") or shutil.which("chromium")
card = lambda x, y, w, h: f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{CARD}"/>'
box = lambda x, y, w, h, r, fill: f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>'


def menu(active):
    out = box(430, 676, 440, 58, 29, TRACK) + box(436 + active * 143, 682, 142, 46, 23, LIME)
    return out + "".join(icon(k, 436 + i * 143 + 24, 705, 22, BG if i == active else WHITE, 2) for i, k in enumerate(("Return", "Credit", "Test")))


f = figures(); lo, hi = f["cut_below"], f["scale_above"]
at = lambda v: 842 + v / 4.4 * 396
ruler = "".join(box(at(a) + 2, 380, at(b) - at(a) - 4, 52, 12, c) for a, b, c in ((0, lo, GREY), (lo, hi, TRACK), (hi, 4.4, LIME)))
ruler += f'<path d="M{at(1 / .45)} 378l-7-10h14z" fill="{WHITE}"/>'
actions = "".join(f'<circle cx="{858 + i * 142}" cy="600" r="18" fill="{TRACK}"/>' + icon(k, 858 + i * 142, 600, 20, LIME, 2)
                  for i, k in enumerate(("Holiday Gift Video", "Non-Brand Search", "Test")))
PAGES = {
    "bg-return": card(34, 84, 296, 572) + card(350, 84, 650, 572) + card(1020, 84, 246, 572) + box(62, 507, 240, 2, 1, TRACK) + menu(0),
    "bg-credit": card(34, 84, 520, 572) + card(574, 84, 420, 572) + card(1014, 84, 252, 572) + menu(1),
    "bg-test": card(34, 84, 760, 572) + card(814, 84, 452, 176) + card(814, 280, 452, 210) + card(814, 510, 452, 146)
               + "".join(box(842 + i * 50, 150, 44, 44, 11, LIME) for i in range(8)) + ruler + actions + menu(2)}


def shoot(name, svg, w, h, back="00000000"):
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "p.html"
        page.write_text(f'<body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" style="display:block">{svg}</svg></body>')
        subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=2", f"--default-background-color={back}",
                        f"--window-size={w},{h}", f"--screenshot={OUT / name}.png", page.as_uri()], check=True, capture_output=True, timeout=60)


for name, svg in PAGES.items():
    shoot(name, f'<rect width="1300" height="760" fill="{BG}"/>' + svg, 1300, 760)
# the disc sits on top of a colored circle drawn by Tableau; the hole lets the colored badge show through
hole = '<mask id="m"><rect width="78" height="78" fill="#fff"/><circle cx="66" cy="65" r="12" fill="#000"/></mask>'
for c in CAMPAIGNS:
    shoot("icon-" + c.lower().replace(" ", "-"), f'{hole}<g mask="url(#m)"><circle cx="39" cy="39" r="33.500" fill="{BG}"/><circle cx="66" cy="65" r="15" fill="{CARD}"/></g>'
          + icon(c, 39, 39, 32, WHITE), 78, 78)
print(len(list(OUT.glob("*.png"))), "images")
