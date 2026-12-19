"""Portada de «IA al Día»: 3000x3000, tipográfica, con una onda de dos voces."""
import math
import random
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W = H = 3000
M = 240  # margen
BG = (14, 16, 32)
INK = (246, 243, 236)
CORAL = (255, 107, 74)  # Lucía
AMBER = (255, 200, 87)  # Dani
MUTED = (150, 156, 184)
FONT = "/System/Library/Fonts/Avenir Next.ttc"
HEAVY, BOLD, DEMI = 8, 0, 2

img = Image.new("RGB", (W, H), BG)

# Resplandor cálido arriba a la derecha y frío abajo a la izquierda
glow = Image.new("RGB", (W, H), BG)
g = ImageDraw.Draw(glow)
g.ellipse((1500, -700, 3700, 1500), fill=(120, 44, 52))
g.ellipse((-900, 1900, 1300, 4100), fill=(30, 36, 78))
img = Image.blend(img, glow.filter(ImageFilter.GaussianBlur(420)), 0.9)
d = ImageDraw.Draw(img)

# Título
f_ia = ImageFont.truetype(FONT, 1180, index=HEAVY)
f_al = ImageFont.truetype(FONT, 470, index=BOLD)
x0 = M - 40
box = d.textbbox((0, 0), "IA", font=f_ia)
d.text((M - box[0], M - box[1] - 30), "IA", font=f_ia, fill=INK)
ia_bottom = M - 30 + (box[3] - box[1])
box2 = d.textbbox((0, 0), "al Día", font=f_al)
d.text((M - box2[0], ia_bottom + 60 - box2[1]), "al Día", font=f_al, fill=CORAL)

# Onda: dos voces que se turnan (coral / ámbar), como una conversación
random.seed(7)
n, gap = 46, 14
bar_w = (W - 2 * M - gap * (n - 1)) / n
cy, max_h = 2250, 700
turns = [(0, 9, CORAL), (9, 17, AMBER), (17, 27, CORAL), (27, 34, AMBER), (34, 41, CORAL), (41, 46, AMBER)]
for start, end, color in turns:
    for i in range(start, end):
        t = (i - start + 0.5) / (end - start)
        env = math.sin(math.pi * t) ** 0.7
        h = max(bar_w, max_h * env * (0.45 + 0.55 * random.random()))
        x = M + i * (bar_w + gap)
        d.rounded_rectangle((x, cy - h / 2, x + bar_w, cy + h / 2), radius=bar_w / 2, fill=color)

# Pie
sub = "NOTICIAS DE IA  ·  5 MINUTOS CADA MAÑANA"
tracking = 8
size = 104
while True:  # ajusta el tamaño para que quepa entre márgenes
    f_sub = ImageFont.truetype(FONT, size, index=DEMI)
    if sum(d.textlength(c, font=f_sub) + tracking for c in sub) - tracking <= W - 2 * M:
        break
    size -= 2
x, y = M, H - M - 70
for ch in sub:
    d.text((x, y), ch, font=f_sub, fill=MUTED)
    x += d.textlength(ch, font=f_sub) + tracking

out = sys.argv[1]
img.save(out, "JPEG", quality=90, optimize=True, progressive=True)
img.resize((300, 300), Image.LANCZOS).save(out.replace(".jpg", "-mini.png"))
print("ok", out)
