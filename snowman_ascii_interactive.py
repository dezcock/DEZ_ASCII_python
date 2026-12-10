import math
import os
import random
import shutil
import sys
import time

RESET = "\x1b[0m"
CHAR_ASPECT = 0.50  # Terminal character cell is roughly twice as tall as it is wide


def fg(code: int) -> str:
    return f"\x1b[38;5;{code}m"


COLORS = {
    "snow": [fg(244), fg(248), fg(251), fg(254), fg(255), fg(231)],
    "snow_rim": [fg(249), fg(252), fg(255), fg(231)],
    "hat": [fg(234), fg(236), fg(239), fg(242), fg(245)],
    "hat_band": [fg(124), fg(160), fg(196), fg(203)],
    "scarf": [fg(88), fg(124), fg(160), fg(196), fg(203)],
    "nose": [fg(130), fg(166), fg(202), fg(208), fg(214)],
    "coal": [fg(232), fg(234), fg(237)],
    "wood": [fg(52), fg(94), fg(130), fg(166)],
    "pine": [fg(22), fg(28), fg(34), fg(65)],
    "pine_snow": [fg(248), fg(252), fg(255)],
    "lamp_post": [fg(237), fg(240), fg(243), fg(246)],
    "lamp_glow": [fg(178), fg(214), fg(228), fg(230)],
    "star": [fg(239), fg(245), fg(252), fg(231)],
    "flake": [fg(250), fg(253), fg(231)],
}


def init_terminal() -> None:
    if os.name == "nt":
        os.system("")
    sys.stdout.write("\x1b[?25l\x1b[2J")
    sys.stdout.flush()


def restore_terminal() -> None:
    sys.stdout.write("\x1b[?25h\x1b[0m\n")
    sys.stdout.flush()


def clear_cursor() -> None:
    sys.stdout.write("\x1b[H")
    sys.stdout.flush()


class KeyReader:
    def __init__(self):
        self.is_windows = os.name == "nt"
        self.fd = None
        self.old_settings = None
        if not self.is_windows and sys.stdin.isatty():
            import termios
            import tty

            self.fd = sys.stdin.fileno()
            self.old_settings = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)

    def poll(self) -> str:
        if self.is_windows:
            import msvcrt

            if msvcrt.kbhit():
                return msvcrt.getwch().lower()
            return ""
        if self.fd is not None:
            import select

            rlist, _, _ = select.select([sys.stdin], [], [], 0.0)
            if rlist:
                return sys.stdin.read(1).lower()
        return ""

    def close(self) -> None:
        if not self.is_windows and self.fd is not None and self.old_settings is not None:
            import termios

            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old_settings)


def clamp01(val: float) -> float:
    return 0.0 if val < 0.0 else (1.0 if val > 1.0 else val)


def shade_pick(palette, t: float):
    return palette[int(clamp01(t) * (len(palette) - 1))]


def char_pick(chars: str, t: float) -> str:
    return chars[int(clamp01(t) * (len(chars) - 1))]


def rot_y(x: float, y: float, z: float, ang: float):
    ca, sa = math.cos(ang), math.sin(ang)
    return (x * ca + z * sa, y, -x * sa + z * ca)


def make_projector(width: int, height: int):
    """
    Aspect-ratio-locked projection so objects preserve true circular/cylindrical
    proportions regardless of terminal width and height, while filling the screen.
    """
    world_h = 2.56
    vis_w_units = max(1.0, width * CHAR_ASPECT)
    vis_h_units = max(1.0, float(height))
    scale_x = vis_w_units / (world_h * 1.68)
    scale_y = vis_h_units / world_h
    uniform_scale = min(scale_x, scale_y)

    # Expand world span slightly to fill full width/height cleanly without stretching sprites
    span_w = (width * CHAR_ASPECT) / uniform_scale
    span_h = height / uniform_scale
    center_y = -0.02

    def to_px(wx: float, wy: float):
        sx = int(((wx + span_w * 0.5) / span_w) * (width - 1))
        sy = int(((center_y + span_h * 0.5 - wy) / span_h) * (height - 1))
        return sx, sy

    def to_world(sx: int, sy: int):
        wx = (sx / max(1, width - 1)) * span_w - span_w * 0.5
        wy = (center_y + span_h * 0.5) - (sy / max(1, height - 1)) * span_h
        return wx, wy

    return to_px, to_world, span_w, span_h


