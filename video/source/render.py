# ECONARCHIVE EA001 - procedural black & white animatic renderer
import numpy as np, math, random, sys, json, subprocess, os
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops

W, H = 1080, 1920
FPS = 24
DUR = 48.0
N = int(DUR * FPS)
FD = '/usr/share/fonts/opentype/inter/'
B = os.path.dirname(os.path.abspath(__file__))
PREVIEW = '--preview' in sys.argv


def F(name, size):
    return ImageFont.truetype(FD + name, size)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def blur(im, r):
    return im.filter(ImageFilter.GaussianBlur(r)) if r > 0.3 else im


def place(img, mask, icx, icy, cx, cy, s, ang, size=(W, H)):
    """Affine-place img so that its point (icx,icy) lands on (cx,cy), scaled s, rotated ang (deg)."""
    a = math.radians(ang)
    c, sn = math.cos(a), math.sin(a)
    coef = (c / s, sn / s, icx - (c * cx + sn * cy) / s,
            -sn / s, c / s, icy - (-sn * cx + c * cy) / s)
    L = img.transform(size, Image.AFFINE, coef, Image.BICUBIC)
    M = mask.transform(size, Image.AFFINE, coef, Image.BICUBIC)
    return L, M


def comp(base, layer, mask):
    return Image.composite(layer, base, mask)


def radial(cx, cy, r, inner=1.0, outer=0.0, size=(W, H)):
    y, x = np.mgrid[0:size[1], 0:size[0]].astype(np.float32)
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
    v = np.clip(1 - d, 0, 1)
    v = v * v * (3 - 2 * v)
    return outer + (inner - outer) * v


def to_im(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'L')


# ---------------------------------------------------------------- assets
rng = random.Random(7)
np.random.seed(7)


def make_bill(w=2200, h=940):
    im = Image.new('L', (w, h), 196)
    d = ImageDraw.Draw(im)
    # fine engraving background lines
    for y in range(60, h - 60, 7):
        d.line([(60, y), (w - 60, y)], fill=184, width=1)
    # guilloche band along the border
    for k in range(14):
        ph = k * 0.45
        top = [(x, 95 + 28 * math.sin(x / 38 + ph)) for x in range(70, w - 70, 5)]
        bot = [(x, h - 95 + 28 * math.sin(x / 38 + ph)) for x in range(70, w - 70, 5)]
        d.line(top, fill=120, width=2)
        d.line(bot, fill=120, width=2)
    for k in range(10):
        ph = k * 0.5
        lft = [(95 + 28 * math.sin(y / 38 + ph), y) for y in range(70, h - 70, 5)]
        rgt = [(w - 95 + 28 * math.sin(y / 38 + ph), y) for y in range(70, h - 70, 5)]
        d.line(lft, fill=120, width=2)
        d.line(rgt, fill=120, width=2)
    d.rectangle([18, 18, w - 19, h - 19], outline=55, width=12)
    d.rectangle([150, 150, w - 151, h - 151], outline=80, width=4)
    # corner rosettes
    for (cx, cy) in [(300, 290), (w - 300, h - 290)]:
        for r in range(20, 150, 9):
            d.ellipse([cx - r, cy - r * 0.8, cx + r, cy + r * 0.8], outline=110, width=2)
    # central portrait oval with generic engraved figure
    cx, cy = w // 2, h // 2
    for r in range(0, 60, 6):
        d.ellipse([cx - 250 - r, cy - 320 - r, cx + 250 + r, cy + 320 + r], outline=95, width=2)
    d.ellipse([cx - 250, cy - 320, cx + 250, cy + 320], fill=170)
    for y in range(cy - 310, cy + 320, 6):
        d.line([(cx - 245, y), (cx + 245, y)], fill=150, width=2)
    d.ellipse([cx - 105, cy - 210, cx + 105, cy + 60], fill=88)
    d.polygon([(cx - 240, cy + 320), (cx - 200, cy + 130), (cx - 60, cy + 70), (cx + 60, cy + 70),
               (cx + 200, cy + 130), (cx + 240, cy + 320)], fill=70)
    for y in range(cy - 210, cy + 320, 5):
        d.line([(cx - 240, y), (cx + 240, y)], fill=60, width=1)
    # typography
    big = F('Inter-Black.otf', 430)
    d.text((w - 560, h // 2), "50", font=big, fill=40, anchor='mm')
    sm = F('Inter-Black.otf', 150)
    d.text((300, 290), "50", font=sm, fill=45, anchor='mm')
    d.text((w - 300, h - 290), "50", font=sm, fill=45, anchor='mm')
    serif = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf', 64)
    d.text((w // 2, 205), "THE UNITED STATES OF AMERICA", font=serif, fill=50, anchor='mm')
    d.text((w // 2, h - 205), "FIFTY DOLLARS", font=serif, fill=50, anchor='mm')
    a = np.asarray(im).astype(np.float32) + np.random.randn(h, w) * 7
    im = blur(to_im(a), 0.7)
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], 14, fill=255)
    return im, mask


BILL, BILL_M = make_bill()


def bokeh(seed, n=70, size=(W, H), lo=40, hi=170, top_bias=True):
    r = random.Random(seed)
    im = Image.new('L', size, 0)
    d = ImageDraw.Draw(im)
    for _ in range(n):
        x = r.uniform(-100, size[0] + 100)
        y = r.uniform(-100, size[1] * (0.6 if top_bias else 1.0))
        rad = r.uniform(25, 80)
        d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=r.randint(lo, hi))
    # fluorescent strips
    for i in range(5):
        y = 80 + i * 150
        d.rectangle([150 + i * 40, y, 930 - i * 40, y + 18], fill=230)
    return im


BOKEH1 = bokeh(3)


def head_shoulders(d, cx, cy, s, fill, rim, rim_dx=-7, rim_dy=-6):
    def shapes(ox, oy, col):
        d.ellipse([cx - 95 * s + ox, cy - 130 * s + oy, cx + 95 * s + ox, cy + 115 * s + oy], fill=col)
        d.rectangle([cx - 45 * s + ox, cy + 60 * s + oy, cx + 45 * s + ox, cy + 190 * s + oy], fill=col)
        d.polygon([(cx - 380 * s + ox, cy + 900 * s + oy), (cx - 330 * s + ox, cy + 260 * s + oy),
                   (cx - 120 * s + ox, cy + 160 * s + oy), (cx + 120 * s + ox, cy + 160 * s + oy),
                   (cx + 330 * s + ox, cy + 260 * s + oy), (cx + 380 * s + ox, cy + 900 * s + oy)], fill=col)
    if rim is not None:
        shapes(rim_dx * s, rim_dy * s, rim)
    shapes(0, 0, fill)
    # collar
    d.polygon([(cx - 120 * s, cy + 160 * s), (cx - 30 * s, cy + 330 * s), (cx, cy + 200 * s),
               (cx + 30 * s, cy + 330 * s), (cx + 120 * s, cy + 160 * s)], fill=max(0, fill - 10))


# --- 3D supermarket aisle -------------------------------------------------
PROD = []
_r = random.Random(11)
for side in (-1, 1):
    for lvl in range(4):
        y0 = 0.18 + lvl * 0.5
        z = 0.0
        while z < 44:
            wz = _r.uniform(0.18, 0.5)
            hh = _r.uniform(0.22, 0.42)
            PROD.append((side, z, z + wz - 0.02, y0, y0 + hh, _r.randint(70, 215)))
            z += wz


def aisle(cz, cx=0.0, horizon=900, f=950.0, memory=False):
    im = Image.new('L', (W, H), 20)
    d = ImageDraw.Draw(im)
    camy = 1.6

    def P(x, y, z):
        zz = max(z - cz, 0.25)
        return (W / 2 + f * (x - cx) / zz, horizon - f * (y - camy) / zz)

    def fog(col, z):
        k = min(1.0, max(0.0, (z - cz) / 42.0)) ** 0.8
        return int(col * (1 - k) + 55 * k)

    zfar = cz + 42
    # floor strips
    zs = np.linspace(cz + 0.3, zfar, 60)
    for z0, z1 in zip(zs[:-1], zs[1:]):
        col = fog(120, z0)
        d.polygon([P(-1.25, 0, z0), P(1.25, 0, z0), P(1.25, 0, z1), P(-1.25, 0, z1)], fill=col)
    # ceiling
    for z0, z1 in zip(zs[:-1], zs[1:]):
        d.polygon([P(-1.25, 3.1, z0), P(1.25, 3.1, z0), P(1.25, 3.1, z1), P(-1.25, 3.1, z1)], fill=fog(28, z0))
    # back wall
    d.polygon([P(-1.25, 0, zfar), P(1.25, 0, zfar), P(1.25, 3.1, zfar), P(-1.25, 3.1, zfar)], fill=70)
    # shelf back panels + wall above shelves
    for side in (-1, 1):
        x = 1.25 * side
        for z0, z1 in zip(zs[:-1], zs[1:]):
            d.polygon([P(x, 0, z0), P(x, 2.25, z0), P(x, 2.25, z1), P(x, 0, z1)], fill=fog(38, z0))
            d.polygon([P(x, 2.25, z0), P(x, 3.1, z0), P(x, 3.1, z1), P(x, 2.25, z1)], fill=fog(22, z0))
    # products
    for (side, z0, z1, y0, y1, col) in PROD:
        if z1 < cz + 0.3 or z0 > zfar:
            continue
        z0 = max(z0, cz + 0.3)
        x = 1.2 * side
        d.polygon([P(x, y0, z0), P(x, y1, z0), P(x, y1, z1), P(x, y0, z1)], fill=fog(col, z0))
    # shelf planks + labels
    for side in (-1, 1):
        x = 1.17 * side
        for lvl in range(5):
            y = 0.12 + lvl * 0.5
            z0 = cz + 0.3
            d.polygon([P(x, y, z0), P(x, y + 0.06, z0), P(x, y + 0.06, zfar), P(x, y, zfar)], fill=150)
            for zl in np.arange(math.ceil(cz) + 0.5, zfar, 1.3):
                d.polygon([P(x, y + 0.005, zl), P(x, y + 0.055, zl), P(x, y + 0.055, zl + 0.12),
                           P(x, y + 0.005, zl + 0.12)], fill=fog(235, zl))
    # lights + reflections
    light = Image.new('L', (W, H), 0)
    ld = ImageDraw.Draw(light)
    refl = Image.new('L', (W, H), 0)
    rd = ImageDraw.Draw(refl)
    zl0 = math.floor(cz / 3) * 3
    for zl in np.arange(zl0, zfar, 3.0):
        if zl + 1.4 < cz + 0.3:
            continue
        a = max(zl, cz + 0.3)
        for lx in (-0.45, 0.45):
            q = [P(lx - 0.07, 3.05, a), P(lx + 0.07, 3.05, a), P(lx + 0.07, 3.05, zl + 1.4), P(lx - 0.07, 3.05, zl + 1.4)]
            ld.polygon(q, fill=255)
            qr = [P(lx - 0.07, -3.05, a), P(lx + 0.07, -3.05, a), P(lx + 0.07, -3.05, zl + 1.4), P(lx - 0.07, -3.05, zl + 1.4)]
            rd.polygon(qr, fill=fog(150, zl))
    glow = blur(light, 26)
    im = ImageChops.add(im, light)
    im = ImageChops.add(im, ImageChops.multiply(glow, Image.new('L', (W, H), 200)))
    refl = refl.resize((W, H // 6)).resize((W, H)) if False else blur(refl, 7)
    im = ImageChops.add(im, refl)
    return im


def walker(d, cx, by, s, phase, fill=14, rim=95):
    """Man seen from behind, walking. by = y of the shoulders line."""
    sw = math.sin(phase)
    bob = abs(math.cos(phase)) * 10 * s
    by = by - bob
    # legs
    for k, sg in ((0, 1), (1, -1)):
        lx = cx + (-70 if k == 0 else 70) * s
        off = sg * sw * 60 * s
        d.polygon([(lx - 55 * s, by + 900 * s), (lx + 55 * s, by + 900 * s),
                   (lx + 45 * s + off, by + 1500 * s), (lx - 45 * s + off, by + 1500 * s)], fill=fill + 4)
    # coat (rim then body)
    for (ox, col) in ((-6, rim), (0, fill)):
        d.polygon([(cx - 250 * s + ox, by + 40 * s - 4), (cx + 250 * s + ox, by + 40 * s - 4),
                   (cx + 300 * s + ox + sw * 12 * s, by + 1000 * s), (cx - 300 * s + ox + sw * 12 * s, by + 1000 * s)], fill=col)
        d.ellipse([cx - 255 * s + ox, by - 10 * s - 5, cx - 120 * s + ox, by + 120 * s], fill=col)
        d.ellipse([cx + 120 * s + ox, by - 10 * s - 5, cx + 255 * s + ox, by + 120 * s], fill=col)
        d.rectangle([cx - 140 * s + ox, by - 30 * s - 4, cx + 140 * s + ox, by + 80 * s], fill=col)
        # arms
        d.polygon([(cx - 250 * s + ox, by + 60 * s), (cx - 300 * s + ox - sw * 25 * s, by + 700 * s),
                   (cx - 220 * s + ox - sw * 25 * s, by + 700 * s), (cx - 180 * s + ox, by + 120 * s)], fill=col)
        d.polygon([(cx + 250 * s + ox, by + 60 * s), (cx + 300 * s + ox + sw * 25 * s, by + 700 * s),
                   (cx + 220 * s + ox + sw * 25 * s, by + 700 * s), (cx + 180 * s + ox, by + 120 * s)], fill=col)
        # neck + head
        d.rectangle([cx - 50 * s + ox, by - 110 * s, cx + 50 * s + ox, by], fill=col)
        d.ellipse([cx - 95 * s + ox, by - 330 * s - 4, cx + 95 * s + ox, by - 80 * s], fill=col)
    # hair texture (salt & pepper) on the back of the head
    rr = random.Random(5)
    for _ in range(0):
        a = rr.uniform(0, math.pi)
        rad = rr.uniform(0.2, 0.95)
        hx = cx + math.cos(a) * 85 * s * rad
        hy = by - 300 * s + (1 - math.sin(a)) * 40 * s + rr.uniform(0, 120) * s
        d.line([(hx, hy), (hx + rr.uniform(-4, 4), hy + 10 * s)], fill=rr.randint(40, 110), width=2)
    # collar lines
    d.line([(cx - 140 * s, by + 20 * s), (cx, by + 90 * s), (cx + 140 * s, by + 20 * s)], fill=45, width=max(2, int(5 * s)))


# --- items & basket for close-ups ----------------------------------------
def item_sprite(kind):
    if kind == 'bread':
        w, h = 360, 210
        im = Image.new('L', (w, h), 0); m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], 90, fill=255)
        d = ImageDraw.Draw(im); d.rectangle([0, 0, w, h], fill=168)
        for i in range(4):
            x = 70 + i * 70
            d.line([(x, 40), (x + 40, 120)], fill=110, width=10)
        d.rectangle([0, 0, w, 50], fill=200)
    elif kind == 'milk':
        w, h = 200, 360
        im = Image.new('L', (w, h), 228); m = Image.new('L', (w, h), 0)
        md = ImageDraw.Draw(m); md.polygon([(0, 70), (100, 0), (200, 70), (200, 360), (0, 360)], fill=255)
        d = ImageDraw.Draw(im); d.rectangle([0, 160, w, 250], fill=120); d.rectangle([0, 70, 100, 360], fill=205)
    elif kind == 'coffee':
        w, h = 230, 350
        im = Image.new('L', (w, h), 58); m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], 14, fill=255)
        d = ImageDraw.Draw(im); d.rectangle([0, 0, w, 55], fill=95); d.rectangle([40, 140, 190, 250], fill=150)
        d.ellipse([90, 165, 140, 225], fill=58)
    elif kind == 'apple':
        w, h = 150, 150
        im = Image.new('L', (w, h), 118); m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).ellipse([0, 0, w - 1, h - 1], fill=255)
        d = ImageDraw.Draw(im); d.ellipse([30, 22, 70, 55], fill=200)
    elif kind == 'bottle':
        w, h = 120, 430
        im = Image.new('L', (w, h), 42); m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).polygon([(42, 0), (78, 0), (78, 110), (120, 170), (120, 430), (0, 430), (0, 170), (42, 110)], fill=255)
        d = ImageDraw.Draw(im); d.rectangle([0, 230, w, 330], fill=205); d.rectangle([18, 175, 34, 420], fill=110)
    elif kind == 'cereal':
        w, h = 260, 380
        im = Image.new('L', (w, h), 150); m = Image.new('L', (w, h), 255)
        d = ImageDraw.Draw(im); d.rectangle([0, 0, w, 60], fill=60); d.ellipse([50, 140, 210, 300], fill=215)
    else:  # can
        w, h = 160, 210
        im = Image.new('L', (w, h), 182); m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], 16, fill=255)
        d = ImageDraw.Draw(im)
        for y in (20, 190): d.line([(0, y), (w, y)], fill=110, width=6)
        d.rectangle([0, 70, w, 140], fill=90); d.rectangle([20, 0, 45, h], fill=225)
    return im, m


