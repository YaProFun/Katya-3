#!/usr/bin/env python3
"""Значки Катя из портрета (brand/katya3-portrait.jpg — круглая картинка 640×640 на белом). Нужен Pillow.

    python3 tools/make_icons.py

Получается (файлы перезаписываются):
  icons/katya3-{48,64,128,256,512}.png, icons/katya3.ico, packaging/windows/katya3.ico,
  ui/assets/logo.png — круглый портрет со светлым холодным ободком; снаружи прозрачно
  android/res/mipmap-xxxhdpi/ic_launcher.png (192), android/web/icon.png (256), brand/katya3-icon-512.png
  data/avatars/katya.webp — аватарка Кати 512×512 (так же, с прозрачным фоном)
  icons/katya3-tray.png — белый знак 64 px (трей на тёмной панели Ubuntu), «окна» прозрачные
  icons/katya3-mark.png, ui/assets/logo-white.png — белый знак 128 px для интерфейса (полоса заголовка студии)
  (трей и знак для интерфейса — из brand/katya3-logo-original.png: на 18–64 px портрет не читается, нужен силуэт)

Прежний абстрактный знак «два окна» вместо портрета:
    python3 tools/make_icons.py --logo
Картинки установщика Windows (правит welcome.bmp и header.bmp на месте, берёт уже готовые icons/):
    python3 tools/make_icons.py --installer"""
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "brand" / "katya3-logo-original.png"
PORTRAIT = ROOT / "brand" / "katya3-portrait.jpg"
# Геометрия портрета: центр круга в картинке, радиус видимой части (ободок на белом фоне срезан на 3 px).
P_CX, P_CY, P_R = 320, 320, 312
RING = (232, 238, 232, 255)            # холодный белый ободок из палитры портрета — отделяет тёмный край от тёмной панели
RING_FRAC = 0.024                      # ширина ободка как доля диаметра (512 → 12 px, 64 → 1.5 px, 16 → 1 px)


def _portrait_master():
    """Портрет, обрезанный по кругу, как RGBA (мастер 1024×1024)."""
    im = Image.open(PORTRAIT).convert("RGB")
    box = (P_CX - P_R, P_CY - P_R, P_CX + P_R, P_CY + P_R)
    im = im.crop(box).resize((1024, 1024), Image.LANCZOS)
    mask = Image.new("L", (1024, 1024), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 1023, 1023), fill=255)
    im.putalpha(mask)
    return im


def portrait_icon(size, master=None):
    """Круглый портрет в ободке на прозрачном фоне, ровно size×size. Рисуем с запасом (ss×), потом уменьшаем."""
    master = master or _portrait_master()
    ss = 4 if size <= 96 else 2
    big = size * ss
    ring_px = max(1, int(round(size * RING_FRAC))) * ss
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(canvas).ellipse((0, 0, big - 1, big - 1), fill=RING)
    inner = big - 2 * ring_px
    disc = master.resize((inner, inner), Image.LANCZOS)
    canvas.paste(disc, (ring_px, ring_px), disc)
    return canvas.resize((size, size), Image.LANCZOS)


def masks():
    """-> (ink, shape), обрезанные по знаку: ink — насколько пиксель чёрный (белые «окна» = 0),
    shape — знак целиком вместе с «окнами». «Окна» отличаются от фона тем, что не связаны с краем картинки."""
    g = ImageOps.grayscale(Image.open(SRC).convert("RGB"))
    w, h = g.size
    px = g.load()
    # снаружи — всё светлое, что связано с краем картинки (заливка от краёв)
    outside = bytearray(w * h)
    q = deque((x, y) for x in range(w) for y in (0, h - 1))
    q.extend((x, y) for y in range(h) for x in (0, w - 1))
    while q:
        x, y = q.popleft()
        i = y * w + x
        if outside[i] or px[x, y] < 100:
            continue
        outside[i] = 1
        if x > 0: q.append((x - 1, y))
        if x < w - 1: q.append((x + 1, y))
        if y > 0: q.append((x, y - 1))
        if y < h - 1: q.append((x, y + 1))
    ink = Image.new("L", (w, h))            # насколько пиксель «чёрный» (со сглаживанием)
    shape = Image.new("L", (w, h))          # знак целиком (корпус + окна), снаружи — 0
    ik, sh = ink.load(), shape.load()
    for y in range(h):
        for x in range(w):
            v = 255 - px[x, y]
            ik[x, y] = v
            sh[x, y] = v if outside[y * w + x] else 255
    box = ImageOps.invert(g).point(lambda v: 255 if v > 40 else 0).getbbox()
    return ink.crop(box), shape.crop(box)