def build_snowman_parts():
    body_pts = []
    left_arm_pts = []
    right_arm_pts = []
    scarf_tail_pts = []
    two_pi = 2.0 * math.pi

    def add_sphere(target, cx, cy, cz, r, chars, pal, lat_n=36, lon_n=72, bump=0.0):
        for i in range(lat_n + 1):
            phi = ((i / lat_n) - 0.5) * math.pi
            cp, sp = math.cos(phi), math.sin(phi)
            for j in range(lon_n):
                th = (j / lon_n) * two_pi
                nx, ny, nz = cp * math.cos(th), sp, cp * math.sin(th)
                rad = r * (1.0 + bump * math.sin(th * 8.0 + phi * 6.0))
                target.append((cx + rad * nx, cy + rad * ny, cz + rad * nz, chars, pal, nx, ny, nz))

    def add_cyl(target, cx, cz, y0, y1, r, chars, pal, y_n=12, lon_n=56, rib=0.0):
        for i in range(y_n + 1):
            t = i / max(1, y_n)
            py = y0 + t * (y1 - y0)
            for j in range(lon_n):
                th = (j / lon_n) * two_pi
                nx, nz = math.cos(th), math.sin(th)
                rad = r * (1.0 + rib * math.sin(t * math.pi * 5.0) * math.cos(th * 14.0))
                target.append((cx + rad * nx, py, cz + rad * nz, chars, pal, nx, 0.0, nz))

    def add_disk(target, cx, cy, cz, r_in, r_out, ny, chars, pal, r_n=10, lon_n=56):
        for i in range(r_n + 1):
            rad = r_in + (i / max(1, r_n)) * (r_out - r_in)
            for j in range(lon_n):
                th = (j / lon_n) * two_pi
                target.append((cx + rad * math.cos(th), cy, cz + rad * math.sin(th), chars, pal, 0.0, ny, 0.0))

    def add_nose(target, cx, cy, z_start, length, r_base):
        for i in range(30):
            t = i / 29.0
            rad = r_base * ((1.0 - t) ** 0.82) + 0.008
            pz = z_start + t * length
            droop = -0.012 * (t * t)
            for j in range(32):
                th = (j / 32.0) * two_pi
                slope = r_base / max(length, 1e-5)
                nx, ny, nz = math.cos(th), math.sin(th), slope
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
                target.append((cx + rad * nx, cy + droop + rad * ny, pz, ".:-=+*#%@", "nose", nx / nlen, ny / nlen, nz / nlen))

    def add_tube(target, p1, p2, rad, chars, pal, steps=38):
        x1, y1, z1 = p1
        x2, y2, z2 = p2
        for i in range(steps + 1):
            t = i / steps
            r = rad * (1.0 - 0.22 * t) + 0.005
            cx = x1 + t * (x2 - x1)
            cy = y1 + t * (y2 - y1)
            cz = z1 + t * (z2 - z1)
            for k in range(14):
                th = (k / 14.0) * two_pi
                ox = r * math.cos(th) * 1.25
                oy = r * math.sin(th) * 1.15
                oz = r * math.sin(th) * 0.85
                target.append((cx + ox, cy + oy, cz + oz, chars, pal, 0.2, 0.65, 0.72))

    add_sphere(body_pts, 0.0, -0.55, 0.0, 0.39, ".:-=+*#%@", "snow", bump=0.012)
    add_sphere(body_pts, 0.0, -0.02, 0.0, 0.28, ".:-=+*#%@", "snow", bump=0.010)
    add_sphere(body_pts, 0.0, 0.39, 0.0, 0.205, ".:-=+*#%@", "snow", bump=0.008)

    add_cyl(body_pts, 0.0, 0.0, 0.175, 0.245, 0.238, ".:-=+*#%@", "scarf", y_n=9, lon_n=56, rib=0.02)
    add_sphere(body_pts, 0.15, 0.20, 0.21, 0.048, "=+*#%@", "scarf", lat_n=12, lon_n=18)
    for t_x, t_len, ph in [(0.15, 0.26, 0.0), (0.195, 0.22, 1.1)]:
        for k in range(30):
            t = k / 29.0
            tx = t_x + 0.024 * math.sin(t * 4.5 + ph)
            ty = 0.18 - t * t_len
            tz = 0.21 + 0.035 * math.sin(t * math.pi)
            for dx in (-0.026, -0.013, 0.0, 0.013, 0.026):
                if t > 0.88 and abs(dx) > 0.015:
                    continue
                scarf_tail_pts.append((tx + dx, ty, tz, "||#@" if t > 0.88 else "=+*#%@", "scarf", 0.15, 0.0, 0.98))

    add_disk(body_pts, 0.0, 0.56, 0.0, 0.0, 0.345, 1.0, ".:-=+*#%@", "hat")
    add_cyl(body_pts, 0.0, 0.0, 0.56, 0.608, 0.198, "=+*#%@", "hat_band", y_n=6, lon_n=56)
    add_cyl(body_pts, 0.0, 0.0, 0.608, 0.83, 0.192, ".:-=+*#%@", "hat", y_n=14, lon_n=56)
    add_disk(body_pts, 0.0, 0.83, 0.0, 0.0, 0.192, 1.0, "+*#%@", "hat")

    add_nose(body_pts, 0.0, 0.39, 0.182, 0.185, 0.040)
    for ex in (-0.075, 0.075):
        add_sphere(body_pts, ex, 0.45, 0.19, 0.027, "*#%@", "coal", lat_n=12, lon_n=16)
    for k in range(-4, 5):
        ang = k * 0.18
        add_sphere(body_pts, math.sin(ang) * 0.082, 0.315 - math.cos(ang) * 0.015, 0.195, 0.017, "*#%@", "coal", lat_n=10, lon_n=14)
    for by in (0.09, -0.02, -0.13):
        add_sphere(body_pts, 0.0, by, 0.275, 0.028, "*#%@", "coal", lat_n=12, lon_n=16)

    add_tube(left_arm_pts, (-0.23, 0.02, 0.0), (-0.58, 0.20, 0.04), 0.020, "=-+*#%@", "wood", steps=38)
    add_tube(left_arm_pts, (-0.43, 0.13, 0.02), (-0.55, 0.30, 0.06), 0.015, "=-+*#%@", "wood", steps=22)
    add_tube(left_arm_pts, (-0.39, 0.11, 0.02), (-0.54, 0.07, -0.02), 0.015, "=-+*#%@", "wood", steps=22)

    add_tube(right_arm_pts, (0.23, 0.02, 0.0), (0.54, 0.17, 0.03), 0.020, "=-+*#%@", "wood", steps=38)
    add_tube(right_arm_pts, (0.40, 0.10, 0.02), (0.51, 0.26, 0.05), 0.015, "=-+*#%@", "wood", steps=22)

    return body_pts, left_arm_pts, right_arm_pts, scarf_tail_pts


