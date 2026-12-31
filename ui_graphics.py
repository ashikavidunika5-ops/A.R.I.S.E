import math
import random
from PIL import Image, ImageDraw, ImageTk

BG_RGBA = (7, 12, 16, 255)
CYAN_RGB = (92, 230, 255)
CYAN_SOFT_RGB = (58, 175, 204)
MAGENTA_RGB = (212, 107, 158)
GRID_RGBA = (26, 54, 68, 55)


def generate_genuine_app_icon(out_path="arise_icon.ico", size=256):
    img = Image.new("RGBA", (size, size), BG_RGBA)
    draw = ImageDraw.Draw(img, "RGBA")
    cx = size // 2
    cy = size // 2

    for r, col, w in [
        (int(size * 0.44), (*CYAN_RGB, 180), 3),
        (int(size * 0.36), (*MAGENTA_RGB, 185), 3),
        (int(size * 0.24), (*CYAN_RGB, 225), 2),
    ]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=w)

    draw.arc(
        (cx - int(size * 0.40), cy - int(size * 0.40), cx + int(size * 0.40), cy + int(size * 0.40)),
        start=25,
        end=145,
        fill=(*MAGENTA_RGB, 235),
        width=5,
    )
    draw.arc(
        (cx - int(size * 0.40), cy - int(size * 0.40), cx + int(size * 0.40), cy + int(size * 0.40)),
        start=205,
        end=325,
        fill=(*CYAN_RGB, 235),
        width=5,
    )

    core_r = int(size * 0.08)
    draw.ellipse((cx - core_r, cy - core_r, cx + core_r, cy + core_r), fill=(185, 248, 255, 245))

    if out_path:
        try:
            img.save(out_path)
        except Exception:
            pass
    return img