def square(img, pad):
    w, h = img.size
    s = int(max(w, h) * (1 + 2 * pad))
    out = Image.new(img.mode, (s, s), 0)
    out.paste(img, ((s - w) // 2, (s - h) // 2))
    return out


def logo_mark():
    """Прежний знак «два окна»: -> (ink, white). ink — чёрный корпус со светлыми окнами, white — белый силуэт."""
    ink, shape = masks()
    ink, shape = square(ink, 0.04), square(shape, 0.04)
    # оригинал: чёрный корпус, белые окна, снаружи прозрачно
    body = Image.merge("RGBA", (ImageOps.invert(ink),) * 3 + (shape,))
    # белый знак: корпус белый, окна и снаружи прозрачно
    white = Image.merge("RGBA", (Image.new("L", ink.size, 255),) * 3 + (ink,))
    return body, white


def glyphs():
    """Белый силуэт для трея и интерфейса — всегда из логотипа, даже когда иконка приложения — портрет."""
    _, white = logo_mark()
    icons = ROOT / "icons"
    white.resize((64, 64), Image.LANCZOS).save(icons / "katya3-tray.png", optimize=True)
    white.resize((128, 128), Image.LANCZOS).save(icons / "katya3-mark.png", optimize=True)
    white.resize((128, 128), Image.LANCZOS).save(ROOT / "ui" / "assets" / "logo-white.png", optimize=True)


def main(portrait=True):
    icons = ROOT / "icons"
    master = _portrait_master()
    app = portrait_icon(512, master) if portrait else None
    for s in (48, 64, 128, 256, 512):
        art = portrait_icon(s, master) if portrait else logo_mark()[0].resize((s, s), Image.LANCZOS)
        art.save(icons / f"katya3-{s}.png", optimize=True)
    if portrait:
        portrait_icon(512, master).save(ROOT / "brand" / "katya3-icon-512.png", optimize=True)
        portrait_icon(256, master).save(ROOT / "android" / "web" / "icon.png", optimize=True)
        portrait_icon(192, master).save(ROOT / "android" / "res" / "mipmap-xxxhdpi" / "ic_launcher.png", optimize=True)
        ava = portrait_icon(512, master).convert("RGBA")
        (ROOT / "data" / "avatars").mkdir(parents=True, exist_ok=True)
        ava.save(ROOT / "data" / "avatars" / "katya.webp", quality=90, method=6)
    # Windows .ico — из готовой 256-й картинки (или знака), как и раньше
    ico_src = Image.open(icons / "katya3-256.png").convert("RGBA")
    for p in (icons / "katya3.ico", ROOT / "packaging" / "windows" / "katya3.ico"):
        ico_src.save(p, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    logo_light = Image.open(icons / "katya3-128.png").convert("RGBA")
    logo_light.save(ROOT / "ui" / "assets" / "logo.png", optimize=True)
    glyphs()
    print("ok:", "портрет" if portrait else "знак")


def installer_art():
    """Картинки установщика Windows: в welcome.bmp круг (центр 82,110, радиус 52) закрашивается градиентом фона
    и на его место ставится иконка; в header.bmp справа — белая полоса с иконкой. Подписи не трогаются.
    Координаты подобраны под эти .bmp."""
    win = ROOT / "packaging" / "windows"

    def erase_disc(img, cx, cy, r):
        px = img.load()
        for y in range(max(0, cy - r), min(img.height, cy + r + 1)):
            dx = int((r * r - (y - cy) ** 2) ** 0.5) if abs(y - cy) <= r else 0
            x0, x1 = max(0, cx - dx - 2), min(img.width - 1, cx + dx + 2)
            a, b = px[x0, y], px[x1, y]
            for x in range(x0, x1 + 1):
                t = (x - x0) / max(1, x1 - x0)
                px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
        return img
    w = Image.open(win / "welcome.bmp").convert("RGB")
    erase_disc(w, 82, 110, 52)
    big = Image.open(ROOT / "icons" / "katya3-128.png").resize((78, 78), Image.LANCZOS)
    w.paste(big, (82 - 39, 110 - 39), big)
    w.save(win / "welcome.bmp")
    h = Image.open(win / "header.bmp").convert("RGB")
    h.paste((255, 255, 255), (h.width - 60, 0, h.width, h.height))
    blk = Image.open(ROOT / "icons" / "katya3-128.png").resize((44, 44), Image.LANCZOS)
    h.paste(blk, (h.width - 52, (h.height - 44) // 2), blk)
    h.save(win / "header.bmp")


if __name__ == "__main__":
    import sys
    if "--logo" in sys.argv:
        main(portrait=False)
    elif "--installer" in sys.argv:
        installer_art()
    else:
        main(portrait=True)