SPR = {k: item_sprite(k) for k in ['bread', 'milk', 'coffee', 'apple', 'bottle', 'cereal', 'can']}
# basket geometry (frame coords): rim y=1040, bottom y=1600, x 170..910
BX0, BX1, BRIM, BBOT = 150, 930, 1040, 1620
FULL = [('cereal', 260, 1200, -6), ('bottle', 470, 1180, 3), ('milk', 760, 1180, 5), ('coffee', 390, 1150, 8),
        ('bread', 600, 1110, -14), ('can', 690, 1130, -4), ('apple', 300, 1100, 0), ('apple', 840, 1090, 0), ('can', 520, 1120, 6)]
FEW = [('bread', 430, 1190, -10), ('milk', 690, 1250, 4)]


def basket_back(d, ox, oy):
    d.polygon([(BX0 + 40 + ox, BRIM - 60 + oy), (BX1 - 40 + ox, BRIM - 60 + oy), (BX1 + ox, BRIM + oy), (BX0 + ox, BRIM + oy)], fill=70)


def basket_front(im, ox, oy):
    d = ImageDraw.Draw(im)
    poly = [(BX0 + ox, BRIM + oy), (BX1 + ox, BRIM + oy), (BX1 - 70 + ox, BBOT + oy), (BX0 + 70 + ox, BBOT + oy)]
    d.polygon(poly, fill=118)
    for row in range(6):
        y = BRIM + 90 + row * 85 + oy
        inset = 70 * (y - oy - BRIM) / (BBOT - BRIM)
        x = BX0 + inset + 50 + ox
        while x < BX1 - inset - 90 + ox:
            d.rounded_rectangle([x, y, x + 48, y + 46], 12, fill=62)
            x += 78
    d.rounded_rectangle([BX0 - 18 + ox, BRIM - 22 + oy, BX1 + 18 + ox, BRIM + 40 + oy], 18, fill=150)
    d.line([(BX0 + ox, BRIM + oy - 22), (BX1 + ox, BRIM + oy - 22)], fill=205, width=5)
    # front handle folded down along the basket wall, fixed at two pivots on the rim
    hp = [(BX0 + 95 + ox, BRIM + 14 + oy), (BX0 + 118 + ox, BRIM + 74 + oy), (BX1 - 118 + ox, BRIM + 74 + oy), (BX1 - 95 + ox, BRIM + 14 + oy)]
    d.line(hp, fill=26, width=22, joint='curve')
    d.line([(x, y - 7) for (x, y) in hp[1:3]], fill=78, width=3)
    for (px, py) in (hp[0], hp[3]):
        d.ellipse([px - 17, py - 17, px + 17, py + 17], fill=58)
        d.ellipse([px - 6, py - 6, px + 6, py + 6], fill=150)


def draw_item(im, kind, cx, by, ang, s=1.0):
    spr, m = SPR[kind]
    w, h = spr.size
    L, M = place(spr, m, w / 2, h, cx, by, s, ang)
    return Image.composite(L, im, M)


