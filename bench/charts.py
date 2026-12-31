"""Draws the four charts from results.json and analysis.json (needs Pillow and DejaVu fonts). Okabe-Ito colours."""
import json, pathlib
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).parent
D = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
A = json.loads((HERE / "analysis.json").read_text(encoding="utf-8"))
BLUE, ORANGE, INK, GREY = "#0072B2", "#E69F00", "#111111", "#555555"
NAMES = {"qwen_v6": "v6 (mine)", "irys": "Irys (web)", "claude": "Claude", "rules_only": "Rules only", "chatgpt": "ChatGPT (web)",
         "rules+v6": "Rules + v6", "gemini": "Gemini (web)", "qwen_base": "Base Qwen*"}

def F(n, bold=False): return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf", n)

def canvas(h, title, sub):
    im = Image.new("RGB", (2000, h), "white"); g = ImageDraw.Draw(im)
    g.text((60, 36), title, font=F(52, True), fill=INK); g.text((60, 112), sub, font=F(30), fill=GREY)
    return im, g

def bar(g, x, y, w, h, colour, label):
    g.rectangle((x, y, x + max(w, 3), y + h), fill=colour); g.text((x + max(w, 3) + 14, y + h / 2), label, font=F(30), fill=INK, anchor="lm")

def main_chart():
    S = D["summary"]
    rows = sorted((s for s in S if s["model"] in NAMES), key=lambda s: -s["accuracy"])
    im, g = canvas(230 + 100 * len(rows) + 120, "100 held-out Indian name pairs", "Accuracy and false accepts (a match on a pair that is not one)")
    g.text((360, 176), "Accuracy %", font=F(32, True), fill=INK); g.text((1340, 176), "False accepts, of 54", font=F(32, True), fill=INK)
    for i, s in enumerate(rows):
        y = 230 + 100 * i
        g.text((60, y + 30), NAMES[s["model"]], font=F(34), fill=INK, anchor="lm")
        c = ORANGE if s["model"] in ("qwen_v6", "rules+v6", "rules_only") else BLUE
        bar(g, 360, y, s["accuracy"] * 8.2, 60, c, f"{s['accuracy']:.0f}")
        fa = sum(r["prediction"] == "match" and r["gold"] != "match" for r in D["rows"] if r["model"] == s["model"])
        bar(g, 1340, y, fa * 36, 60, c, str(fa))
    y = 240 + 100 * len(rows)
    g.text((60, y), "Orange: this project. * Base Qwen: 67 of 100 replies used a label that is not allowed; counted as wrong.", font=F(28), fill=GREY)
    g.text((60, y + 44), "Pairs are mostly synthetic and follow the labelling policy v6 was trained on.", font=F(28), fill=GREY)
    im.save(HERE / "chart.png", optimize=True)

def gate_chart():
    ms = [m for m in ("qwen_v6", "irys", "claude", "chatgpt", "gemini") if m in A["gate"]]
    im, g = canvas(250 + 150 * len(ms) + 110, "Hard errors before and after the rules gate", "Hard errors = false accepts + hard false rejects, out of 100 pairs")
    for x, c, t in ((360, BLUE, "model alone"), (700, ORANGE, "model + gate")):
        g.rectangle((x, 176, x + 36, 212), fill=c); g.text((x + 52, 194), t, font=F(30), fill=INK, anchor="lm")
    for i, m in enumerate(ms):
        y = 250 + 150 * i; v = A["gate"][m]
        g.text((60, y + 56), NAMES[m], font=F(34), fill=INK, anchor="lm")
        for j, (k, c) in enumerate((("before", BLUE), ("after", ORANGE))):
            bar(g, 360, y + 58 * j, v[k]["hard_errors"] * 60, 52, c, f"{v[k]['hard_errors']}   ({v[k]['accuracy']:.0f}% accurate, {v[k]['borderline_pct']:.0f}% deferred)")
    y = 260 + 150 * len(ms)
    g.text((60, y), "The gate cannot turn a rules non-match into a match, so zero false accepts follows from the rules having none here.", font=F(28), fill=GREY)
    im.save(HERE / "gate_ablation.png", optimize=True)

def heatmap():
    mixes = list(A["per_script"]); ms = [m for m in NAMES if m in A["per_script"][mixes[0]]["models"]]
    im, g = canvas(280 + 100 * len(ms) + 90, "Accuracy by script mix", "Percent correct. Small groups (10 to 37 pairs): one pair moves a cell by 3 to 10 points.")
    for j, s in enumerate(mixes):
        g.text((440 + 250 * j, 220), f"{s}\n({A['per_script'][s]['pairs']})", font=F(30, True), fill=INK, anchor="mm", align="center")
    for i, m in enumerate(ms):
        y = 280 + 100 * i
        g.text((60, y + 46), NAMES[m], font=F(34), fill=INK, anchor="lm")
        for j, s in enumerate(mixes):
            v = A["per_script"][s]["models"][m]["accuracy"]; t = v / 100
            fill = tuple(int(a + (b - a) * t) for a, b in zip((247, 251, 255), (0, 90, 160)))
            x = 320 + 250 * j
            g.rectangle((x, y, x + 240, y + 92), fill=fill)
            g.text((x + 120, y + 46), f"{v:.0f}", font=F(36, True), fill="white" if t > .55 else INK, anchor="mm")
    im.save(HERE / "per_script_heatmap.png", optimize=True)

def tax():
    T = A.get("tokenizer_tax")
    if not T: return
    toks = list(T); scripts = [s for s in T[toks[0]] if s != "Latin only"]
    colours = [BLUE, ORANGE, "#009E73"]
    top = max(T[t][s]["max"] for t in toks for s in scripts)
    im, g = canvas(250 + len(scripts) * (60 * len(toks) + 50) + 80, "Tokenizer tax: Indic tokens per Latin token", "Same names, cross-script pairs. Bar = mean; the maximum is printed.")
    for i, (t, c) in enumerate(zip(toks, colours)):
        x = 60 + 420 * i; g.rectangle((x, 176, x + 36, 212), fill=c); g.text((x + 52, 194), t, font=F(30), fill=INK, anchor="lm")
    y = 260
    for s in scripts:
        g.text((60, y + 30 * len(toks)), f"{s} ({T[toks[0]][s]['pairs']})", font=F(34), fill=INK, anchor="lm")
        for t, c in zip(toks, colours):
            v = T[t][s]; bar(g, 420, y, v["mean"] * 1100 / top, 52, c, f"{v['mean']:.2f}x   max {v['max']:.2f}x"); y += 60
        y += 50
    im.save(HERE / "tokenizer_tax.png", optimize=True)

if __name__ == "__main__":
    main_chart(); gate_chart(); heatmap(); tax()