def snow_profile(wx: float, snowman_x: float, crater_depth: float) -> tuple[float, float]:
    base_y = -0.82 + 0.038 * math.sin(wx * 2.5 + 0.4) + 0.014 * math.cos(wx * 6.2)
    dx = wx - snowman_x
    r_body = 0.39
    rim_dist = abs(dx) - r_body * 0.85
    hugging_rim = (0.14 * crater_depth) * math.exp(-(rim_dist * rim_dist) / 0.018)
    bowl = (0.17 * crater_depth) * math.exp(-(dx * dx) / (r_body * r_body * 0.74))
    back_y = base_y + hugging_rim - bowl
    front_y = base_y + hugging_rim * 1.05 - bowl * 0.35
    return back_y, front_y


def build_surroundings(width: int, height: int, lamp_bright: bool = True, crater_depth: float = 1.0):
    chars = [[" " for _ in range(width)] for _ in range(height)]
    colors = [["" for _ in range(width)] for _ in range(height)]
    solid = [[False for _ in range(width)] for _ in range(height)]
    front_rim_map = [height for _ in range(width)]
    star_coords = []

    snowman_x = -0.32
    snowman_base_y = -0.14
    to_px, to_world, span_w, span_h = make_projector(width, height)

    def put(x: int, y: int, ch: str, col: str, is_solid: bool = False) -> None:
        if 0 <= x < width and 0 <= y < height:
            chars[y][x] = ch
            colors[y][x] = col
            if is_solid:
                solid[y][x] = True

    rng = random.Random(108)
    max_star_y = max(3, int(height * 0.38))
    star_count = max(50, (width * height) // 120)
    for _ in range(star_count):
        sx = rng.randint(1, width - 2)
        sy = rng.randint(1, max_star_y)
        glyph = rng.choice([".", "+"])
        put(sx, sy, glyph, rng.choice(COLORS["star"]))
        star_coords.append((sx, sy, glyph, rng.uniform(0.0, 6.28)))

    pines = [
        (-1.78, -0.36, 1.40, 0.45, 6),
        (-1.24, -0.45, 1.14, 0.37, 5),
        (1.72, -0.38, 1.34, 0.43, 6),
        (1.22, -0.50, 0.98, 0.33, 5),
    ]
    for px_c, base_y, tree_h, base_w, tiers in pines:
        trunk_top = base_y + tree_h * 0.22
        for y_i in range(22):
            ty = base_y + (y_i / 21.0) * (trunk_top - base_y)
            for x_i in range(-6, 7):
                ox = (x_i / 6.0) * 0.03
                sx, sy = to_px(px_c + ox, ty)
                put(sx, sy, "|", shade_pick(COLORS["wood"], 0.45 + 0.35 * (1.0 - abs(ox) / 0.035)), is_solid=True)

        foliage_bot = base_y + tree_h * 0.15
        foliage_top = base_y + tree_h
        for tier in range(tiers):
            t0, t1 = tier / tiers, (tier + 1.18) / tiers
            y0 = foliage_bot + t0 * (foliage_top - foliage_bot)
            y1 = foliage_bot + min(1.0, t1) * (foliage_top - foliage_bot)
            w0 = base_w * (1.0 - 0.72 * t0)
            w1 = max(0.03, base_w * (1.0 - 0.88 * t1))
            for r_i in range(18):
                f = r_i / 17.0
                wy = y0 + f * (y1 - y0)
                hw = w0 + f * (w1 - w0)
                steps = max(20, int(hw * width * 0.26))
                for c_i in range(-steps, steps + 1):
                    u = c_i / max(1, steps)
                    wx = px_c + u * hw * (1.0 + 0.12 * math.sin(u * 13.0 + tier * 1.9))
                    sx, sy = to_px(wx, wy)
                    light = 1.0 - 0.52 * abs(u)
                    if f > 0.62 or (abs(u) > 0.54 and (c_i + r_i) % 2 == 0):
                        put(sx, sy, char_pick(".:-=+*#%@", 0.6 + 0.4 * light), shade_pick(COLORS["pine_snow"], 0.6 + 0.4 * light), is_solid=True)
                    else:
                        put(sx, sy, char_pick(".:-=+*#%@", 0.25 + 0.65 * light), shade_pick(COLORS["pine"], 0.25 + 0.65 * light), is_solid=True)

    # Full-width snowpack extending smoothly to screen edges & bottom
    for sx in range(width):
        wx, _ = to_world(sx, 0)
        back_wy, front_wy = snow_profile(wx, snowman_x, crater_depth)
        _, back_sy = to_px(wx, back_wy)
        _, front_sy = to_px(wx, front_wy)
        back_sy = max(0, min(height - 1, back_sy))
        front_rim_map[sx] = max(0, min(height - 1, front_sy))
        for sy in range(back_sy, height):
            dt = (sy - back_sy) / max(1, height - back_sy)
            put(sx, sy, char_pick("@%#*+=-:.", 1.0 - 0.65 * dt), shade_pick(COLORS["snow"], 0.92 - 0.50 * dt), is_solid=True)

    post_x = 0.78
    post_bot_y, _ = snow_profile(post_x, snowman_x, crater_depth)
    post_top_y = 0.98
    _, top_sy = to_px(post_x, post_top_y)
    _, bot_sy = to_px(post_x, post_bot_y - 0.04)
    pole_sx, _ = to_px(post_x, 0.0)
    for sy in range(max(0, top_sy), min(height, bot_sy + 1)):
        for ox in (-1, 0, 1):
            put(pole_sx + ox, sy, "|", shade_pick(COLORS["lamp_post"], 0.65), is_solid=True)

    lamp_wx, lamp_wy = post_x - 0.55, 0.94
    for i in range(95):
        t = i / 94.0
        ang = t * math.pi
        ax = post_x - (1.0 - math.cos(ang)) * 0.275
        ay = post_top_y + math.sin(ang) * 0.175
        sx, sy = to_px(ax, ay)
        for oy in (-1, 0, 1):
            for ox in (-1, 0, 1):
                put(sx + ox, sy + oy, "=", shade_pick(COLORS["lamp_post"], 0.75), is_solid=True)

    hood_sx, hood_sy = to_px(lamp_wx, lamp_wy + 0.04)
    for oy in (-1, 0, 1):
        for xk in range(13):
            put(hood_sx - 6 + xk, hood_sy + oy, "#", shade_pick(COLORS["lamp_post"], 0.85), is_solid=True)

    bulb_sx, bulb_sy = to_px(lamp_wx, lamp_wy - 0.02)
    for oy in range(-4, 5):
        for ox in range(-9, 10):
            if (ox / 9.0) ** 2 + (oy / 4.0) ** 2 <= 1.0:
                put(bulb_sx + ox, bulb_sy + oy, "*", shade_pick(COLORS["lamp_glow"], 0.92), is_solid=True)

    if lamp_bright:
        for sy in range(max(0, bulb_sy - 5), min(height, bulb_sy + 30)):
            for sx in range(max(0, bulb_sx - 24), min(width, bulb_sx + 25)):
                if chars[sy][sx] == " ":
                    d = math.sqrt(((sx - bulb_sx) / 3.2) ** 2 + ((sy - bulb_sy) / 2.2) ** 2)
                    if d < 7.0 and ((sx + sy * 2) % 3 == 0):
                        put(sx, sy, ".", fg(228) if d < 3.2 else fg(178))

    return chars, colors, solid, (snowman_x, snowman_base_y, front_rim_map, star_coords, to_px)


def render_frame(base_chars, base_colors, base_solid, parts, spin_angle, y_offset, lamp_bright, geom_info, tick, wind):
    body_pts, left_arm_pts, right_arm_pts, scarf_tail_pts = parts
    height = len(base_chars)
    width = len(base_chars[0])
    chars = [row[:] for row in base_chars]
    colors = [row[:] for row in base_colors]
    solid = [row[:] for row in base_solid]

    snowman_x, snowman_base_y, front_rim_map, star_coords, to_px = geom_info

    for sx, sy, glyph, phase in star_coords:
        if 0 <= sy < height and 0 <= sx < width and chars[sy][sx] in (".", "+"):
            tw = 0.5 + 0.5 * math.sin(tick * 0.14 + phase)
            colors[sy][sx] = shade_pick(COLORS["star"], tw)

    bob = 0.012 * math.sin(tick * 0.08) if y_offset <= 0.01 else 0.0
    snowman_y = snowman_base_y + y_offset + bob
    sm_zbuf = [[-1e9 for _ in range(width)] for _ in range(height)]

    arm_sway_l = 0.045 * math.sin(tick * 0.09 + 0.4) + wind * 0.08
    arm_sway_r = 0.045 * math.sin(tick * 0.09 + 1.9) + wind * 0.08
    tail_sway = 0.032 * math.sin(tick * 0.12) + wind * 0.06

    def project_points(pts, mode="body"):
        for px, py, pz, char_set, pal_key, nx, ny, nz in pts:
            ax, ay, az = px, py, pz
            if mode == "left_arm":
                piv_x, piv_y = -0.23, 0.02
                dx, dy = ax - piv_x, ay - piv_y
                ca, sa = math.cos(arm_sway_l), math.sin(arm_sway_l)
                ax = piv_x + dx * ca - dy * sa
                ay = piv_y + dx * sa + dy * ca
            elif mode == "right_arm":
                piv_x, piv_y = 0.23, 0.02
                dx, dy = ax - piv_x, ay - piv_y
                ca, sa = math.cos(-arm_sway_r), math.sin(-arm_sway_r)
                ax = piv_x + dx * ca - dy * sa
                ay = piv_y + dx * sa + dy * ca
            elif mode == "scarf_tail":
                ax = ax + tail_sway * max(0.0, (0.18 - ay) * 4.0)
                az = az + 0.018 * math.cos(tick * 0.12)

            rx, ry, rz = rot_y(ax, ay, az, spin_angle)
            rnx, rny, rnz = rot_y(nx, ny, nz, spin_angle)
            z_cam = 3.8 - rz
            if z_cam <= 0.4:
                continue
            proj = 3.2 / z_cam
            sx, sy = to_px(snowman_x + rx * proj * 0.74, snowman_y + ry * proj * 0.74)
            for ox in (-1, 0, 1):
                tx = sx + ox
                if 0 <= tx < width and 0 <= sy < height and rz >= sm_zbuf[sy][tx]:
                    sm_zbuf[sy][tx] = rz
                    diff = max(0.0, rnx * (-0.25) + rny * 0.65 + rnz * 0.70)
                    val = clamp01((0.30 + 0.68 * diff) * (1.0 if lamp_bright else 0.78))
                    chars[sy][tx] = char_pick(char_set, val)
                    colors[sy][tx] = shade_pick(COLORS[pal_key], val)
                    solid[sy][tx] = True

    project_points(body_pts, "body")
    project_points(left_arm_pts, "left_arm")
    project_points(right_arm_pts, "right_arm")
    project_points(scarf_tail_pts, "scarf_tail")

    if y_offset <= 0.04:
        for sx in range(width):
            rim_sy = front_rim_map[sx]
            if 0 <= rim_sy < height:
                for sy in range(rim_sy, height):
                    if sm_zbuf[sy][sx] > -1e8 or chars[sy][sx] == " ":
                        dt = (sy - rim_sy) / max(1, height - rim_sy)
                        chars[sy][sx] = char_pick("@%#*+=-:.", 1.0 - 0.6 * dt)
                        colors[sy][sx] = shade_pick(COLORS["snow_rim"], 0.92 - 0.45 * dt)
                        solid[sy][sx] = True

    return chars, colors, solid


def get_full_terminal_size():
    cols, rows = shutil.get_terminal_size((180, 54))
    return max(60, cols - 1), max(24, rows - 2)


def main() -> None:
    width, height = get_full_terminal_size()
    lamp_bright = True
    spin_enabled = True
    spin_rate = 0.022
    spin_angle = 0.25
    snow_speed = 0.75
    snow_intensity = 1.00
    wind = 0.06
    drop_y = 0.0
    drop_vy = 0.0
    crater_depth = 1.0

    parts = build_snowman_parts()
    bg_chars, bg_colors, bg_solid, geom_info = build_surroundings(width, height, lamp_bright, crater_depth)

    max_flakes = 300
    two_pi = 2.0 * math.pi
    flakes = [
        [
            random.uniform(0, width - 1),
            random.uniform(0, height - 1),
            random.uniform(0.18, 0.36),
            random.uniform(0, two_pi),
            random.choice([".", "+", "*"]),
        ]
        for _ in range(max_flakes)
    ]

    keys = KeyReader()
    init_terminal()
    tick = 0

    try:
        while True:
            t_start = time.perf_counter()
            key = keys.poll()
            rebuild = False
            if key == "q":
                break
            elif key == "1":
                snow_speed, snow_intensity = 0.55, 0.70
            elif key == "2":
                snow_speed, snow_intensity = 1.05, 1.20
            elif key == "3":
                snow_speed, snow_intensity = 1.75, 2.00
            elif key in ("-", "_"):
                snow_speed = max(0.15, round(snow_speed - 0.15, 2))
            elif key in ("=", "+"):
                snow_speed = min(3.00, round(snow_speed + 0.15, 2))
            elif key == "k":
                snow_intensity = max(0.0, round(snow_intensity - 0.20, 2))
            elif key == "i":
                snow_intensity = min(2.50, round(snow_intensity + 0.20, 2))
            elif key in ("s", " "):
                spin_enabled = not spin_enabled
            elif key in ("<", ","):
                spin_rate = max(-0.08, round(spin_rate - 0.008, 3))
                spin_enabled = True
            elif key in (">", "."):
                spin_rate = min(0.08, round(spin_rate + 0.008, 3))
                spin_enabled = True
            elif key == "[":
                wind = max(-0.60, round(wind - 0.08, 2))
            elif key == "]":
                wind = min(0.60, round(wind + 0.08, 2))
            elif key == "l":
                lamp_bright = not lamp_bright
                rebuild = True
            elif key == "d":
                drop_y = 0.90
                drop_vy = 0.0
                crater_depth = 0.20
                rebuild = True
            elif key == "r":
                lamp_bright = True
                spin_enabled = True
                spin_rate = 0.022
                spin_angle = 0.25
                snow_speed = 0.75
                snow_intensity = 1.00
                wind = 0.06
                drop_y = 0.0
                drop_vy = 0.0
                crater_depth = 1.0
                rebuild = True

            if drop_y > 0.0 or abs(drop_vy) > 1e-4 or crater_depth < 0.999:
                drop_vy -= 0.03
                drop_y += drop_vy
                if drop_y <= 0.0:
                    impact = min(1.0, abs(drop_vy) * 4.5)
                    drop_y = 0.0
                    crater_depth = min(1.18, crater_depth + impact * 0.75)
                    drop_vy = -drop_vy * 0.18 if abs(drop_vy) > 0.04 else 0.0
                    rebuild = True
                if drop_y == 0.0 and abs(crater_depth - 1.0) > 0.005:
                    crater_depth += (1.0 - crater_depth) * 0.18
                    rebuild = True

            cur_w, cur_h = get_full_terminal_size()
            if (cur_w, cur_h) != (width, height):
                width, height = cur_w, cur_h
                sys.stdout.write("\x1b[2J")
                rebuild = True

            if rebuild:
                bg_chars, bg_colors, bg_solid, geom_info = build_surroundings(width, height, lamp_bright, crater_depth)

            if spin_enabled:
                spin_angle = (spin_angle + spin_rate) % two_pi

            frame_chars, frame_colors, frame_solid = render_frame(
                bg_chars, bg_colors, bg_solid, parts, spin_angle, drop_y, lamp_bright, geom_info, tick, wind
            )

            active_flakes = min(len(flakes), int(len(flakes) * min(1.0, snow_intensity / 1.5)))
            if snow_intensity > 0.0:
                for idx_f, f in enumerate(flakes):
                    fx, fy, base_vy, phase, glyph = f
                    ny = fy + base_vy * snow_speed
                    nx = (fx + wind * 1.8 + math.sin(tick * 0.06 + phase) * 0.18) % width
                    ix, iy = int(nx) % width, int(ny)
                    if (0 <= iy < height and frame_solid[iy][ix]) or ny >= height - 1:
                        nx = random.uniform(0, width - 1)
                        ny = 0.0
                    f[0], f[1] = nx, ny

                    if idx_f < active_flakes:
                        dx, dy = int(nx) % width, int(ny)
                        if 0 <= dy < height and frame_chars[dy][dx] in (" ", "."):
                            frame_chars[dy][dx] = glyph
                            frame_colors[dy][dx] = random.choice(COLORS["flake"])

            lines = []
            for r in range(height):
                row_c = frame_chars[r]
                row_col = frame_colors[r]
                parts_out = []
                last_col = None
                for c in range(width):
                    ch = row_c[c]
                    if ch == " ":
                        if last_col is not None:
                            parts_out.append(RESET)
                            last_col = None
                        parts_out.append(" ")
                    else:
                        col = row_col[c]
                        if col != last_col:
                            parts_out.append(col)
                            last_col = col
                        parts_out.append(ch)
                if last_col is not None:
                    parts_out.append(RESET)
                lines.append("".join(parts_out))

            hud = (
                f"{fg(244)}Grid:{width}x{height}  [s] Spin:{'On' if spin_enabled else 'Off'} [<>/]  "
                f"[-/=] Spd:{snow_speed:.2f}  [k/i] Int:{snow_intensity:.2f}  "
                f"[[/]] Wind:{wind:+.2f}  [d] Drop  [l] Lamp  [r] Reset  [q] Quit{RESET}"
            )
            clear_cursor()
            sys.stdout.write("\n".join(lines) + "\n" + hud)
            sys.stdout.flush()

            tick += 1
            elapsed = time.perf_counter() - t_start
            time.sleep(max(0.015, 0.05 - elapsed))
    except KeyboardInterrupt:
        pass
    finally:
        keys.close()
        restore_terminal()


if __name__ == "__main__":
    main()