AISLE_BG = blur(aisle(4.0), 16)
AISLE_BG_SOFT = blur(aisle(4.0), 30)


def basket_frame(t, items_state, ox=0, oy=0, bg_shift=0):
    bg = AISLE_BG.transform((W, H), Image.AFFINE, (1 / 1.2, 0, 540 - 540 / 1.2 + bg_shift * 0.8, 0, 1 / 1.2, 960 - 960 / 1.2), Image.BILINEAR)
    im = bg.copy()
    # darken lower half for floor & pool light on basket
    lm = radial(540, 1150, 1100, 1.0, 0.35)
    im = to_im(np.asarray(im, np.float32) * lm)
    d = ImageDraw.Draw(im)
    basket_back(d, ox, oy)
    for (kind, cx, by, ang) in items_state:
        im = draw_item(im, kind, cx + ox, by + oy, ang)
    basket_front(im, ox, oy)
    return im


# ---------------------------------------------------------------- scenes
def sc1(t, D):  # the bill, macro
    p = t / D
    rf = ease((p - 0.62) / 0.3)
    bg = blur(BOKEH1, lerp(22, 5, rf))
    # face silhouette behind, comes into focus
    face = Image.new('L', (W, H), 0)
    fm = Image.new('L', (W, H), 0)
    head_shoulders(ImageDraw.Draw(face), 600, 520, 1.6, 30, 150)
    head_shoulders(ImageDraw.Draw(fm), 600, 520, 1.6, 255, 255)
    face = blur(face, lerp(26, 6, rf)); fm = blur(fm, lerp(26, 6, rf))
    bg = Image.composite(face, bg, fm)
    bg = to_im(np.asarray(bg, np.float32) * 0.55)
    s = lerp(0.98, 1.12, ease(p))
    L, M = place(BILL, BILL_M, 1640, 470, 640 + 30 * math.sin(t * 0.7), 1240 - 40 * p, s, -12 + 2 * p)
    light = radial(520, 1000, 1300, 1.15, 0.12)
    L = to_im(np.asarray(L, np.float32) * light)
    L = blur(L, lerp(0, 9, rf)); M = blur(M, lerp(0, 9, rf))
    return comp(bg, L, M)


def sc2(t, D):  # entrance: tracking behind the man
    p = t / D
    door = ease(t / 1.0)
    cz = lerp(-1.5, 3.2, ease(p * 0.9 + 0.05))
    im = aisle(cz, cx=lerp(0.25, -0.05, p))
    d = ImageDraw.Draw(im)
    if t < 1.3:  # sliding glass doors opening
        gap = door * 560
        for sgn in (-1, 1):
            x0 = 540 + sgn * 6 + sgn * gap
            rect = [min(x0, x0 + sgn * 560), 250, max(x0, x0 + sgn * 560), 1700]
            ov = Image.new('L', (W, H), 0)
            ImageDraw.Draw(ov).rectangle(rect, fill=255)
            glass = ImageChops.add(im, Image.new('L', (W, H), 45))
            im = Image.composite(glass, im, to_im(np.asarray(ov, np.float32) * 0.55))
            d = ImageDraw.Draw(im)
            d.rectangle(rect, outline=200, width=8)
        d = ImageDraw.Draw(im)
    walker(d, 600 + 10 * math.sin(t * 1.2), 980, 0.95, t * 2 * math.pi / 1.1)
    return im


def sc3(t, D):  # memory: full basket
    p = t / D
    n = len(FULL)
    st = []
    for i, it in enumerate(FULL):
        t0 = 0.4 + i * 0.68
        k = (t - t0) / 1.1
        if k <= 0:
            continue
        k = ease(k)
        kind, cx, by, ang = it
        st.append((kind, cx, lerp(-500, by, k), ang * k))
    ox = lerp(70, -40, ease(p))
    oy = lerp(0, -110, ease((p - 0.6) / 0.4))
    return basket_frame(t, st, ox=ox, oy=oy, bg_shift=lerp(-60, 80, p))


def sc4(t, D):  # present: near-empty basket, label, coffee put back
    if t < 3.3:
        p = t / 3.3
        return basket_frame(t, FEW, ox=-40 + 15 * p, oy=-110 - 30 * p, bg_shift=80 + 20 * p)
    tt = t - 3.3
    DD = D - 3.3
    p = tt / DD
    rf = ease((p - 0.15) / 0.3)
    back = ease((p - 0.55) / 0.4)
    s = lerp(1.0, 1.08, p)
    im = AISLE_BG_SOFT.copy()
    im = to_im(np.asarray(im, np.float32) * 0.6)
    # shelf edge plank + products behind
    lay = Image.new('L', (W, H), 0)
    ld = ImageDraw.Draw(lay)
    for i in range(6):
        ld.rectangle([-40 + i * 200, 420, 140 + i * 200, 880], fill=[95, 160, 120, 200, 80, 140][i])
    ld.rectangle([0, 880, W, 1000], fill=165)
    ld.rectangle([0, 880, W, 892], fill=225)
    ld.rectangle([560, 905, 900, 990], fill=242)
    num = F('Inter-Black.otf', 70)
    ld.text((730, 948), "$ 0.00", font=num, fill=20, anchor='mm')  # blurred to illegibility below
    lab = Image.new('L', (W, H), 0)
    ImageDraw.Draw(lab).rectangle([560, 905, 900, 990], fill=255)
    lay2 = blur(lay, lerp(3, 14, rf))
    lay2 = Image.composite(blur(lay, 11 + 5 * rf), lay2, lab)  # digits never readable
    m = Image.new('L', (W, H), 0)
    ImageDraw.Draw(m).rectangle([-60, 400, W + 60, 1010], fill=255)
    im = Image.composite(lay2, im, blur(m, 4))
    # coffee bag in the foreground, turned over, then lifted back to the shelf
    spr, sm = SPR['coffee']
    flip = abs(math.cos(min(1.0, p / 0.5) * math.pi))
    sw = max(0.08, flip)
    spr2 = spr.resize((max(4, int(spr.width * sw)), spr.height))
    sm2 = sm.resize(spr2.size)
    cx = lerp(330, 760, back)
    by = lerp(1700, 860, back)
    sc = lerp(2.3, 1.0, back)
    L, M = place(spr2, sm2, spr2.width / 2, spr2.height, cx, by, sc, lerp(-8, 0, back))
    L = to_im(np.asarray(L, np.float32) * 0.9)
    L = blur(L, lerp(12, 0, rf) * (1 - back) + 4 * back)
    M = blur(M, lerp(12, 0, rf) * (1 - back) + 4 * back)
    im = Image.composite(L, im, M)
    z = s
    return im.transform((W, H), Image.AFFINE, (1 / z, 0, 540 - 540 / z, 0, 1 / z, 960 - 960 / z), Image.BICUBIC)


def sc5(t, D):  # checkout
    if t < 2.6:  # overhead conveyor
        im = Image.new('L', (W, H), 14)
        d = ImageDraw.Draw(im)
        d.rectangle([150, 0, 930, H], fill=34)
        off = (t * 120) % 70
        for y in np.arange(-70 + off, H, 70):
            d.line([(150, y), (930, y)], fill=50, width=6)
        d.rectangle([110, 0, 150, H], fill=125); d.rectangle([930, 0, 970, H], fill=125)
        for (kind, x, y, a) in (('bread', 420, 1450, 80), ('milk', 690, 1100, -6), ('can', 430, 800, 10)):
            im = draw_item(im, kind, x, y - t * 120, a)
        pool = radial(540, 1000, 1000, 1.25, 0.15)
        return to_im(np.asarray(im, np.float32) * pool)
    tt = t - 2.6
    p = tt / (D - 2.6)
    im = Image.new('L', (W, H), 10)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 900), (W, 760), (W, H), (0, H)], fill=92)
    for i in range(14):
        d.line([(0, 940 + i * 70), (W, 800 + i * 70 + i * 8)], fill=86, width=2)
    pool = radial(540 + 40 * p, 1250, 900, 1.3, 0.12)
    im = to_im(np.asarray(im, np.float32) * pool)
    k = ease(tt / 1.0)
    L, M = place(BILL, BILL_M, 1100, 470, lerp(1400, 560, k), lerp(1800, 1300, k), 0.42, lerp(-30, -8, k))
    L = to_im(np.asarray(L, np.float32) * radial(560, 1250, 800, 1.2, 0.3))
    im = Image.composite(L, im, M)
    if tt > 1.4:  # bill taken away, coins land
        out = ease((tt - 1.4) / 0.5)
        L, M = place(BILL, BILL_M, 1100, 470, lerp(560, 500, out), lerp(1300, 700, out), 0.42, -8)
        im = to_im(np.asarray(im, np.float32))
        base = Image.new('L', (W, H), 10)
        bd = ImageDraw.Draw(base)
        bd.polygon([(0, 900), (W, 760), (W, H), (0, H)], fill=92)
        for i in range(14):
            bd.line([(0, 940 + i * 70), (W, 800 + i * 70 + i * 8)], fill=86, width=2)
        base = to_im(np.asarray(base, np.float32) * pool)
        M2 = to_im(np.asarray(M, np.float32) * (1 - out))
        im = Image.composite(Image.composite(L, base, M), base, M2) if out < 1 else base
        d = ImageDraw.Draw(im)
        for j, (cx, cy) in enumerate(((470, 1320), (590, 1350), (530, 1270))):
            kk = ease((tt - 1.7 - j * 0.15) / 0.25)
            if kk <= 0: continue
            r = 46
            yy = lerp(cy - 300, cy, kk)
            d.ellipse([cx - r, yy - r * 0.8, cx + r, yy + r * 0.8], fill=150)
            d.ellipse([cx - r + 8, yy - r * 0.8 + 6, cx + r - 8, yy + r * 0.8 - 6], outline=205, width=4)
            d.ellipse([cx - 16, yy - 22, cx + 4, yy - 10], fill=235)
    return im


