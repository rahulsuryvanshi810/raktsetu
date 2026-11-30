"""Make the LinkedIn images: 8 slides (1080 x 1350) as PNG photos and as one carousel PDF.

    python scripts/make_linkedin.py [extra_output_folder]
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "linkedin"
S = ROOT / "reports" / "screenshots"
W, H = 1080, 1350
BR, INK, BG = (127, 29, 29), (31, 31, 36), (243, 239, 238)


def font(sz, bold=False):
    for f in (["C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/segoeuib.ttf"] if bold else ["C:/Windows/Fonts/segoeui.ttf"]):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def wrap(d, text, f, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def slide(title, body, img=None, n=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 150], fill=BR)
    d.text((60, 38), "RaktSetu", font=font(40, True), fill="white")
    d.text((60, 92), "Blood bank supply chain analytics", font=font(24), fill=(246, 215, 213))
    if n:
        d.text((W - 120, 52), f"{n}/8", font=font(30, True), fill=(242, 184, 181))
    y = 200
    for ln in wrap(d, title, font(52, True), W - 120):
        d.text((60, y), ln, font=font(52, True), fill=INK)
        y += 66
    y += 14
    for para in body:
        for ln in wrap(d, para, font(32), W - 120):
            d.text((60, y), ln, font=font(32), fill=(70, 70, 76))
            y += 44
        y += 14
    if img:
        s = Image.open(img).convert("RGB")
        r = (W - 80) / s.width
        s = s.resize((W - 80, int(s.height * r)), Image.LANCZOS)
        if s.height > H - y - 90:
            s = s.crop((0, 0, s.width, H - y - 90))
        im.paste(s, (40, y + 10))
    d.text((60, H - 60), "github.com/rahulsuryvanshi810/raktsetu", font=font(26), fill=(96, 94, 92))
    return im


SLIDES = [
    ("Hospitals were 28,341 units short. 63,250 units expired.",
     ["How can both happen at once? I traced 3.4 lakh blood units across 10 blood centres and 40 hospitals in western Maharashtra to find out.", "Swipe →"],
     "powerbi-1-network-overview.png"),
    ("Short here, expired there",
     ["In 96% of months one centre ran short while another nearby centre let the same component expire."], "overview.png"),
    ("Days of cover, centre by blood group",
     ["Colour-coded stock position: red = under 2 days, amber = under 5, purple = over-stocked."], "powerbi-2-stock-expiry.png"),
    ("Platelets follow dengue",
     ["5-day shelf life: fill rate falls to 54% in the dengue season, yet 46% of Jan–Apr platelets expire. Rh-negative patients get 73% of red cells vs 92%."],
     "powerbi-3-shortages.png"),
    ("Donors don't come back",
     ["Only 43% of first-time donors give again within a year. A return model ranks 66,000 eligible donors to call first."],
     "powerbi-4-donors-camps.png"),
    ("Forecast and tonight's action plan",
     ["Seasonal index beat gradient boosting on the dengue peak (15% vs 21.6% error). Plus a nightly plan to move near-expiry units."],
     "powerbi-5-forecast-plan.png"),
    ("Work as one network: 26% fewer shortages",
     ["Same donations, same patients. Wider emergency calls + nightly moves of near-expiry units: −26% units short, −11% units expired."],
     "powerbi-6-network-policy.png"),
    ("How I built it",
     ["Power BI: 92 DAX measures, RLS, what-if, 6 pages", "SQL: 15 questions, CTEs + window functions", "Tableau: LOD + table calcs",
      "Python: inventory simulation, forecasting, donor model", "Live dashboard + 18 data-quality tests", "",
      "Live: rahulsuryvanshi810.github.io/raktsetu"], None),
]

if __name__ == "__main__":
    outs = [OUT / "photos"] + [Path(p) for p in sys.argv[1:]]
    for o in outs:
        o.mkdir(parents=True, exist_ok=True)
    ims = [slide(t, b, S / i if i else None, k + 1) for k, (t, b, i) in enumerate(SLIDES)]
    for k, im in enumerate(ims):
        for o in outs:
            im.save(o / f"{k + 1:02d}-raktsetu.png")
    ims[0].save(OUT / "RaktSetu_carousel.pdf", save_all=True, append_images=ims[1:], resolution=150)
    ims[0].save(OUT / "cover.png")
    print(f"{len(ims)} photos ->", ", ".join(str(o) for o in outs))
