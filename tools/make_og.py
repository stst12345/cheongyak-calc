#!/usr/bin/env python3
"""og-image.png (1200x630) 생성 — 실행: python3 tools/make_og.py"""
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
BG = "#f6f6f2"
INK = "#111827"
BRAND = "#0e3557"
BRAND_2 = "#164b74"
GOLD = "#f6cf8a"
ACCENT = "#c98a2b"
GRAY = "#475467"
MUTED = "#c9d6e3"
FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"


def f(size):
    return ImageFont.truetype(FONT, size)


img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

# 배경 장식
d.ellipse((860, -300, 1500, 340), fill="#f1ede0")
d.ellipse((-300, 440, 220, 960), fill="#edf1f4")

# 브랜드
d.rounded_rectangle((80, 58, 124, 102), radius=12, fill=BRAND)
d.line([(92, 88), (102, 78), (112, 88)], fill=GOLD, width=3)
d.line([(95, 86), (95, 95), (109, 95), (109, 86)], fill=GOLD, width=3)
d.text((138, 80), "내집마련 진단기", font=f(30), fill=INK, anchor="lm")

# 아이브로우
label = "청약 · 세금 · 대출 한 번에"
lw = d.textlength(label, font=f(22))
d.rounded_rectangle((80, 136, 80 + lw + 36, 180), radius=22, fill="#fbf2df")
d.text((80 + 18, 158), label, font=f(22), fill=ACCENT, anchor="lm")

# 헤드라인 (2번째 줄은 형광펜 효과)
d.text((80, 236), "내 청약가점,", font=f(72), fill=INK, anchor="lm", stroke_width=1, stroke_fill=INK)
d.rectangle((82, 334, 612, 362), fill="#f7e3b6")
d.text((80, 320), "지금 몇 점일까요?", font=f(72), fill=BRAND, anchor="lm", stroke_width=1, stroke_fill=BRAND)

# 서브카피
d.text((80, 414), "무주택기간 · 부양가족 · 통장 가입기간으로 계산하는", font=f(24), fill=GRAY, anchor="lm")
d.text((80, 450), "청약가점 84점부터 예치금 · 취득세 · DSR 대출 한도까지", font=f(24), fill=GRAY, anchor="lm")

# 칩
chips = [("청약가점 84점", 80), ("예치금 12가지", 268), ("취득세 · DSR", 468)]
for text, x in chips:
    w = d.textlength(text, font=f(21))
    d.rounded_rectangle((x, 500, x + w + 34, 544), radius=22, outline="#d5dbe1", width=2, fill="#ffffff")
    d.text((x + 17, 522), text, font=f(21), fill=INK, anchor="lm")

# 오른쪽 카드
card = (690, 86, 1120, 546)
d.rounded_rectangle(card, radius=34, fill=BRAND)
d.rounded_rectangle((700, 96, 1110, 536), radius=28, outline="#1d4a70", width=2)

cx, cy, r = 905, 268, 104
# 반원 게이지 (왼쪽 180° → 위 270° → 오른쪽 360°)
d.arc((cx - r, cy - r, cx + r, cy + r), start=180, end=360, fill="#2c5a7d", width=17)
d.arc((cx - r, cy - r, cx + r, cy + r), start=180, end=180 + 180 * (55 / 84), fill=GOLD, width=17)
d.text((cx, cy - 34), "55", font=f(72), fill="#ffffff", anchor="mm", stroke_width=1, stroke_fill="#ffffff")
d.text((cx, cy + 28), "/ 84점", font=f(21), fill=MUTED, anchor="mm")

rows = [("무주택기간", "20", 0.63), ("부양가족", "20", 0.57), ("통장 가입기간", "15", 0.88)]
y = 400
for label, val, ratio in rows:
    d.text((764, y), label, font=f(20), fill=MUTED, anchor="lm")
    d.text((1046, y), val, font=f(22), fill="#ffffff", anchor="rm")
    d.rounded_rectangle((764, y + 20, 1046, y + 27), radius=4, fill="#1d4a70")
    d.rounded_rectangle((764, y + 20, 764 + int(282 * ratio), y + 27), radius=4, fill="#8fd0b6")
    y += 46

img.save("og-image.png", optimize=True)
print("saved og-image.png", img.size)