def sc6(t, D):  # realization: bill foreground, face background, rack focus
    p = t / D
    rf = ease((p - 0.25) / 0.3)
    im = Image.new('L', (W, H), 8)
    # window light rays from the left
    rays = Image.new('L', (W, H), 0)
    rd = ImageDraw.Draw(rays)
    for i in range(4):
        rd.polygon([(0, 200 + i * 230), (0, 330 + i * 230), (W, 640 + i * 260), (W, 520 + i * 260)], fill=40)
    im = ImageChops.add(im, blur(rays, 40))
    face = Image.new('L', (W, H), 0)
    fd = ImageDraw.Draw(face)
    head_shoulders(fd, 560, 560, 1.75, 22, 175, rim_dx=-9, rim_dy=-3)
    # key light on the left cheek (Rembrandt-ish wedge)
    km = Image.new('L', (W, H), 0)
    ImageDraw.Draw(km).ellipse([560 - 170, 560 - 230, 560 + 10, 560 + 200], fill=255)
    hm = Image.new('L', (W, H), 0)
    head_shoulders(ImageDraw.Draw(hm), 560, 560, 1.75, 255, 255, rim_dx=-11, rim_dy=-3)
    km = ImageChops.multiply(blur(km, 40), hm)
    face = Image.composite(ImageChops.add(face, Image.new('L', (W, H), 38)), face, km)
    # beard texture
    rr = random.Random(9)
    fd = ImageDraw.Draw(face)
    for _ in range(260):
        bx = 560 + rr.uniform(-140, 140); by = 560 + rr.uniform(60, 190)
        if ((bx - 560) / 150) ** 2 + ((by - 560 - 40) / 170) ** 2 < 1:
            fd.point((bx, by), fill=rr.randint(70, 140))
    fmask = Image.new('L', (W, H), 0)
    head_shoulders(ImageDraw.Draw(fmask), 560, 560, 1.75, 255, 255, rim_dx=-11, rim_dy=-3)
    fb = lerp(18, 1.5, rf)
    im = Image.composite(blur(face, fb), im, blur(fmask, fb))
    s = lerp(0.62, 0.66, p)
    L, M = place(BILL, BILL_M, 1300, 470, 560 + 20 * math.sin(t * 0.9), 1530 - 15 * p, s, -7 + 3 * p)
    L = to_im(np.asarray(L, np.float32) * radial(250, 1250, 1100, 1.15, 0.25))
    bb = lerp(0, 12, rf)
    im = Image.composite(blur(L, bb), im, blur(M, bb))
    z = lerp(1.0, 1.07, p)
    return im.transform((W, H), Image.AFFINE, (1 / z, 0, 540 - 540 / z, 0, 1 / z, 900 - 900 / z), Image.BICUBIC)