class VolumetricCoreRenderer:
    def __init__(self, size=460, *args, **kwargs):
        self.size = int(size)
        self.cx = self.size / 2.0
        self.cy = self.size / 2.0
        self.angle = 0.0
        self.ring_particles = []
        self.mist_nodes = []

        rng = random.Random(70)
        for _ in range(90):
            self.ring_particles.append({
                "r": rng.uniform(118.0, 192.0),
                "theta": rng.uniform(0.0, math.tau),
                "speed": rng.uniform(0.004, 0.012) * rng.choice([-1.0, 1.0]),
                "size": rng.uniform(0.9, 1.9),
                "alpha": rng.randint(95, 210),
            })

        self._base_bg = self._build_static_grid()

    def _build_static_grid(self) -> Image.Image:
        return Image.new("RGBA", (self.size, self.size), BG_RGBA)


    def _palette(self, state):
        st = str(state or "idle").lower()
        if "speak" in st:
            return CYAN_RGB, MAGENTA_RGB, (175, 250, 255)
        if "think" in st or "process" in st:
            return (112, 224, 244), MAGENTA_RGB, (248, 210, 232)
        if "standby" in st or "mute" in st or "sleep" in st:
            return (92, 148, 168), (156, 98, 128), (186, 220, 230)
        return CYAN_RGB, MAGENTA_RGB, (165, 245, 255)

    def render_frame(self, state="idle", scale=1.0, *args, **kwargs):
        base_scale = self.size / 460.0
        eff_scale = base_scale * max(0.75, min(1.25, float(scale or 1.0)))
        self.angle += 0.015

        primary_rgb, accent_rgb, bright_rgb = self._palette(state)
        frame = self._base_bg.copy()
        draw = ImageDraw.Draw(frame, "RGBA")
        cx, cy = self.cx, self.cy

        # 1. වටේ සියුම් degree tick marks (72 ticks)
        tick_count = 72
        for idx in range(tick_count):
            ang = (math.tau * idx / tick_count) + (self.angle * 0.14)
            inner_t = (196.0 if idx % 6 == 0 else 203.0) * eff_scale
            outer_t = 212.0 * eff_scale
            x1 = cx + math.cos(ang) * inner_t
            y1 = cy + math.sin(ang) * inner_t
            x2 = cx + math.cos(ang) * outer_t
            y2 = cy + math.sin(ang) * outer_t
            alpha_t = 165 if idx % 6 == 0 else 65
            draw.line((x1, y1, x2, y2), fill=(*primary_rgb, alpha_t), width=1)

        # 2. සිහින් concentric containment වළලු
        for ring_r, rgb_c, alpha_c in [
            (188.0, primary_rgb, 60),
            (164.0, accent_rgb, 55),
            (126.0, primary_rgb, 95),
        ]:
            rr = ring_r * eff_scale
            draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(*rgb_c, alpha_c), width=1)

        # 3. ප්‍රතිවිරුද්ධ දිශාවට කැරකෙන segmented cyan සහ magenta arcs
        rot_deg = math.degrees(self.angle)
        for arc_r, span, offset, rgb_col, alpha_val, arc_w in [
            (186.0, 62, rot_deg * 0.9, primary_rgb, 215, 3),
            (186.0, 68, rot_deg * 0.9 + 135, primary_rgb, 215, 3),
            (186.0, 58, rot_deg * 0.9 + 260, primary_rgb, 200, 3),
            (168.0, 96, -rot_deg * 1.15 + 40, CYAN_SOFT_RGB, 130, 1),
            (168.0, 96, -rot_deg * 1.15 + 210, CYAN_SOFT_RGB, 130, 1),
            (150.0, 36, rot_deg * 1.35 + 20, accent_rgb, 215, 3),
            (150.0, 42, rot_deg * 1.35 + 185, accent_rgb, 215, 3),
            (150.0, 28, rot_deg * 1.35 + 295, accent_rgb, 195, 2),
        ]:
            rr = arc_r * eff_scale
            draw.arc(
                (cx - rr, cy - rr, cx + rr, cy + rr),
                start=offset,
                end=offset + span,
                fill=(*rgb_col, alpha_val),
                width=arc_w,
            )

        # 4. මැද spirograph 3D wireframe ගෝලය (ඉලිප්ස වළලු 14)
        rx = 116.0 * eff_scale
        ry = 64.0 * eff_scale
        pts_count = 44
        for idx in range(14):
            theta = (idx * math.pi / 14.0) + (self.angle * (0.45 if idx % 2 == 0 else -0.35))
            cos_t, sin_t = math.cos(theta), math.sin(theta)
            pts = []
            for step in range(pts_count + 1):
                phi = (math.tau * step) / pts_count
                lx = math.cos(phi) * rx
                ly = math.sin(phi) * ry
                pts.append((cx + lx * cos_t - ly * sin_t, cy + lx * sin_t + ly * cos_t))
            alpha_l = 120 if idx % 2 == 0 else 65
            draw.line(pts, fill=(*bright_rgb, alpha_l), width=1)

        # 5. සියුම් telemetry particles
        for idx, p in enumerate(self.ring_particles):
            p["theta"] += p["speed"]
            pr = p["r"] * eff_scale
            px = cx + math.cos(p["theta"]) * pr
            py = cy + math.sin(p["theta"]) * pr
            ps = p["size"] * eff_scale
            col = accent_rgb if idx % 7 == 0 else primary_rgb
            draw.ellipse((px - ps, py - ps, px + ps, py + ps), fill=(*col, p["alpha"]))

        # 6. කුඩා callout leader lines 2
        r_out = 186.0 * eff_scale
        for sx, sy, ex, ey in [
            (cx + r_out * 0.68, cy - r_out * 0.68, cx + r_out * 1.06, cy - r_out * 0.90),
            (cx - r_out * 0.72, cy - r_out * 0.14, cx - r_out * 1.12, cy - r_out * 0.14),
        ]:
            draw.line((sx, sy, ex, ey), fill=(*primary_rgb, 130), width=1)

        return ImageTk.PhotoImage(frame)
    def build_fullscreen_hud_bg(width: int, height: int, step: int = 48):
        img = Image.new("RGBA", (width, height), BG_RGBA)
        draw = ImageDraw.Draw(img, "RGBA")
        for x in range(0, width, step):
            draw.line([(x, 0), (x, height)], fill=GRID_RGBA, width=1)
        for y in range(0, height, step):
            draw.line([(0, y), (width, y)], fill=GRID_RGBA, width=1)
        mx, my = int(width * 0.06), int(height * 0.08)
        for px in (mx, width - mx):
            for py in (my, int(height * 0.50), height - my):
                draw.line([(px - 22, py), (px + 22, py)], fill=(70, 128, 150, 95), width=1)
                draw.line([(px, py - 22), (px, py + 22)], fill=(70, 128, 150, 95), width=1)
        return ImageTk.PhotoImage(img.convert("RGB"))


def build_fullscreen_hud_bg(width: int, height: int, step: int = 48):
    img = Image.new("RGBA", (width, height), BG_RGBA)
    draw = ImageDraw.Draw(img, "RGBA")
    for x in range(0, width, step):
        draw.line([(x, 0), (x, height)], fill=GRID_RGBA, width=1)
    for y in range(0, height, step):
        draw.line([(0, y), (width, y)], fill=GRID_RGBA, width=1)
    mx, my = int(width * 0.06), int(height * 0.08)
    for px in (mx, width - mx):
        for py in (my, int(height * 0.50), height - my):
            draw.line([(px - 22, py), (px + 22, py)], fill=(70, 128, 150, 95), width=1)
            draw.line([(px, py - 22), (px, py + 22)], fill=(70, 128, 150, 95), width=1)
    return ImageTk.PhotoImage(img.convert("RGB"))
