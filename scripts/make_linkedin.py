"""Make the LinkedIn carousel: 9 pages (1080 x 1350, 4:5) as one PDF document + PNG photos.

    python scripts/make_linkedin.py [extra_output_folder]

Design: cover with the hook and three headline numbers; one insight per page (big number + one
sentence + the chart that proves it, in a rounded card); a 'how I built it' page; a closing page with
links. Every page has the same header, page counter, progress dots and a 'Swipe' cue.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "linkedin"
S = ROOT / "reports" / "screenshots"
W, H = 1080, 1350
RED, RED_D, INK, INK2, BG, CARD = (179, 38, 30), (127, 29, 29), (28, 28, 34), (96, 94, 100), (246, 242, 241), (255, 255, 255)
BLUE, ORANGE, GREEN = (42, 111, 219), (232, 113, 28), (30, 158, 106)
NAME = "Rahul Suryavanshi"


def font(sz, bold=False):
    names = ["C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/segoeuib.ttf"] if bold else ["C:/Windows/Fonts/segoeui.ttf"]
    for f in names:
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


def text_block(d, x, y, text, size, color, width, bold=False, gap=1.25):
    f = font(size, bold)
    for ln in wrap(d, text, f, width):
        d.text((x, y), ln, font=f, fill=color)
        y += int(size * gap)
    return y


def drop(n):
    """Blood-drop logo."""
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([n * 0.12, n * 0.34, n * 0.88, n * 0.98], fill=RED)
    d.polygon([(n * 0.5, 0), (n * 0.15, n * 0.55), (n * 0.85, n * 0.55)], fill=RED)
    d.line([(n * 0.35, n * 0.68), (n * 0.65, n * 0.68)], fill="white", width=max(3, n // 12))
    d.line([(n * 0.5, n * 0.53), (n * 0.5, n * 0.83)], fill="white", width=max(3, n // 12))
    return im


def frame(page, total, dark=False):
    im = Image.new("RGB", (W, H), RED_D if dark else BG)
    d = ImageDraw.Draw(im)
    logo = drop(54)
    if dark:
        d.ellipse([52, 44, 120, 112], fill=(255, 255, 255))
    im.paste(logo, (59, 50), logo)
    d.text((132, 50), "RaktSetu", font=font(34, True), fill="white" if dark else INK)
    d.text((132, 92), "Blood bank supply chain analytics", font=font(20), fill=(246, 215, 213) if dark else INK2)
    d.text((W - 60 - d.textlength(f"{page}/{total}", font=font(24, True)), 66), f"{page}/{total}",
           font=font(24, True), fill=(242, 184, 181) if dark else INK2)
    # footer: name + progress dots + swipe cue
    fc = (246, 215, 213) if dark else INK2
    d.text((60, H - 78), NAME, font=font(24, True), fill="white" if dark else INK)
    d.text((60, H - 46), "Data Analyst · Power BI · SQL · Python", font=font(18), fill=fc)
    x0 = W / 2 - total * 11
    for i in range(total):
        cx = x0 + i * 22
        on = i + 1 == page
        col = ("white" if dark else RED) if on else ((170, 90, 90) if dark else (214, 205, 203))
        d.ellipse([cx, H - 60, cx + 12, H - 48], fill=col)
    if page < total:
        cue = "Swipe  →"
        f = font(26, True)
        d.text((W - 60 - d.textlength(cue, font=f), H - 68), cue, font=f, fill="white" if dark else RED)
    return im, d


def card(im, path, box, crop_top=0, crop=None):
    """Paste a screenshot into a rounded white card with a soft shadow, fitted to box."""
    x, y, w, h = box
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x + 4, y + 10, x + w + 4, y + h + 10], 22, fill=(0, 0, 0, 55))
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    im.paste(sh, (0, 0), sh)
    ImageDraw.Draw(im).rounded_rectangle([x, y, x + w, y + h], 22, fill=CARD)
    s = Image.open(path).convert("RGB")
    s = s.crop(crop) if crop else s.crop((0, crop_top, s.width, s.height))
    pad = 14
    r = min((w - 2 * pad) / s.width, (h - 2 * pad) / s.height)
    s = s.resize((int(s.width * r), int(s.height * r)), Image.LANCZOS)
    mask = Image.new("L", s.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s.width, s.height], 12, fill=255)
    im.paste(s, (x + (w - s.width) // 2, y + (h - s.height) // 2), mask)


def stat_page(page, total, kicker, number, number_color, headline, sub, shot, crop_top=0, crop=None):
    im, d = frame(page, total)
    d.text((60, 170), kicker.upper(), font=font(22, True), fill=RED)
    d.text((56, 200), number, font=font(110, True), fill=number_color)
    y = text_block(d, 60, 340, headline, 44, INK, W - 120, bold=True)
    y = text_block(d, 60, y + 10, sub, 29, INK2, W - 120)
    card(im, S / shot, (40, max(y + 30, 600), W - 80, H - max(y + 30, 600) - 110), crop_top, crop)
    return im


def cover(total):
    im, d = frame(1, total, dark=True)
    d.text((60, 175), "I TRACED 3.4 LAKH BLOOD UNITS", font=font(24, True), fill=(242, 184, 181))
    y = text_block(d, 60, 215, "Hospitals ran short of blood while blood banks let it expire.", 66, "white", W - 120, bold=True, gap=1.15)
    y = text_block(d, 60, y + 16, "Here's why, and how to fix it.", 38, (246, 215, 213), W - 120)
    # three stat tiles
    stats = [("28,341", "units short"), ("63,250", "units expired"), ("−26%", "shortages with one fix")]
    tw = (W - 120 - 2 * 20) // 3
    ty = y + 40
    for i, (v, k) in enumerate(stats):
        x = 60 + i * (tw + 20)
        d.rounded_rectangle([x, ty, x + tw, ty + 150], 18, fill=(150, 40, 36))
        d.text((x + 22, ty + 22), v, font=font(48, True), fill="white")
        d.text((x + 22, ty + 92), k, font=font(22), fill=(246, 215, 213))
    card(im, S / "powerbi-1-network-overview.png", (40, ty + 185, W - 80, H - (ty + 185) - 110))
    return im


def build_page(total):
    im, d = frame(total - 1, total)
    d.text((60, 170), "HOW I BUILT IT", font=font(22, True), fill=RED)
    y = text_block(d, 60, 205, "One dataset, four tools, one question.", 52, INK, W - 120, bold=True)
    items = [("Power BI", "17-table star schema · 92 DAX measures · row-level security · safety-stock what-if · 6 pages"),
             ("SQL", "15 business questions · CTEs · RANK, NTILE, LAG, running totals"),
             ("Python", "day-by-day inventory simulation (first-expiry-first-out, ABO/Rh rules) · forecasting with back-test · donor-return model"),
             ("Tableau", "LOD expressions · table calculations · parameters"),
             ("Web + quality", "live interactive dashboard · 18 data-quality tests on every push")]
    y += 30
    for t, desc in items:
        d.rounded_rectangle([60, y, W - 60, y + 150], 18, fill=CARD, outline=(230, 223, 221))
        d.rectangle([60, y + 18, 68, y + 132], fill=RED)
        d.text((92, y + 22), t, font=font(32, True), fill=INK)
        text_block(d, 92, y + 66, desc, 24, INK2, W - 200)
        y += 168
    return im


def closing(total):
    im, d = frame(total, total, dark=True)
    d.text((60, 175), "WHAT I LEARNED", font=font(24, True), fill=(242, 184, 181))
    y = text_block(d, 60, 215, "The fix wasn't more donors. It was sharing.", 62, "white", W - 120, bold=True, gap=1.15)
    y = text_block(d, 60, y + 20, "Same donations, same patients. When centres act as one network, 26% fewer patients go short and 11% fewer units are wasted.", 32, (246, 215, 213), W - 120)
    y = text_block(d, 60, y + 20, "And on the dengue peak, a simple seasonal model beat gradient boosting (15% vs 21.6% error): two years of data is one season for ML.", 32, (246, 215, 213), W - 120)
    y += 50
    for label, url in [("Live dashboard", "rahulsuryvanshi810.github.io/raktsetu"),
                       ("Code, SQL & Power BI file", "github.com/rahulsuryvanshi810/raktsetu")]:
        d.rounded_rectangle([60, y, W - 60, y + 120], 18, fill=(150, 40, 36))
        d.text((90, y + 18), label, font=font(24), fill=(246, 215, 213))
        d.text((90, y + 56), url, font=font(34, True), fill="white")
        y += 140
    y += 20
    text_block(d, 60, y, "Open to data analyst internships and entry-level roles. Can join immediately. Feedback welcome!", 30, "white", W - 120, bold=True)
    d.text((60, H - 140), "Synthetic data generated from documented blood-bank rules.", font=font(20), fill=(220, 170, 168))
    return im


def build():
    total = 9
    pages = [
        cover(total),
        stat_page(2, total, "The paradox", "96%", RED, "of months: one centre ran short while another nearby let blood expire.",
                  "Pune Central was letting O+ red cells expire while Hadapsar, 11 km away, couldn't fill O+ requests.",
                  "powerbi-1-network-overview.png", crop=(20, 232, 808, 492)),
        stat_page(3, total, "Stock position", "83 shelves", INK, "below safe stock on the last day, while others hold 100+ days.",
                  "A colour-coded matrix of every centre × blood group: red under 2 days, amber under 5, purple over-stocked.",
                  "powerbi-2-stock-expiry.png", crop=(18, 232, 636, 492)),
        stat_page(4, total, "Platelets & dengue", "46%", ORANGE, "of platelets made in Jan–Apr expire. In dengue season only 54% of requests are met.",
                  "Platelets last 5 days. Supply follows the camp calendar; demand follows mosquitoes.",
                  "powerbi-3-shortages.png", crop=(872, 232, 1308, 492)),
        stat_page(5, total, "Rare blood groups", "73% vs 92%", BLUE, "Rh-negative patients get far less of the blood they need.",
                  "22% of O-negative units are used for other groups in emergencies, draining the only group O-negative patients can receive.",
                  "powerbi-3-shortages.png", crop=(430, 232, 846, 492)),
        stat_page(6, total, "Donors", "43%", INK, "of first-time donors come back within a year.",
                  "A return model ranks 66,000 eligible donors so centres call the right people first, before the summer crunch.",
                  "powerbi-4-donors-camps.png"),
        stat_page(7, total, "The fix", "−26%", GREEN, "units short when centres work as one network.",
                  "Wider emergency calls + moving near-expiry units every night to centres running low. Also −11% units expired.",
                  "powerbi-6-network-policy.png"),
        build_page(total),
        closing(total),
    ]
    return pages


if __name__ == "__main__":
    outs = [OUT / "photos"] + [Path(p) for p in sys.argv[1:]]
    for o in outs:
        o.mkdir(parents=True, exist_ok=True)
        for old in o.glob("*-raktsetu.png"):
            old.unlink()
    pages = build()
    for k, im in enumerate(pages):
        for o in outs:
            im.save(o / f"{k + 1:02d}-raktsetu.png")
    pages[0].save(OUT / "RaktSetu_carousel.pdf", save_all=True, append_images=pages[1:], resolution=150)
    pages[0].save(OUT / "cover.png")
    print(f"{len(pages)} pages -> RaktSetu_carousel.pdf + PNGs in", ", ".join(str(o) for o in outs))