def parking_base():
    im = Image.new('L', (W * 2 // 1, H), 0)
    w2 = im.width
    a = np.zeros((H, w2), np.float32)
    yy = np.arange(H, dtype=np.float32)[:, None]
    a[:] = np.where(yy < 1000, 205 - yy * 0.06, 0)
    im = to_im(a)
    d = ImageDraw.Draw(im)
    # building
    d.rectangle([0, 760, w2, 1010], fill=48)
    d.rectangle([0, 740, w2, 770], fill=70)
    for x in range(40, w2, 230):
        d.rectangle([x, 850, x + 180, 990], fill=232)
        d.line([(x + 90, 850), (x + 90, 990)], fill=120, width=4)
    d.rectangle([w2 // 2 - 120, 860, w2 // 2 + 120, 1010], fill=246)
    # asphalt
    yy = np.arange(1010, H)
    for y in yy:
        d.line([(0, y), (w2, y)], fill=int(lerp(74, 34, (y - 1010) / (H - 1010))))
    # reflections of the windows on wet asphalt
    top = im.crop((0, 840, w2, 1010)).transpose(Image.FLIP_TOP_BOTTOM)
    top = top.resize((w2, 420))
    rf = blur(top, 9)
    rfa = np.asarray(rf, np.float32) * np.linspace(0.55, 0.0, 420)[:, None]
    base = np.asarray(im, np.float32)
    base[1010:1430] = np.clip(base[1010:1430] + rfa * 0.75, 0, 255)
    im = to_im(base)
    d = ImageDraw.Draw(im)
    vx = w2 // 2
    for i in range(-6, 7):
        d.line([(vx + i * 60, 1012), (vx + i * 520, H)], fill=150, width=6)
    rr = random.Random(4)
    for _ in range(9):
        x = rr.uniform(0, w2); y = rr.uniform(1150, 1850); rw = rr.uniform(120, 300)
        d.ellipse([x - rw, y - rw * 0.12, x + rw, y + rw * 0.12], fill=rr.randint(120, 170))
    return blur(im, 1.0)


PARK = parking_base()


def sc7(t, D):
    p = t / D
    z = lerp(1.22, 1.0, ease(p))
    cx = PARK.width / 2
    im = PARK.transform((W, H), Image.AFFINE, (1 / z, 0, cx - 540 / z, 0, 1 / z, 960 - 960 / z + 60 * (1 - p)), Image.BICUBIC)
    d = ImageDraw.Draw(im)
    s = lerp(0.42, 0.33, p) / z * 1.0
    fx = 560 + 30 * p
    fy = lerp(1180, 1080, p)
    walker(d, fx, fy, s, t * 2 * math.pi / 1.1, fill=12, rim=60)
    # small light bag in the right hand
    d.rectangle([fx + 95 * s, fy + 640 * s, fx + 175 * s, fy + 760 * s], fill=180)
    # drizzle
    rr = random.Random(int(t * FPS))
    for _ in range(90):
        x = rr.uniform(0, W); y = rr.uniform(0, H); l = rr.uniform(20, 45)
        d.line([(x, y), (x - 6, y + l)], fill=rr.randint(150, 210), width=1)
    return im


def sc8(t, D):
    im = Image.new('L', (W, H), 8)
    d = ImageDraw.Draw(im)
    fb = F('Inter-Black.otf', 78)
    fl = F('Inter-Light.otf', 44)
    fz = F('Inter-ExtraBold.otf', 96)
    z = 1 + 0.02 * t / D

    def text_line(txt, y, col, font, start, end=None, track=0):
        if t < start: return
        a = ease((t - start) / 0.33)
        if end is not None and t > end - 0.33:
            a *= ease((end - t) / 0.33)
        if a <= 0: return
        yy = y + (1 - a) * 12
        if track:
            ws = [font.getlength(c) for c in txt]
            tw = sum(ws) + track * (len(txt) - 1)
            x = 540 - tw / 2
            for c, wv in zip(txt, ws):
                d.text((x, yy), c, font=font, fill=int(8 + (col - 8) * a), anchor='lm')
                x += wv + track
        else:
            d.text((540, yy), txt, font=font, fill=int(8 + (col - 8) * a), anchor='mm')
    # line 1 dims to 40% once line 2 arrives
    l1col = 255 if t < 2.4 else int(lerp(255, 110, ease((t - 2.4) / 0.4)))
    text_line("YOUR MONEY", 820 - (40 if t > 2.4 else 0) * ease((t - 2.4) / 0.4), l1col, fb, 0.45, 4.15)
    text_line("DIDN'T DISAPPEAR.", 920 - (40 if t > 2.4 else 0) * ease((t - 2.4) / 0.4), l1col, fb, 0.45, 4.15)
    text_line("IT LOST ITS", 1010, 255, fb, 2.4, 4.15)
    text_line("PURCHASING POWER.", 1110, 255, fb, 2.4, 4.15)
    text_line("ECONARCHIVE", 920, 255, fz, 4.3, None, track=22)
    text_line("THE ECONOMY, DECODED.", 1030, 150, fl, 4.6, None, track=8)
    return im.transform((W, H), Image.AFFINE, (1 / z, 0, 540 - 540 / z, 0, 1 / z, 960 - 960 / z), Image.BICUBIC)


# ===================== v2: motivated atmosphere & weather =====================
def rain_streaks(t, n, seed, size=(W, H), ang=7, lmin=40, lmax=90, vmin=1400, vmax=2200, cmin=120, cmax=220, width=2):
    r = random.Random(seed)
    im = Image.new('L', size, 0); d = ImageDraw.Draw(im)
    ta = math.tan(math.radians(ang))
    for _ in range(n):
        x0 = r.uniform(-200, size[0] + 300); y0 = r.uniform(0, size[1] + 300); v = r.uniform(vmin, vmax)
        l = r.uniform(lmin, lmax); c = r.randint(cmin, cmax)
        y = (y0 + v * t) % (size[1] + 300) - 150
        x = x0 - ta * y
        d.line([(x, y), (x + ta * l, y - l)], fill=c, width=width)
    return im


def glass_water(t, seed, n_riv=14, n_drop=260, size=(W, H), bright=230):
    """Static beads + rivulets running down a pane of glass."""
    r = random.Random(seed)
    im = Image.new('L', size, 0); d = ImageDraw.Draw(im)
    for _ in range(n_drop):
        x = r.uniform(0, size[0]); y = r.uniform(0, size[1]); rad = r.choice([3, 4, 5, 6, 8, 10])
        d.ellipse([x - rad, y - rad * 1.15, x + rad, y + rad * 1.15], fill=55)
        d.ellipse([x - rad * 0.65, y - rad * 0.75, x - rad * 0.1, y - rad * 0.2], fill=bright)
    for i in range(n_riv):
        x0 = r.uniform(0, size[0]); v = r.uniform(110, 300); start = r.uniform(0, 8)
        Lr = size[1] + 400
        head = ((t + start) * v) % Lr - 200
        w0 = r.uniform(0, 6.28)
        wx = lambda yy: x0 + 7 * math.sin(yy / 70 + w0) + 3 * math.sin(yy / 23 + w0 * 2)
        pts = [(wx(yy), yy) for yy in np.arange(max(-200, head - 900), head, 8)]
        if len(pts) > 1:
            d.line(pts, fill=95, width=4)
        hx = wx(head)
        d.ellipse([hx - 9, head - 12, hx + 9, head + 10], fill=80)
        d.ellipse([hx - 5, head - 8, hx, head - 2], fill=bright)
    return im


def sunbeams(t):
    beam = Image.new('L', (W, H), 0); d = ImageDraw.Draw(beam)
    for i, (x0, w, c) in enumerate([(700, 160, 75), (980, 110, 60), (1250, 210, 65), (450, 90, 45)]):
        sh = 5 * t
        d.polygon([(x0 + sh, -50), (x0 + w + sh, -50), (x0 + w - 900 + sh, H + 50), (x0 - 900 + sh, H + 50)], fill=c)
    beam = blur(beam, 45)
    dust = Image.new('L', (W, H), 0); dd = ImageDraw.Draw(dust)
    r = random.Random(21)
    for _ in range(260):
        x = r.uniform(0, W); y = r.uniform(0, H); sp = r.uniform(8, 25); ph = r.uniform(0, 6.28)
        xx = x + 20 * math.sin(t * 0.4 + ph) + t * sp * 0.4
        yy = y - t * sp + 10 * math.sin(t * 0.7 + ph * 2)
        rad = r.choice([1.5, 2, 2.5, 3.5])
        dd.ellipse([xx - rad, yy - rad, xx + rad, yy + rad], fill=r.randint(150, 255))
    dust = blur(dust, 0.8)
    b = np.asarray(beam, np.float32)
    du = np.asarray(dust, np.float32) * np.clip(b / 45.0, 0, 1)  # dust only visible inside the beams
    return to_im(b + du)


def breath(t0, t, cx, cy):
    k = t - t0
    if k < 0 or k > 2.2:
        return None
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
    r = random.Random(3)
    a = math.sin(min(1, k / 0.4) * math.pi / 2) * max(0, 1 - (k - 0.6) / 1.6)
    for j in range(9):
        ox = 110 * k * (j / 9 + 0.4) + r.uniform(-20, 20); oy = -70 * k * (j / 9) + r.uniform(-15, 15)
        rad = 30 + 90 * k * (0.5 + j / 9)
        d.ellipse([cx + ox - rad, cy + oy - rad * 0.6, cx + ox + rad, cy + oy + rad * 0.6], fill=int(85 * a))
    return blur(im, 28)


BILL_WET = BILL.copy()
_d = ImageDraw.Draw(BILL_WET); _r = random.Random(17)
for _ in range(60):
    x = _r.uniform(80, 2120); y = _r.uniform(60, 880); rad = _r.choice([5, 7, 9, 12, 16])
    _d.ellipse([x - rad, y - rad * 1.1, x + rad, y + rad * 1.1], fill=140)
    _d.ellipse([x - rad * 0.8, y - rad * 0.9, x + rad * 0.6, y + rad * 0.7], fill=212)
    _d.ellipse([x - rad * 0.5, y - rad * 0.7, x - rad * 0.05, y - rad * 0.25], fill=252)


def sc1(t, D):  # bill under the awning, rain behind, breath vapor
    p = t / D
    rf = ease((p - 0.62) / 0.3)
    bg = BOKEH1.copy()
    rain = rain_streaks(t, 170, 5, lmin=90, lmax=170, cmin=90, cmax=170, width=3)
    bg = ImageChops.add(bg, rain)
    bg = blur(bg, lerp(22, 5, rf))
    face = Image.new('L', (W, H), 0); fm = Image.new('L', (W, H), 0)
    head_shoulders(ImageDraw.Draw(face), 600, 520, 1.6, 30, 150)
    head_shoulders(ImageDraw.Draw(fm), 600, 520, 1.6, 255, 255)
    face = blur(face, lerp(26, 6, rf)); fm = blur(fm, lerp(26, 6, rf))
    bg = Image.composite(face, bg, fm)
    br = breath(4.2, t, 690, 650)
    if br is not None:
        bg = ImageChops.add(bg, br)
    bg = to_im(np.asarray(bg, np.float32) * 0.55)
    s = lerp(0.98, 1.12, ease(p))
    L, M = place(BILL_WET, BILL_M, 1640, 470, 640 + 30 * math.sin(t * 0.7), 1240 - 40 * p, s, -12 + 2 * p)
    light = radial(520, 1000, 1300, 1.15, 0.12)
    L = to_im(np.asarray(L, np.float32) * light)
    L = blur(L, lerp(0, 9, rf)); M = blur(M, lerp(0, 9, rf))
    out = comp(bg, L, M)
    k = (t - 2.0) / 0.55  # a single drop falls off the bill edge
    if 0 < k < 1:
        d = ImageDraw.Draw(out); y = 760 + 1200 * k * k; x = 300 - 20 * k
        d.ellipse([x - 9, y - 14, x + 9, y + 11], fill=210)
        d.ellipse([x - 4, y - 9, x + 1, y - 3], fill=255)
    return out


def sc2(t, D):  # entrance: rain-streaked doors, wet coat, extras
    p = t / D
    door = ease(t / 1.0)
    cz = lerp(-1.5, 3.2, ease(p * 0.9 + 0.05))
    im = aisle(cz, cx=lerp(0.25, -0.05, p))
    ex = Image.new('L', (W, H), 0); exm = Image.new('L', (W, H), 0)
    for dd_, col in ((ImageDraw.Draw(ex), 28), (ImageDraw.Draw(exm), 255)):
        gs = 1 + 0.25 * p  # grows gently as the camera dollies toward them
        xa = 470 - 30 * p; ya = 838 + 10 * p
        walker(dd_, xa, ya, 0.085 * gs, 0.0, fill=col, rim=col)
        cx0 = xa + 22 * gs; cy0 = ya + 62 * gs
        dd_.rectangle([cx0, cy0, cx0 + 52 * gs, cy0 + 32 * gs], outline=col, width=3)
        for k in range(1, 4):
            dd_.line([cx0 + k * 13 * gs, cy0, cx0 + k * 13 * gs, cy0 + 32 * gs], fill=col, width=1)
        dd_.line([cx0, cy0, cx0 - 12 * gs, cy0 - 8 * gs], fill=col, width=3)
        for wx in (cx0 + 3 * gs, cx0 + 45 * gs):
            dd_.ellipse([wx, cy0 + 34 * gs, wx + 6 * gs, cy0 + 40 * gs], fill=col)
        walker(dd_, 650 + 25 * p, 852 + 8 * p, 0.066 * gs, 0.0, fill=col, rim=col)
    im = Image.composite(blur(ex, 1.6), im, blur(exm, 1.6))
    d = ImageDraw.Draw(im)
    if t < 1.3:
        gap = door * 560
        for sgn in (-1, 1):
            x0 = 540 + sgn * 6 + sgn * gap
            rect = [min(x0, x0 + sgn * 560), 250, max(x0, x0 + sgn * 560), 1700]
            ov = Image.new('L', (W, H), 0); ImageDraw.Draw(ov).rectangle(rect, fill=255)
            glass = ImageChops.add(im, Image.new('L', (W, H), 45))
            im = Image.composite(glass, im, to_im(np.asarray(ov, np.float32) * 0.62))
            ImageDraw.Draw(im).rectangle(rect, outline=200, width=8)
        d = ImageDraw.Draw(im)
    cx = 600 - 14 * p; by = 980; s = 0.95; ph = t * 2 * math.pi / 1.1
    hands = walker(d, cx, by, s, ph)
    if t > 0.9:  # carries the gray hand basket in his right hand
        hx, hy = hands[1]
        d.arc([hx - 70 * s, hy - 40 * s, hx + 70 * s, hy + 90 * s], 180, 360, fill=25, width=max(2, int(9 * s)))
        d.polygon([(hx - 105 * s, hy + 25 * s), (hx + 105 * s, hy + 25 * s), (hx + 85 * s, hy + 150 * s), (hx - 85 * s, hy + 150 * s)], fill=105)
        for row in range(2):
            for col in range(4):
                x0 = hx - 75 * s + col * 40 * s; y0 = hy + 50 * s + row * 45 * s
                d.rectangle([x0, y0, x0 + 22 * s, y0 + 25 * s], fill=60)
    r = random.Random(8)
    for _ in range(0):  # rain beads on the wet wool shoulders (top light catches only the shoulder line)
        x = cx + r.uniform(-235, 235) * s; y = by - bob + r.uniform(-8, 45) * s
        rad = r.choice([1, 1.5, 2])
        d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=r.randint(70, 150))
    for _ in range(0):  # (hair strands disabled: read as noise at this scale)
        x = cx + r.uniform(-75, 75) * s; y = by - bob - r.uniform(130, 320) * s
        d.line([(x, y), (x + r.uniform(-3, 3), y + 14)], fill=r.randint(55, 105), width=2)
    return im


_sc3_base = sc3


def sc3(t, D):  # memory: low morning sun, volumetric beams, dust
    return ImageChops.add(_sc3_base(t, D), to_im(np.asarray(sunbeams(t), np.float32) * 0.6))


def sc6(t, D):  # realization at the rain-streaked window
    p = t / D
    rf = ease((p - 0.25) / 0.3)
    im = Image.new('L', (W, H), 8)
    winm = Image.new('L', (W, H), 0); ImageDraw.Draw(winm).rectangle([0, 0, 250, H], fill=255)
    win = to_im(np.asarray(winm, np.float32) * 0.24)
    hl = Image.new('L', (W, H), 0); hd = ImageDraw.Draw(hl)
    for (per, off, y) in ((3.2, 0.0, 780), (4.1, 1.7, 850)):
        u = ((t + off) % per) / per
        x = lerp(-300, 1400, u)
        for dx in (0, 120):
            hd.ellipse([x + dx - 40, y - 30, x + dx + 40, y + 30], fill=255)
    hl = blur(hl, 30)
    win = ImageChops.add(win, ImageChops.multiply(hl, winm))
    im = ImageChops.add(im, blur(win, 1.5))
    im = ImageChops.add(im, to_im(np.asarray(hl, np.float32) * 0.22))
    rays = Image.new('L', (W, H), 0); rd = ImageDraw.Draw(rays)
    for i in range(4):
        rd.polygon([(0, 200 + i * 230), (0, 330 + i * 230), (W, 640 + i * 260), (W, 520 + i * 260)], fill=58)
    im = ImageChops.add(im, blur(rays, 40))
    face = Image.new('L', (W, H), 0); fd = ImageDraw.Draw(face)
    head_shoulders(fd, 560, 560, 1.75, 22, 175, rim_dx=-9, rim_dy=-3)
    hm = Image.new('L', (W, H), 0)
    head_shoulders(ImageDraw.Draw(hm), 560, 560, 1.75, 255, 255, rim_dx=-9, rim_dy=-3)
    km = Image.new('L', (W, H), 0)
    ImageDraw.Draw(km).ellipse([560 - 170, 560 - 230, 560 + 10, 560 + 200], fill=255)
    km = ImageChops.multiply(blur(km, 40), hm)
    face = Image.composite(ImageChops.add(face, Image.new('L', (W, H), 48)), face, km)
    rr = random.Random(9); fd = ImageDraw.Draw(face)
    for _ in range(260):
        bx = 560 + rr.uniform(-140, 140); by = 560 + rr.uniform(60, 190)
        if ((bx - 560) / 150) ** 2 + ((by - 600) / 170) ** 2 < 1:
            fd.point((bx, by), fill=rr.randint(70, 140))
    fb = lerp(18, 1.5, rf)
    im = Image.composite(blur(face, fb), im, blur(hm, fb))
    s = lerp(0.62, 0.66, p)
    L, M = place(BILL, BILL_M, 1300, 470, 560 + 20 * math.sin(t * 0.9), 1530 - 15 * p, s, -7 + 3 * p)
    L = to_im(np.asarray(L, np.float32) * radial(250, 1250, 1100, 1.15, 0.25))
    bb = lerp(0, 12, rf)
    im = Image.composite(blur(L, bb), im, blur(M, bb))
    # moving shadows of the rivulets on the window, projected across face and bill
    z = lerp(1.0, 1.07, p)
    return im.transform((W, H), Image.AFFINE, (1 / z, 0, 540 - 540 / z, 0, 1 / z, 900 - 900 / z), Image.BICUBIC)


def sc7(t, D):  # heavy rain: crane up & pull back over the wet lot
    p = t / D
    e = ease(p)
    z = lerp(1.38, 1.0, e)
    cxs = PARK.width / 2
    ty = 960 - 960 / z + 260 * (1 - e)
    x0s = cxs - 540 / z
    im = PARK.transform((W, H), Image.AFFINE, (1 / z, 0, x0s, 0, 1 / z, ty), Image.BICUBIC)
    S = lambda xs, ys: ((xs - x0s) * z, (ys - ty) * z)
    yh = S(0, 1010)[1]
    arr = np.asarray(im, np.float32)
    # headlight sweep across the lot + its streak reflection
    u = t / 3.0
    hx = lerp(-300, 1400, u)
    hl = Image.new('L', (W, H), 0); hd = ImageDraw.Draw(hl)
    for dx in (0, 110):
        hd.ellipse([hx + dx - 18, yh - 30, hx + dx + 18, yh - 6], fill=255)
    hd.rectangle([hx - 10, yh, hx + 130, yh + 520], fill=60)
    arr += np.asarray(blur(hl, 14), np.float32) * 0.9
    arr = arr * 0.92 + 16  # rain haze lifts the blacks
    im = to_im(arr)
    # walker + reflection in the wet asphalt
    feet_src = lerp(1640, 1470, p); ss = (feet_src - 1010) * 0.00053  # size follows the ground-plane perspective
    fxs = cxs + 20; fys = feet_src - 1470 * ss
    fx, fy = S(fxs, fys); s = ss * z
    ph = t * 2 * math.pi / 1.1
    wl = Image.new('L', (W, H), 0); wm = Image.new('L', (W, H), 0)
    hands = walker(ImageDraw.Draw(wl), fx, fy, s, ph, fill=12, rim=70)
    walker(ImageDraw.Draw(wm), fx, fy, s, ph, fill=255, rim=255)
    feet = int(fy + 1470 * s)
    refl = wl.transpose(Image.FLIP_TOP_BOTTOM); rm = wm.transpose(Image.FLIP_TOP_BOTTOM)
    shift = 2 * feet - H
    refl = refl.transform((W, H), Image.AFFINE, (1, 0, 0, 0, 1, -shift)); rm = rm.transform((W, H), Image.AFFINE, (1, 0, 0, 0, 1, -shift))
    im = Image.composite(blur(refl, 4), im, to_im(np.asarray(blur(rm, 4), np.float32) * 0.45))
    shm = Image.new('L', (W, H), 0)
    ImageDraw.Draw(shm).ellipse([fx - 150 * s, feet - 16 * s, fx + 150 * s, feet + 20 * s], fill=200)  # contact shadow
    im = Image.composite(Image.new('L', (W, H), 14), im, blur(shm, max(2, 6 * s)))
    im = Image.composite(wl, im, wm)
    d = ImageDraw.Draw(im)
    hx, hy = hands[1]
    d.line([(hx - 20 * s, hy), (hx - 30 * s, hy + 40 * s)], fill=150, width=max(1, int(3 * s)))
    d.line([(hx + 20 * s, hy), (hx + 30 * s, hy + 40 * s)], fill=150, width=max(1, int(3 * s)))
    d.rectangle([hx - 45 * s, hy + 40 * s, hx + 45 * s, hy + 170 * s], fill=175)
    # footstep splashes
    for k, sg in ((0, -1), (1, 1)):
        loc = (ph / (2 * math.pi) + k * 0.5) % 1.0
        if loc < 0.3:
            rr = random.Random(int(ph / (2 * math.pi)) * 10 + k)
            footx = fx + sg * 70 * s
            for _ in range(10):
                a = rr.uniform(-1.3, 1.3); h = rr.uniform(10, 40) * (loc / 0.3) * s * 3
                d.ellipse([footx + math.sin(a) * h - 2, feet - abs(math.cos(a)) * h - 2, footx + math.sin(a) * h + 2, feet - abs(math.cos(a)) * h + 2], fill=200)
    # rain impact rings and crowns on puddles
    r = random.Random(99)
    for i in range(90):
        per = r.uniform(0.35, 0.8); phs = r.uniform(0, per)
        cyc = int((t + phs) / per); uu = ((t + phs) % per) / per
        q = random.Random(i * 1000 + cyc)
        y = q.uniform(yh + 20, H); x = q.uniform(0, W)
        depth = (y - yh) / max(1, H - yh)
        rad = lerp(2, 28 * (0.3 + depth), uu)
        c = int(lerp(210, 90, uu) * (1 - uu))
        if c > 10:
            d.ellipse([x - rad, y - rad * 0.28, x + rad, y + rad * 0.28], outline=c, width=2 if depth > 0.4 else 1)
        if uu < 0.18:
            for _ in range(4):
                a = q.uniform(-1.2, 1.2); hh = (8 + 20 * depth) * (uu / 0.18)
                d.line([(x, y), (x + math.sin(a) * hh * 0.6, y - hh)], fill=175, width=1)
    # two depths of rain: fine far streaks + heavy near streaks
    far = rain_streaks(t + 39, 380, 71, lmin=25, lmax=50, vmin=1800, vmax=2400, cmin=110, cmax=170, width=1)
    near = blur(rain_streaks(t + 39, 70, 72, lmin=130, lmax=240, vmin=2400, vmax=3000, cmin=150, cmax=225, width=3), 1.6)
    im = ImageChops.add(im, to_im(np.asarray(far, np.float32) * 0.7))
    im = ImageChops.add(im, to_im(np.asarray(near, np.float32) * 0.6))
    return im


_sc8_base = sc8


def sc8(t, D):  # end card over droplets running down black glass
    base = _sc8_base(t, D)
    water = to_im(np.asarray(blur(glass_water(t * 0.5, 88, n_riv=8, n_drop=150, bright=200), 1.2), np.float32) * 0.13)
    return ImageChops.lighter(base, water)


# ===================== v3: detailed figures (no cape look) =====================
def walker(d, cx, by, s, phase, fill=14, rim=95):
    """Thomas from behind: tailored overcoat, separate arms and hands, trousers, shoes, head with ears & hair.
    by = shoulder line. Returns (left_hand, right_hand) screen positions."""
    plain = (fill == rim)
    sw = math.sin(phase)
    by = by - abs(math.cos(phase)) * 2 * s

    def P(x, y, ox=0, oy=0):
        return (cx + x * s + ox, by + y * s + oy)

    c = lambda v: fill if plain else max(0, min(255, v))
    trou, shoe, skin, hair, seam = c(fill + 12), c(fill - 6), c(50), c(fill + 30), c(fill + 13)
    # legs: thigh -> knee -> ankle, opposite phase per leg, plus shoes
    for sg, ls in ((-1, sw), (1, -sw)):
        lx = sg * 62
        off = ls * 55
        kx = lx + off * 0.5
        d.polygon([P(lx - 54, 880), P(lx + 54, 880), P(kx + 46, 1180), P(lx + off + 40, 1430), P(lx + off - 40, 1430), P(kx - 46, 1180)], fill=trou)
        if not plain:
            d.line([P(lx + 6, 960), P(kx + 4, 1180), P(lx + off + 4, 1420)], fill=c(trou + 8), width=max(1, int(3 * s)))
        lift = max(0.0, -ls) * 28
        d.ellipse([*P(lx + off - 50, 1418 - lift), *P(lx + off + 50, 1472 - lift)], fill=shoe)
        if not plain:
            d.arc([*P(lx + off - 46, 1420 - lift), *P(lx + off + 46, 1468 - lift)], 190, 350, fill=c(70), width=max(1, int(3 * s)))

    arm_sw = {-1: -sw * 22, 1: sw * 22}

    def silhouette(ox, oy, col, hand_col):
        # tailored coat: shoulders -> nipped waist -> hem
        d.polygon([P(-118, -20, ox, oy), P(118, -20, ox, oy), P(196, 8, ox, oy), P(214, 62, ox, oy), P(190, 470, ox, oy),
                   P(212, 940, ox, oy), P(-212, 940, ox, oy), P(-190, 470, ox, oy), P(-214, 62, ox, oy), P(-196, 8, ox, oy)], fill=col)
        for sg in (-1, 1):  # sleeves, slightly away from the body, swinging
            a = arm_sw[sg]
            d.polygon([P(sg * 168, 10, ox, oy), P(sg * 222, 40, ox, oy), P(sg * 250 + a, 330, ox, oy), P(sg * 246 + a * 1.9, 640, ox, oy),
                       P(sg * 176 + a * 1.9, 646, ox, oy), P(sg * 184 + a, 330, ox, oy)], fill=col)
            d.ellipse([*P(sg * 211 + a * 2.0 - 25, 632, ox, oy), *P(sg * 211 + a * 2.0 + 25, 728, ox, oy)], fill=hand_col)
        d.polygon([P(-112, -70, ox, oy), P(112, -70, ox, oy), P(128, 12, ox, oy), P(-128, 12, ox, oy)], fill=col)  # turned-up collar
        d.rectangle([*P(-36, -112, ox, oy), *P(36, -62, ox, oy)], fill=hand_col)  # neck
        for sg in (-1, 1):  # ears
            d.ellipse([*P(sg * 80 - 13, -250, ox, oy), *P(sg * 80 + 13, -170, ox, oy)], fill=hand_col)
        d.ellipse([*P(-78, -340, ox, oy), *P(78, -100, ox, oy)], fill=col if plain else hair)  # back of head

    if not plain:
        silhouette(-3 * s, -5 * s, rim, rim)  # top/edge rim from the fluorescent tubes
    silhouette(0, 0, fill, skin)
    hands = (P(-211 + arm_sw[-1] * 2.0, 690), P(211 + arm_sw[1] * 2.0, 690))
    if plain:
        return hands
    # coat construction details
    d.line([P(0, 40), P(0, 700)], fill=seam, width=max(1, int(3 * s)))  # centre back seam
    d.line([P(0, 700), P(0, 940)], fill=c(fill + 30), width=max(1, int(4 * s)))  # vent
    d.line([P(4, 700), P(14, 940)], fill=c(fill + 6), width=max(1, int(2 * s)))
    d.rectangle([*P(-118, 455), *P(118, 492)], fill=c(fill + 9))  # half belt
    for sg in (-1, 1):
        d.ellipse([*P(sg * 100 - 9, 464), *P(sg * 100 + 9, 482)], fill=c(fill + 35))  # belt buttons
        d.line([P(sg * 196, 10), P(sg * 172, 330)], fill=c(fill - 6), width=max(1, int(4 * s)))  # sleeve/body separation
        d.line([P(sg * 150, 120), P(sg * 70, 400)], fill=c(fill + 7), width=max(1, int(3 * s)))  # fabric fold
        d.line([P(sg * 180 + arm_sw[sg] * 1.9, 600), P(sg * 248 + arm_sw[sg] * 1.9, 600)], fill=c(fill + 12), width=max(1, int(3 * s)))  # cuff
    d.line([P(-112, -70), P(112, -70)], fill=c(fill + 40), width=max(1, int(3 * s)))  # collar edge in top light
    # salt-and-pepper hair: graphite crown, silver at the sides and nape
    rr = random.Random(5)
    for _ in range(int(320 * min(1.0, s * 1.2)) + 10):
        a = rr.uniform(0, 2 * math.pi); rad = rr.uniform(0.2, 0.95)
        x = math.cos(a) * 76 * rad; y = -220 + math.sin(a) * 118 * rad
        side = abs(x) / 76 + max(0, (y + 160) / 70)
        col = rr.randint(70, 105) if side > 0.8 else rr.randint(36, 56)
        d.line([P(x, y), P(x + rr.uniform(-2, 2), y + 8)], fill=col, width=max(1, int(2 * s)))
    d.arc([*P(-58, -150), *P(58, -102)], 20, 160, fill=c(80), width=max(1, int(2 * s)))  # trimmed hairline at the nape
    return hands


def head_shoulders(d, cx, cy, s, fill, rim, rim_dx=-7, rim_dy=-6):
    """Thomas facing camera, back-lit: head, ears, beard, neck, overcoat with lapels, sweater and shirt collar."""
    plain = (fill == rim)

    def P(x, y, ox=0, oy=0):
        return (cx + x * s + ox, cy + y * s + oy)

    def sil(ox, oy, col):
        d.ellipse([*P(-86, -135, ox, oy), *P(86, 105, ox, oy)], fill=col)
        for sg in (-1, 1):
            d.ellipse([*P(sg * 91 - 14, -32, ox, oy), *P(sg * 91 + 14, 38, ox, oy)], fill=col)
        d.polygon([P(-74, 20, ox, oy), P(74, 20, ox, oy), P(62, 128, ox, oy), P(0, 168, ox, oy), P(-62, 128, ox, oy)], fill=col)
        d.rectangle([*P(-44, 100, ox, oy), *P(44, 200, ox, oy)], fill=col)
        d.polygon([P(-58, 168, ox, oy), P(-185, 205, ox, oy), P(-282, 245, ox, oy), P(-330, 315, ox, oy), P(-352, 420, ox, oy),
                   P(-362, 900, ox, oy), P(362, 900, ox, oy), P(352, 420, ox, oy), P(330, 315, ox, oy), P(282, 245, ox, oy),
                   P(185, 205, ox, oy), P(58, 168, ox, oy)], fill=col)

    if rim is not None:
        sil(rim_dx * s, rim_dy * s, rim)
    sil(0, 0, fill)
    if plain:
        return
    w = max(2, int(4 * s))
    d.polygon([P(-74, 182), P(0, 350), P(74, 182), P(56, 176), P(0, 300), P(-56, 176)], fill=min(255, fill + 26))  # sweater V
    d.polygon([P(-56, 168), P(0, 262), P(56, 168), P(42, 150), P(0, 212), P(-42, 150)], fill=min(255, fill + 72))  # shirt collar
    for sg in (-1, 1):
        d.line([P(sg * 78, 180), P(sg * 160, 420), P(sg * 66, 720)], fill=min(255, fill + 24), width=w)  # lapel edge
        d.line([P(sg * 160, 420), P(sg * 205, 395)], fill=min(255, fill + 24), width=w)  # notch
        d.line([P(sg * 262, 430), P(sg * 276, 900)], fill=max(0, fill - 14), width=w)  # sleeve seam
    d.ellipse([*P(-12, 520), *P(12, 544)], fill=min(255, fill + 30))  # horn button
    d.chord([*P(-86, -135), *P(86, -15)], 180, 360, fill=max(0, fill - 6))  # hair mass
    rr = random.Random(77)
    for _ in range(34):  # back-lit flyaway hairs
        a = rr.uniform(math.pi * 1.05, math.pi * 1.95); x = math.cos(a) * 86; y = -70 + math.sin(a) * 66
        d.line([P(x, y), P(x * 1.05 + rr.uniform(-6, 6), y - rr.uniform(5, 15))], fill=rim, width=1)
    for _ in range(140):  # beard texture
        bx = rr.uniform(-66, 66); by_ = rr.uniform(30, 160)
        if (bx / 70) ** 2 + ((by_ - 80) / 90) ** 2 < 1:
            d.point(P(bx, by_), fill=min(255, fill + rr.randint(10, 45)))


_sc8_v2 = sc8
sc8 = _sc8_base  # no droplets behind the end card: rain only outside
# ===================== v4: realistic coffee bag, held by a hand, placed back in its row =====================
def coffee_bag(w=230, h=360, base=52):
    """Stand-up coffee pouch: crimped top seal, aroma valve, abstract label, cylindrical shading, creases."""
    im = Image.new('L', (w, h), base); m = Image.new('L', (w, h), 0)
    md = ImageDraw.Draw(m)
    md.polygon([(10, 34), (w - 10, 34), (w - 2, h - 26), (w - 14, h - 4), (14, h - 4), (2, h - 26)], fill=255)
    zig = [(x, 34 if (x // 8) % 2 else 26) for x in range(10, w - 9, 4)]
    md.polygon([(10, 34)] + zig + [(w - 10, 34), (w - 10, 6), (10, 6)], fill=255)
    a = np.full((h, w), float(base))
    xs = np.linspace(-1, 1, w)
    shade = 0.62 + 0.38 * np.cos(xs * 1.25) + 0.55 * np.exp(-((xs + 0.38) / 0.09) ** 2)  # foil sheen strip
    a *= shade[None, :]
    a[6:36] = a[6:36] * 1.35 + 12  # crimped seal band
    a[h - 30:] *= np.linspace(1.0, 0.55, 30)[:, None]  # gusset bottom falls into shadow
    im = to_im(a)
    d = ImageDraw.Draw(im)
    for y in range(10, 34, 4):
        d.line([(12, y), (w - 12, y)], fill=int(base * 0.9), width=1)
    d.line([(10, 40), (w - 10, 40)], fill=int(base * 1.8), width=2)  # fold line under the seal
    d.rounded_rectangle([34, 120, w - 34, 262], 10, fill=172)  # label panel
    d.rounded_rectangle([40, 126, w - 40, 256], 8, outline=110, width=2)
    d.ellipse([w // 2 - 26, 146, w // 2 + 26, 210], fill=70)  # bean emblem
    d.arc([w // 2 - 14, 150, w // 2 + 14, 206], 250, 110, fill=172, width=4)
    for i, ww in enumerate((120, 90, 70)):
        d.line([(w // 2 - ww // 2, 224 + i * 10), (w // 2 + ww // 2, 224 + i * 10)], fill=120, width=3)
    d.ellipse([w // 2 - 15, 58, w // 2 + 15, 88], fill=int(base * 0.7))  # one-way aroma valve
    d.ellipse([w // 2 - 7, 66, w // 2 + 7, 80], fill=int(base * 1.6))
    rr = random.Random(4)
    for _ in range(9):  # foil creases
        x0 = rr.uniform(15, w - 15); y0 = rr.uniform(45, h - 40)
        d.line([(x0, y0), (x0 + rr.uniform(-25, 25), y0 + rr.uniform(20, 60))], fill=int(min(255, base * rr.choice([0.75, 1.5]))), width=2)
    return blur(im, 0.6), blur(m, 0.5)


CBAG, CBAG_M = coffee_bag()


def fwd(icx, icy, cx, cy, s, ang, u, v):
    a = math.radians(ang); c, sn = math.cos(a), math.sin(a)
    du, dv = u - icx, v - icy
    return (cx + s * (c * du - sn * dv), cy + s * (sn * du + c * dv))


def draw_hand(im, anchor, s, behind):
    """Thomas's right hand gripping the bag's left edge; coat sleeve to the frame corner."""
    d = ImageDraw.Draw(im)
    ax, ay = anchor
    if behind:
        d.polygon([(ax - 40 * s, ay - 60 * s), (ax + 10 * s, ay - 50 * s), (ax - 60 * s, ay + 160 * s), (-260, H + 300),
                   (-500, H + 100)], fill=22)  # charcoal sleeve
        d.line([(ax - 40 * s, ay - 58 * s), (-500, H + 100)], fill=60, width=max(2, int(4 * s)))  # sleeve edge in light
        d.polygon([(ax - 40 * s, ay - 60 * s), (ax - 12 * s, ay - 56 * s), (ax - 30 * s, ay + 20 * s), (ax - 58 * s, ay + 14 * s)], fill=165)  # shirt cuff
        d.ellipse([ax - 45 * s, ay - 55 * s, ax + 40 * s, ay + 60 * s], fill=96)  # palm behind the bag
    else:
        for i in range(4):  # fingers wrapping the front of the bag
            y0 = ay - 44 * s + i * 25 * s
            ln = (58 - abs(i - 1.3) * 7) * s
            d.rounded_rectangle([ax - 6 * s, y0, ax + ln, y0 + 22 * s], int(10 * s), fill=112)
            d.line([(ax + ln - 12 * s, y0 + 4 * s), (ax + ln - 12 * s, y0 + 18 * s)], fill=88, width=max(1, int(2 * s)))  # knuckle crease
            d.line([(ax, y0 + 22 * s), (ax + ln - 4 * s, y0 + 22 * s)], fill=70, width=max(1, int(2 * s)))
        d.ellipse([ax - 30 * s, ay + 52 * s, ax + 18 * s, ay + 80 * s], fill=104)  # thumb tip below


ROW_X = [-60, 170, 400, 630, 860, 1090]  # coffee bags on the shelf; slot 3 (630) is the gap he returns to


def sc4(t, D):  # present: near-empty basket, then the coffee bag goes back on the shelf
    if t < 3.3:
        p = t / 3.3
        return basket_frame(t, FEW, ox=-40 + 15 * p, oy=-110 - 30 * p, bg_shift=80 + 20 * p)
    tt = t - 3.3; DD = D - 3.3; p = tt / DD
    to_label = ease((p - 0.15) / 0.18); to_bag = ease((p - 0.36) / 0.14)
    place_k = ease((p - 0.5) / 0.32)
    release = ease((p - 0.84) / 0.16)
    shelf_focus = to_label * (1 - to_bag) + place_k  # 0 = focus on the bag in hand, 1 = focus on the shelf
    shelf_focus = min(1.0, shelf_focus)
    im = to_im(np.asarray(AISLE_BG_SOFT, np.float32) * 0.55)
    lay = Image.new('L', (W, H), 0); ld = ImageDraw.Draw(lay)
    lm = Image.new('L', (W, H), 0); lmd = ImageDraw.Draw(lm)
    ld.rectangle([-50, 330, W + 50, 905], fill=30); lmd.rectangle([-50, 330, W + 50, 1010], fill=255)  # shelf back panel
    ld.rectangle([-50, 330, W + 50, 352], fill=120)  # upper shelf edge
    bs = 0.9
    for i, x in enumerate(ROW_X):
        if i == 3:
            continue
        L, M = place(CBAG, CBAG_M, 115, 356, x + 115 * bs - 115 * bs, 886, bs, 0)
        lay = Image.composite(L, lay, M); ld = ImageDraw.Draw(lay)
    ld.polygon([(-50, 870), (W + 50, 870), (W + 50, 905), (-50, 905)], fill=150)  # plank top
    ld.rectangle([-50, 905, W + 50, 1000], fill=168)
    ld.rectangle([-50, 905, W + 50, 914], fill=228)
    lab = Image.new('L', (W, H), 0); labd = ImageDraw.Draw(lab)
    labd.rectangle([560, 925, 900, 990], fill=242)
    labd.text((730, 958), "$ 0.00", font=F('Inter-Black.otf', 58), fill=25, anchor='mm')
    lab = blur(lab, 9)  # price digits never readable
    lay = Image.composite(lab, lay, blur(ImageChops.lighter(Image.new('L', (W, H), 0), lab).point(lambda v: 255 if v > 5 else 0), 2))
    sb = lerp(11, 1.2, shelf_focus)
    im = Image.composite(blur(lay, sb), im, blur(lm, sb))
    # the bag in his hand: big in the foreground, slowly turned to read the back, then set into the gap
    ang = lerp(lerp(-9, 7, ease(p / 0.45)), 0, place_k)
    sc = lerp(2.05, bs, place_k)
    cx = lerp(330, ROW_X[3], place_k)
    by = lerp(1760, 886, place_k) - 260 * math.sin(math.pi * place_k)  # lifted over the shelf edge, then set down
    bag_blur = lerp(0, 10, to_label * (1 - to_bag)) if place_k < 0.05 else lerp(2, 1.2, place_k)
    anchor = fwd(115, 356, cx, by, sc, ang, 14, 175)
    anchor = (anchor[0] - 420 * release, anchor[1] + 650 * release)
    hs = sc * 0.95
    hand_l = Image.new('L', (W, H), 0); hand_m = Image.new('L', (W, H), 0)
    draw_hand(hand_l, anchor, hs, True); draw_hand(hand_m, anchor, hs, True)
    hand_m = hand_m.point(lambda v: 255 if v > 0 else 0)
    hb = bag_blur if release < 0.05 else 3
    im = Image.composite(blur(hand_l, hb), im, blur(hand_m, hb))
    L, M = place(CBAG, CBAG_M, 115, 356, cx, by, sc, ang)
    im = Image.composite(blur(L, bag_blur), im, blur(M, bag_blur))
    fl = Image.new('L', (W, H), 0); fm = Image.new('L', (W, H), 0)
    draw_hand(fl, anchor, hs, False); draw_hand(fm, anchor, hs, False)
    fm = fm.point(lambda v: 255 if v > 0 else 0)
    im = Image.composite(blur(fl, hb), im, blur(fm, hb))
    z = lerp(1.0, 1.06, p)
    return im.transform((W, H), Image.AFFINE, (1 / z, 0, 540 - 540 / z, 0, 1 / z, 960 - 960 / z), Image.BICUBIC)


SCENES = [(0, 6, sc1), (6, 11, sc2), (11, 19, sc3), (19, 27, sc4), (27, 32, sc5), (32, 39, sc6), (39, 42, sc7), (42, 48, sc8)]
MEMORY = (11, 19)

yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VIG = np.clip(1.15 - 0.55 * (((xx - 540) / 760) ** 2 + ((yy - 960) / 1150) ** 2), 0.35, 1.0)
VO = json.load(open(os.path.join(B, 'vo.json')))
SUBF = F('Inter-Bold.otf', 60)
TAGF = F('Inter-Medium.otf', 26)


def raw_scene(T):
    for (a, b, fn) in SCENES:
        if a <= T < b:
            return fn(T - a, b - a), a, b
    return SCENES[-1][2](DUR - 42 - 1e-3, 6), 42, 48


def frame(i):
    T = i / FPS
    im, a, b = raw_scene(T)
    arr = np.asarray(im, np.float32)
    # 6-frame dissolve: full basket (memory) -> near-empty basket (present)
    if 19 <= T < 19 + 6 / FPS:
        k = (T - 19) / (6 / FPS)
        prev = np.asarray(sc3(8 - 1e-3, 8), np.float32)
        prev = 45 + prev * 0.85
        arr = prev * (1 - k) + arr * k
    elif MEMORY[0] <= T < MEMORY[1]:
        bloom = np.asarray(blur(to_im(np.clip(arr - 150, 0, 255) * 2.2), 22), np.float32)
        arr = 45 + arr * 0.85 + bloom * 0.35
    if T < 42:
        # contrast S-curve
        x = np.clip(arr / 255.0, 0, 1)
        arr = 255 * (x * x * (3 - 2 * x)) * 0.35 + arr * 0.65
        arr = arr * VIG
        grain = 13 if MEMORY[0] <= T < MEMORY[1] else 9
        arr = arr + np.random.default_rng(i).normal(0, grain, arr.shape)
        # fade out end of scene 7
        if 41.5 <= T < 42:
            arr *= 1 - ease((T - 41.5) / 0.5)
        if T < 0.4:
            arr *= ease(T / 0.4)
    else:
        arr = arr + np.random.default_rng(i).normal(0, 4, arr.shape)
    arr = np.clip(arr, 8, 255)
    im = to_im(arr)
    d = ImageDraw.Draw(im)
    if T < 2.6:
        a2 = int(140 * min(1, (2.6 - T) / 0.4) * min(1, T / 0.4))
        d.text((60, 120), "ILLUSTRATIVE STORY", font=TAGF, fill=max(8, a2))
    for s in VO:
        if s['start'] <= T < s['end'] + 0.15 and T < 42:
            lines = s['sub'].split('\n')
            for j, ln in enumerate(lines):
                d.text((540, 1190 + j * 76), ln, font=SUBF, fill=255, anchor='mm', stroke_width=4, stroke_fill=8)
    return im.tobytes()


if __name__ == '__main__':
    if PREVIEW:
        for T in [1, 5, 7, 10, 13, 18.5, 20, 24, 26, 28, 31, 33, 37, 40, 43, 45, 47.5]:
            Image.frombytes('L', (W, H), frame(int(T * FPS))).save(os.path.join(B, f'prev_{T:05.1f}.png'))
        sys.exit()
    out = sys.argv[1]
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', f'{W}x{H}', '-r', str(FPS),
                           '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '21', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    with Pool(4) as pool:
        for k, fr in enumerate(pool.imap(frame, range(N), chunksize=4)):
            ff.stdin.write(fr)
            if k % 96 == 0:
                print('frame', k, flush=True)
    ff.stdin.close(); ff.wait()
