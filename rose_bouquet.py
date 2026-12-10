import math
import os
import shutil
import sys
import time
import numpy as np

RESET = "\x1b[0m"
CLEAR_LINE = "\x1b[2K"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
HOME_CURSOR = "\x1b[H"
BG_DARK = "\x1b[48;2;7;7;10m"

CHAR_ASPECT = 0.50          # standard terminal character width/height ratio
REEL_ASPECT = 9.0 / 16.0    # Instagram Reel 9:16 vertical aspect ratio
FPS = 30.0
FRAME_DELAY = 1.0 / FPS
TAU = 2.0 * math.pi
PETAL_PHRASE = "I love you "

APPEAR_DURATION = 11.0      # very slow bottom-to-top reveal (seconds)
HOLD_DURATION = 10.0        # wait 10 seconds after fully appearing
DISPERSE_DURATION = 4.5     # turn into mist and disperse smoothly

# Fixed top-left-front light source in view space
_lx, _ly, _lz = -0.72, 0.60, 0.35
_ln = math.sqrt(_lx * _lx + _ly * _ly + _lz * _lz)
LIGHT_DIR = np.array([_lx / _ln, _ly / _ln, _lz / _ln], dtype=np.float64)


def fg_rgb(r: int, g: int, b: int) -> str:
    return f"\x1b[38;2;{max(0, min(255, r))};{max(0, min(255, g))};{max(0, min(255, b))}m"


def sample_ramp(ramp, val: float) -> str:
    idx = int(np.clip(val, 0.0, 0.9999) * len(ramp))
    r, g, b = ramp[idx]
    return fg_rgb(r, g, b)


ROSE_RAMP = [
    (32, 3, 10),
    (78, 7, 21),
    (132, 13, 35),
    (186, 23, 56),
    (226, 50, 94),
    (246, 110, 146),
    (255, 182, 204),
    (255, 240, 246),
]

WRAP_RAMP = [
    (44, 11, 25),
    (86, 21, 50),
    (136, 38, 80),
    (184, 60, 114),
    (222, 94, 150),
    (248, 148, 188),
    (255, 208, 228),
]

GOLD_RIBBON_RAMP = [
    (96, 66, 10),
    (148, 106, 16),
    (198, 148, 24),
    (234, 186, 44),
    (252, 218, 84),
    (255, 244, 168),
]

GREEN_RAMP = [
    (8, 28, 12),
    (18, 56, 22),
    (32, 94, 35),
    (54, 138, 52),
    (84, 180, 76),
]

SNOW_RAMP = [
    (135, 145, 165),
    (185, 195, 215),
    (225, 232, 245),
    (250, 252, 255),
]

MAGIC_RAMP = [
    (125, 75, 165),
    (195, 115, 205),
    (250, 165, 210),
    (255, 215, 150),
    (255, 250, 225),
]

MIST_RAMP = [
    (48, 36, 66),
    (88, 62, 108),
    (138, 94, 142),
    (186, 136, 174),
    (222, 186, 206),
]


def init_terminal() -> None:
    if os.name == "nt":
        os.system("")
    sys.stdout.write(f"{HIDE_CURSOR}{BG_DARK}\x1b[2J{HOME_CURSOR}")
    sys.stdout.flush()


def restore_terminal() -> None:
    sys.stdout.write(f"{SHOW_CURSOR}{RESET}\n")
    sys.stdout.flush()


class KeyPoll:
    def __init__(self):
        self.is_win = os.name == "nt"
        self.fd = None
        self.old = None
        if not self.is_win and sys.stdin.isatty():
            import termios
            import tty

            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)

    def poll(self) -> str:
        if self.is_win:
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
        if not self.is_win and self.fd is not None and self.old is not None:
            import termios

            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)


def get_term_size():
    cols, rows = shutil.get_terminal_size((116, 46))
    return max(40, cols - 1), max(24, rows - 2)


def get_reel_bounds(w: int, h: int):
    max_vis_w = w * CHAR_ASPECT
    max_vis_h = float(h)

    if max_vis_w / max_vis_h > REEL_ASPECT:
        vis_h = max_vis_h
        vis_w = vis_h * REEL_ASPECT
    else:
        vis_w = max_vis_w
        vis_h = vis_w / REEL_ASPECT

    reel_cols = max(18, int(round(vis_w / CHAR_ASPECT)))
    reel_rows = max(20, int(round(vis_h)))
    reel_cols = min(reel_cols, w)
    reel_rows = min(reel_rows, h)

    left = (w - reel_cols) // 2
    top = (h - reel_rows) // 2
    return left, top, reel_cols, reel_rows


def norm3(x: float, y: float, z: float):
    n = math.sqrt(x * x + y * y + z * z) + 1e-8
    return x / n, y / n, z / n


def stamp_centered(chars, colors, text: str, row_idx: int, col_center: int, col_str: str) -> None:
    h, w = chars.shape
    if not (0 <= row_idx < h):
        return
    start_c = col_center - len(text) // 2
    for i, ch in enumerate(text):
        cc = start_c + i
        if 0 <= cc < w and ch != " ":
            chars[row_idx, cc] = ch
            colors[row_idx, cc] = col_str


def build_bouquet():
    waist_y = -0.15
    wrap_bottom_y = -0.36

    rose_specs = [
        (0.00, 0.25, 0.22, 0.160),
        (-0.22, 0.21, 0.15, 0.148),
        (0.22, 0.21, 0.15, 0.148),
        (-0.14, 0.37, 0.08, 0.142),
        (0.14, 0.37, 0.08, 0.142),
        (-0.19, 0.06, 0.16, 0.144),
        (0.19, 0.06, 0.16, 0.144),
        (0.00, 0.43, 0.04, 0.136),
        (0.00, 0.25, -0.22, 0.156),
        (-0.22, 0.21, -0.15, 0.146),
        (0.22, 0.21, -0.15, 0.146),
        (-0.19, 0.07, -0.16, 0.142),
        (0.19, 0.07, -0.16, 0.142),
    ]

    px_list, py_list, pz_list = [], [], []
    nx_list, ny_list, nz_list = [], [], []
    kind_list, ch_list, ao_list = [], [], []
    rib_flutter_list = []

    phrase_len = len(PETAL_PHRASE)

    for r_idx, (cx, cy, cz, rad) in enumerate(rose_specs):
        hnx, hny, hnz = norm3(cx * 0.90, (cy - 0.14) * 0.85, cz * 0.90 + 0.08)

        if abs(hny) < 0.9:
            rx, ry, rz = 0.0, 1.0, 0.0
        else:
            rx, ry, rz = 1.0, 0.0, 0.0
        ux, uy, uz = norm3(ry * hnz - rz * hny, rz * hnx - rx * hnz, rx * hny - ry * hnx)
        bx, by, bz = norm3(hny * uz - hnz * uy, hnz * ux - hnx * uz, hnx * uy - hny * ux)

        for s_i in range(24):
            f_s = s_i / 23.0
            theta = s_i * 0.64 + r_idx * 1.1
            r_sp = 0.003 + f_s * (rad * 0.19)
            z_sp = 0.050 - 0.020 * f_s
            sx = cx + (ux * math.cos(theta) + bx * math.sin(theta)) * r_sp + hnx * z_sp
            sy = cy + (uy * math.cos(theta) + by * math.sin(theta)) * r_sp + hny * z_sp
            sz = cz + (uz * math.cos(theta) + bz * math.sin(theta)) * r_sp + hnz * z_sp

            snx, sny, snz = norm3(
                ux * math.cos(theta) * 0.75 + bx * math.sin(theta) * 0.75 + hnx * 0.4,
                uy * math.cos(theta) * 0.75 + by * math.sin(theta) * 0.75 + hny * 0.4,
                uz * math.cos(theta) * 0.75 + bz * math.sin(theta) * 0.75 + hnz * 0.4,
            )
            px_list.append(sx)
            py_list.append(sy)
            pz_list.append(sz)
            nx_list.append(snx)
            ny_list.append(sny)
            nz_list.append(snz)
            kind_list.append(0)
            ch_list.append(ord(PETAL_PHRASE[(r_idx * 5 + s_i) % phrase_len] if s_i % 3 == 0 else "#"))
            ao_list.append(0.18 + 0.24 * f_s)
            rib_flutter_list.append(0.0)

        n_petals = 7
        n_rings = 6
        for ring in range(1, n_rings + 1):
            u = ring / n_rings
            r_ring = rad * (0.22 + 0.78 * u)
            arc_half = 0.44 * (1.0 - 0.10 * u)
            stagger = 0.24 * (ring % 2)

            for p in range(n_petals):
                p_base = (p / n_petals) * TAU + r_idx * 0.77 + stagger
                phrase_offset = (r_idx * 7 + p * 5 + ring * 3) % phrase_len

                steps = 11
                for k in range(steps):
                    fs = (k / (steps - 1)) * 2.0 - 1.0
                    if abs(fs) > 0.94:
                        continue

                    ang = p_base + fs * arc_half + u * 0.55
                    cup = 0.028 * u * math.cos(fs * math.pi * 0.5)
                    recurve = -0.014 * (u ** 2.4) * (fs ** 2)
                    depth = (1.0 - u * 0.50) * 0.048 + cup * 0.35 + recurve

                    dir_x = ux * math.cos(ang) + bx * math.sin(ang)
                    dir_y = uy * math.cos(ang) + by * math.sin(ang)
                    dir_z = uz * math.cos(ang) + bz * math.sin(ang)

                    x = cx + dir_x * r_ring + bx * cup + hnx * depth
                    y = cy + dir_y * r_ring + by * cup + hny * depth
                    z = cz + dir_z * r_ring + bz * cup + hnz * depth

                    curl = 0.45 - 0.85 * u
                    crease_n = -fs * 0.50
                    nnx, nny, nnz = norm3(
                        dir_x * (0.35 + 0.55 * u) + hnx * 0.75 + bx * crease_n,
                        dir_y * (0.35 + 0.55 * u) + hny * 0.75 + by * crease_n + by * curl,
                        dir_z * (0.35 + 0.55 * u) + hnz * 0.75 + bz * crease_n,
                    )

                    ch_raw = PETAL_PHRASE[(phrase_offset + k) % phrase_len]
                    if ch_raw == " ":
                        ch_raw = "+" if (ring + p + k) % 2 == 0 else "*"

                    crease_ao = 0.58 + 0.42 * math.cos(fs * math.pi * 0.85)
                    ring_ao = 0.40 + 0.60 * u
                    ao = float(np.clip(crease_ao * ring_ao, 0.20, 1.0))

                    px_list.append(x)
                    py_list.append(y)
                    pz_list.append(z)
                    nx_list.append(nnx)
                    ny_list.append(nny)
                    nz_list.append(nnz)
                    kind_list.append(0)
                    ch_list.append(ord(ch_raw))
                    ao_list.append(ao)
                    rib_flutter_list.append(0.0)

        wx_t = cx * 0.15
        wz_t = cz * 0.15
        for k in range(15):
            u = k / 14.0
            sx = (1.0 - u) * cx + u * wx_t + 0.012 * math.sin(u * math.pi + r_idx)
            sy = (1.0 - u) * (cy - 0.06) + u * waist_y
            sz = (1.0 - u) * cz + u * wz_t
            sch = "|" if abs(cx - wx_t) < 0.05 else ("/" if cx > wx_t else "\\")
            snx, sny, snz = norm3(-0.35, 0.25, 0.90)
            px_list.append(sx)
            py_list.append(sy)
            pz_list.append(sz)
            nx_list.append(snx)
            ny_list.append(sny)
            nz_list.append(snz)
            kind_list.append(1)
            ch_list.append(ord(sch))
            ao_list.append(0.42 + 0.45 * (1.0 - u))
            rib_flutter_list.append(0.0)

    n_leaves = 12
    for l_i in range(n_leaves):
        ang_l = (l_i / n_leaves) * TAU
        ax = 0.34 * math.cos(ang_l)
        az = 0.34 * math.sin(ang_l)
        ay = 0.06 + 0.06 * math.sin(l_i * 1.7)
        dx_s = math.cos(ang_l)
        dz_s = math.sin(ang_l)
        for step in range(1, 8):
            u = step / 7.0
            lx = ax + dx_s * u * 0.11
            ly = ay + math.sin(u * math.pi) * 0.030 - u * 0.012
            lz = az + dz_s * u * 0.11
            lch = "&" if step == 7 else ("~" if step % 2 == 0 else "/")
            lnx, lny, lnz = norm3(-0.35 * dx_s, 0.55, 0.76 - 0.3 * dz_s)
            px_list.append(lx)
            py_list.append(ly)
            pz_list.append(lz)
            nx_list.append(lnx)
            ny_list.append(lny)
            nz_list.append(lnz)
            kind_list.append(1)
            ch_list.append(ord(lch))
            ao_list.append(0.50 + 0.45 * u)
            rib_flutter_list.append(0.0)

    n_collar = 24
    for pl in range(n_collar):
        ang_c = (pl / n_collar) * TAU
        for r_step in range(16):
            u = r_step / 15.0
            rad_c = 0.09 + u * 0.35
            pleat_phase = pl * 2.5 + u * 4.5
            pleat = math.sin(pleat_phase)
            d_pleat = math.cos(pleat_phase)

            wx = math.cos(ang_c) * rad_c + 0.020 * pleat
            wz = math.sin(ang_c) * rad_c + 0.020 * d_pleat
            wy = waist_y + u * (0.28 - 0.08 * abs(math.cos(ang_c)))

            if u > 0.90:
                wch = "/" if wx < 0 else "\\"
            elif abs(pleat) > 0.78:
                wch = "/" if d_pleat > 0 else "\\"
            else:
                wch = "#" if pleat > 0.25 else ("%" if u > 0.45 else "+")

            nnx, nny, nnz = norm3(math.cos(ang_c) * 0.65 + d_pleat * 0.45, 0.35 * (1.0 - u), math.sin(ang_c) * 0.65)
            ao = float(np.clip((0.36 + 0.64 * u) * (0.64 + 0.36 * (0.5 + 0.5 * pleat)), 0.22, 1.0))

            px_list.append(wx)
            py_list.append(wy)
            pz_list.append(wz)
            nx_list.append(nnx)
            ny_list.append(nny)
            nz_list.append(nnz)
            kind_list.append(2)
            ch_list.append(ord(wch))
            ao_list.append(ao)
            rib_flutter_list.append(0.0)

    for r_i in range(14):
        u = r_i / 13.0
        wy = waist_y - u * (waist_y - wrap_bottom_y)
        rad_s = 0.085 + (u ** 1.08) * 0.125
        for c_i in range(36):
            ang_s = (c_i / 36.0) * TAU
            wx = rad_s * math.cos(ang_s)
            wz = rad_s * math.sin(ang_s)
            fold_phase = (ang_s * 3.0 + u * 3.5)
            fold = math.sin(fold_phase)
            d_fold = math.cos(fold_phase)
            if abs(fold) > 0.80:
                wch = "/" if d_fold > 0 else "\\"
            else:
                wch = "#" if fold > 0.25 else ("%" if u > 0.45 else "+")

            nnx, nny, nnz = norm3(math.cos(ang_s) + d_fold * 0.35, -0.18, math.sin(ang_s))
            ao = float(np.clip(0.45 + 0.55 * (0.5 + 0.5 * fold), 0.25, 1.0))

            px_list.append(wx)
            py_list.append(wy)
            pz_list.append(wz)
            nx_list.append(nnx)
            ny_list.append(nny)
            nz_list.append(nnz)
            kind_list.append(2)
            ch_list.append(ord(wch))
            ao_list.append(ao)
            rib_flutter_list.append(0.0)

    # Golden ribbon band around waist
    for k in range(44):
        ang_r = (k / 44.0) * TAU
        rx = 0.098 * math.cos(ang_r)
        ry = waist_y + 0.01 * math.sin(ang_r * 2.0)
        rz = 0.098 * math.sin(ang_r)
        nnx, nny, nnz = norm3(math.cos(ang_r), 0.25, math.sin(ang_r))
        px_list.append(rx)
        py_list.append(ry)
        pz_list.append(rz)
        nx_list.append(nnx)
        ny_list.append(nny)
        nz_list.append(nnz)
        kind_list.append(3)
        ch_list.append(ord("="))
        ao_list.append(0.88)
        rib_flutter_list.append(0.15)

    # Golden bow loops + flowing side ribbon tails flying outward on left & right
    for side in (-1.0, 1.0):
        for k in range(13):
            f = k / 12.0
            bx = side * (0.015 + 0.085 * math.sin(f * math.pi))
            by = waist_y - 0.022 + 0.026 * math.cos(f * math.pi)
            bz = 0.11 + 0.025 * math.sin(f * math.pi)
            nnx, nny, nnz = norm3(side * 0.45, 0.45, 0.77)
            px_list.append(bx)
            py_list.append(by)
            pz_list.append(bz)
            nx_list.append(nnx)
            ny_list.append(nny)
            nz_list.append(nnz)
            kind_list.append(3)
            ch_list.append(ord("&" if f > 0.5 else "%"))
            ao_list.append(0.95)
            rib_flutter_list.append(0.35 + 0.35 * math.sin(f * math.pi))

        for t_step in range(1, 20):
            u = t_step / 19.0
            tx = side * (0.03 + u * 0.26)
            ty = waist_y - 0.035 - u * 0.14 + 0.025 * math.sin(u * math.pi * 1.4)
            tz = 0.10 + u * 0.05 * math.sin(u * math.pi)
            tch = "~" if t_step % 3 == 0 else ("/" if side > 0 else "\\")
            nnx, nny, nnz = norm3(side * 0.35, 0.45, 0.82)
            px_list.append(tx)
            py_list.append(ty)
            pz_list.append(tz)
            nx_list.append(nnx)
            ny_list.append(nny)
            nz_list.append(nnz)
            kind_list.append(3)
            ch_list.append(ord(tch))
            ao_list.append(0.75 + 0.25 * (1.0 - 0.4 * u))
            rib_flutter_list.append(0.25 + 0.95 * (u ** 1.25))

    px_arr = np.array(px_list, dtype=np.float64)
    py_arr = np.array(py_list, dtype=np.float64)
    pz_arr = np.array(pz_list, dtype=np.float64)
    pnx_arr = np.array(nx_list, dtype=np.float64)
    pny_arr = np.array(ny_list, dtype=np.float64)
    pnz_arr = np.array(nz_list, dtype=np.float64)
    flut_arr = np.array(rib_flutter_list, dtype=np.float64)

    y_min = float(np.min(py_arr))
    y_max = float(np.max(py_arr))
    y_norm = np.clip((py_arr - y_min) / max(1e-6, y_max - y_min), 0.0, 1.0)

    ripple_up = 0.035 * np.sin(px_arr * 14.0 + pz_arr * 10.0)
    reveal_t = np.clip(y_norm * 0.85 + ripple_up, 0.0, 0.87)

    # Top-down + gentle swirl threshold for mist dissolution
    ripple_down = 0.05 * np.sin(px_arr * 12.0 - pz_arr * 9.0)
    dissolve_t = np.clip((1.0 - y_norm) * 0.78 + ripple_down, 0.0, 0.82)

    # Deterministic outward mist drift directions for each point
    n_pts = len(px_arr)
    idx_arr = np.arange(n_pts, dtype=np.float64)
    drift_ang = idx_arr * 2.3999632 + px_arr * 5.0
    mist_vx = np.cos(drift_ang) * (0.12 + 0.14 * ((idx_arr * 7) % 11) / 10.0)
    mist_vy = 0.06 + 0.16 * ((idx_arr * 13) % 17) / 16.0
    mist_vz = np.sin(drift_ang) * (0.10 + 0.10 * ((idx_arr * 3) % 7) / 6.0)

    return (
        px_arr,
        py_arr,
        pz_arr,
        pnx_arr,
        pny_arr,
        pnz_arr,
        np.array(kind_list, dtype=np.int32),
        np.array(ch_list, dtype=np.int32),
        np.array(ao_list, dtype=np.float64),
        reveal_t,
        flut_arr,
        dissolve_t,
        mist_vx,
        mist_vy,
        mist_vz,
    )


def render_frame(t: float, w: int, h: int, model, snow_seeds, magic_motes):
    (
        px,
        py,
        pz,
        pnx,
        pny,
        pnz,
        p_kind,
        p_ch,
        p_ao,
        p_reveal,
        p_flut,
        p_dissolve,
        mist_vx,
        mist_vy,
        mist_vz,
    ) = model

    chars = np.full((h, w), " ", dtype="<U2")
    colors = np.full((h, w), "", dtype="<U24")
    zbuf = np.full((h, w), -1e9, dtype=np.float64)

    cols = np.arange(w)[None, :]
    rows = np.arange(h)[:, None]

    # Twinkling background stars across full screen
    star_mask = ((rows * 197 + cols * 61) % 89) == 0
    tw = 0.5 + 0.5 * np.sin(t * 2.5 + rows * 0.41 + cols * 0.67)
    s_glyph = np.where(tw > 0.80, "+", ".")
    ys, xs = np.where(star_mask)
    for y, x in zip(ys, xs):
        lum = int(105 + float(tw[y, x]) * 115)
        chars[y, x] = str(s_glyph[y, x])
        colors[y, x] = fg_rgb(lum, int(lum * 0.96), min(255, int(lum * 1.04)))

    # 9:16 Instagram Reel viewport bounds
    r_left, r_top, r_cols, r_rows = get_reel_bounds(w, h)
    r_right = r_left + r_cols
    r_bottom = r_top + r_rows

    # Fixed top-left directional light + shadows
    ndotl = pnx * LIGHT_DIR[0] + pny * LIGHT_DIR[1] + pnz * LIGHT_DIR[2]
    diffuse = np.clip(ndotl, 0.0, 1.0)
    wrapped = np.clip((ndotl + 0.38) / 1.38, 0.0, 1.0)
    shadow_factor = np.clip(0.22 + 0.78 * (wrapped ** 1.40) * p_ao, 0.04, 1.0)
    spec = np.where((p_kind == 0) & (diffuse > 0.82) & (p_ao > 0.75), 0.16, 0.0)
    base_shade = np.clip(shadow_factor + spec, 0.0, 1.0)

    # Timeline phases:
    # [0, APPEAR_DURATION]: very slow bottom-to-top rise
    # [APPEAR_DURATION, APPEAR_DURATION + HOLD_DURATION]: 10s enchanted hold
    # [APPEAR_DURATION + HOLD_DURATION, ...]: turn into mist & disperse
    disperse_start = APPEAR_DURATION + HOLD_DURATION

    raw_rise = min(1.0, t / APPEAR_DURATION)
    rise_prog = raw_rise ** 1.15

    raw_disp = max(0.0, min(1.0, (t - disperse_start) / DISPERSE_DURATION))
    disp_prog = raw_disp ** 1.25

    cam_dist = 2.2
    vis_w = max(1.0, r_cols * CHAR_ASPECT)
    vis_h = max(1.0, float(r_rows))
    scale = min(vis_w / 1.15, vis_h / 1.85)

    center_x = r_left + r_cols * 0.5
    center_y = r_top + r_rows * 0.48

    local_alpha = np.clip((rise_prog - p_reveal) / 0.12, 0.0, 1.0)
    lift = (1.0 - local_alpha) ** 1.6

    # How far each point has entered the mist & dispersal stage (0.0 = solid, 1.0 = dispersed away)
    mist_prog = np.clip((disp_prog - p_dissolve) / 0.18, 0.0, 1.0)
    still_solid = mist_prog < 0.98

    # Gentle breeze fluttering on golden ribbon tails & bow loops
    breeze_x = p_flut * 0.022 * np.sin(t * 3.1 - py * 9.0 + np.sign(px) * 1.1)
    breeze_y = p_flut * 0.028 * np.cos(t * 2.6 - np.abs(px) * 11.0)

    # Mist expansion & upward/outward drift as points turn into mist
    swirl_m = mist_prog * 1.15
    cm, sm = np.cos(swirl_m), np.sin(swirl_m)
    rot_x = px * cm - (py - 0.08) * sm
    rot_y = 0.08 + px * sm + (py - 0.08) * cm

    anim_x = (1.0 - mist_prog) * (px + breeze_x) + mist_prog * (
        rot_x + mist_vx * (mist_prog ** 1.3) * 1.6 + 0.04 * np.sin(t * 2.2 + py * 8.0)
    )
    anim_y = (1.0 - mist_prog) * (
        py - lift * 0.14 + 0.015 * lift * np.sin(px * 12.0 + t * 3.0) + breeze_y
    ) + mist_prog * (
        rot_y + mist_vy * (mist_prog ** 1.2) * 1.4
    )
    anim_z = pz + mist_prog * mist_vz * (mist_prog ** 1.2)

    persp = cam_dist / np.maximum(0.6, cam_dist - anim_z)
    wx_f = anim_x * persp
    wy_f = anim_y * persp
    sx = (center_x + (wx_f * scale) / CHAR_ASPECT).astype(np.int32)
    sy = (center_y - (wy_f * scale)).astype(np.int32)

    visible = (
        (local_alpha > 0.03)
        & still_solid
        & (sx >= r_left)
        & (sx < r_right)
        & (sy >= r_top)
        & (sy < r_bottom)
    )
    idxs = np.where(visible)[0]
    order = idxs[np.argsort(anim_z[idxs])]

    ambient_wave_y = -0.45 + ((t * 0.35) % 1.35)

    for i in order:
        x_i = int(sx[i])
        y_i = int(sy[i])
        z_i = float(anim_z[i])
        if z_i < zbuf[y_i, x_i]:
            continue
        zbuf[y_i, x_i] = z_i

        a_i = float(local_alpha[i])
        m_i = float(mist_prog[i])
        k_i = int(p_kind[i])
        sh_val = float(base_shade[i]) * (0.28 + 0.72 * a_i)

        # Turn into soft mist as m_i rises toward 1.0
        if m_i > 0.04:
            mist_fade = max(0.0, 1.0 - m_i)
            if mist_fade < 0.06:
                continue
            if m_i > 0.55:
                m_ch = "." if (i + int(t * 7)) % 2 == 0 else ":"
            elif m_i > 0.25:
                m_ch = "~" if (i * 3) % 2 == 0 else "."
            else:
                m_ch = "~" if (i + int(t * 11)) % 3 == 0 else chr(int(p_ch[i]))
            m_val = mist_fade * (0.55 + 0.45 * math.sin(t * 3.5 + i * 0.7))
            chars[y_i, x_i] = m_ch
            colors[y_i, x_i] = sample_ramp(MIST_RAMP, m_val)
            continue

        ch_str = chr(int(p_ch[i]))
        edge_glow = math.exp(-(((a_i - 0.36) / 0.20) ** 2))
        wave_dist = abs(float(py[i]) - ambient_wave_y)
        ongoing_shimmer = math.exp(-((wave_dist / 0.065) ** 2)) * (
            0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * 5.0 + i))
        )

        if edge_glow > 0.42 and ((i * 17 + int(t * 20)) % 5 == 0):
            chars[y_i, x_i] = "*" if edge_glow > 0.70 else "+"
            colors[y_i, x_i] = sample_ramp(MAGIC_RAMP, min(0.99, 0.58 + 0.40 * edge_glow))
            continue

        if raw_rise >= 1.0 and raw_disp <= 0.0 and ongoing_shimmer > 0.52 and ((i * 13 + int(t * 16)) % 9 == 0):
            chars[y_i, x_i] = "*" if ongoing_shimmer > 0.76 else "."
            colors[y_i, x_i] = sample_ramp(MAGIC_RAMP, min(0.99, 0.55 + 0.42 * ongoing_shimmer))
            continue

        if k_i == 0:
            col = sample_ramp(ROSE_RAMP, sh_val)
        elif k_i == 1:
            col = sample_ramp(GREEN_RAMP, sh_val)
        elif k_i == 2:
            col = sample_ramp(WRAP_RAMP, sh_val)
        else:
            col = sample_ramp(GOLD_RIBBON_RAMP, min(1.0, sh_val * 1.12))

        chars[y_i, x_i] = ch_str
        colors[y_i, x_i] = col

    # Magic sparkles & drifting mist wisps
    magic_active = 0
    for m_x0, m_y0, m_rad, m_speed, m_phase, m_glyph in magic_motes:
        if raw_rise < 1.0:
            front_y = -0.38 + rise_prog * 0.88
            my_w = m_y0 * 0.45 + (front_y - (-0.38)) * 0.75 + 0.03 * math.sin(t * 2.5 + m_phase)
            mx_w = m_x0 * 0.75 + m_rad * math.cos(t * m_speed + m_phase)
            m_lum = 0.52 + 0.48 * (0.5 + 0.5 * math.sin(t * 4.5 + m_phase))
            s_ch = "*" if m_glyph == 0 else ("+" if m_glyph == 1 else ".")
            ramp_use = MAGIC_RAMP
        elif raw_disp <= 0.0:
            drift_y = ((t * 0.14) + (m_phase / TAU)) % 1.0
            my_w = -0.35 + drift_y * 0.88
            mx_w = m_x0 * 0.75 + m_rad * math.sin(t * m_speed * 0.6 + m_phase + drift_y * 3.0)
            edge_fade = math.sin(drift_y * math.pi)
            m_lum = (0.35 + 0.55 * (0.5 + 0.5 * math.sin(t * 3.8 + m_phase))) * edge_fade
            s_ch = "*" if m_glyph == 0 else ("+" if m_glyph == 1 else ".")
            ramp_use = MAGIC_RAMP
        else:
            # Expanding, drifting mist wisps dispersing outward
            mx_w = m_x0 * (1.0 + 0.9 * raw_disp) + 0.14 * raw_disp * math.cos(t * 1.7 + m_phase)
            my_w = m_y0 + 0.28 * raw_disp + 0.06 * math.sin(t * 2.0 + m_phase)
            m_lum = max(0.0, (1.0 - raw_disp) * 0.75)
            s_ch = "~" if m_glyph == 0 else ("." if m_glyph == 1 else ":")
            ramp_use = MIST_RAMP

        mx_px = int(center_x + ((mx_w * scale) / CHAR_ASPECT))
        my_px = int(center_y - (my_w * scale))
        if (
            r_left <= mx_px < r_right
            and r_top <= my_px < r_bottom
            and m_lum > 0.08
            and zbuf[my_px, mx_px] < 0.22
        ):
            chars[my_px, mx_px] = s_ch
            colors[my_px, mx_px] = sample_ramp(ramp_use, m_lum)
            magic_active += 1

    # Slow snow falling from above with gentle drift
    snow_active = 0
    for base_x, phase, speed, amp, glyph_id in snow_seeds:
        fall_prog = ((t * speed) + phase) % 1.0
        sy_f_pos = fall_prog * (h + 1) - 1.0
        sx_f_pos = (
            base_x * w
            + amp * math.sin(t * 0.85 + phase * TAU + fall_prog * 4.2)
            + 0.03 * w * math.sin(t * 0.3 + phase * 2.5)
        ) % max(1, w)

        ix = int(sx_f_pos)
        iy = int(sy_f_pos)
        if 0 <= ix < w and 0 <= iy < h and zbuf[iy, ix] < 0.25:
            s_ch = "*" if glyph_id == 0 else ("+" if glyph_id == 1 else ".")
            s_col = sample_ramp(SNOW_RAMP, 0.55 + 0.45 * math.sin(t * 1.9 + phase * 4.5))
            chars[iy, ix] = s_ch
            colors[iy, ix] = s_col
            snow_active += 1

    # "FOR YOU <3" centered below the bouquet inside the 9:16 Reel frame, fading into mist at the end
    bot_px_y = int(center_y - (-0.36 * scale))
    msg_row = min(r_bottom - 2, max(r_top + 1, bot_px_y + 2))
    msg_in = min(1.0, max(0.0, t / 2.2))
    msg_out = max(0.0, 1.0 - max(0.0, (t - (disperse_start + DISPERSE_DURATION * 0.45)) / (DISPERSE_DURATION * 0.55)))
    msg_fade = msg_in * msg_out
    if msg_fade > 0.02:
        pulse_m = (0.74 + 0.26 * math.sin(t * 3.4)) * (0.35 + 0.65 * msg_fade)
        stamp_centered(
            chars,
            colors,
            "FOR YOU <3",
            msg_row,
            r_left + r_cols // 2,
            sample_ramp(ROSE_RAMP, pulse_m),
        )

    out_lines = []
    for r in range(h):
        row_c = chars[r]
        row_col = colors[r]
        parts = [BG_DARK]
        cur_col = ""
        for c in range(w):
            ch = str(row_c[c])
            if ch == " ":
                if cur_col:
                    parts.append(BG_DARK)
                    cur_col = ""
                parts.append(" ")
            else:
                col = str(row_col[c])
                if col != cur_col:
                    parts.append(col)
                    cur_col = col
                parts.append(ch)
        parts.append(RESET)
        out_lines.append("".join(parts))

    if raw_rise < 1.0:
        phase_lbl = f"rise:{int(raw_rise * 100):3d}%"
    elif t < disperse_start:
        rem = max(0.0, disperse_start - t)
        phase_lbl = f"hold:{rem:04.1f}s"
    else:
        phase_lbl = f"mist:{int(raw_disp * 100):3d}%"

    hud_txt = (
        f"t:{t:05.2f}s  9:16-reel  {phase_lbl}  gold-ribbon  snow:{snow_active}  "
        f"[r] Replay  [q] Quit"
    )[: max(20, w)]
    hud = f"{CLEAR_LINE}{BG_DARK}{fg_rgb(160, 155, 165)}{hud_txt}{RESET}"
    return f"{HOME_CURSOR}" + "\n".join(out_lines) + "\n" + hud


def main() -> None:
    w, h = get_term_size()
    model = build_bouquet()
    rng = np.random.default_rng(12102026)

    snow_seeds = [
        (
            float(rng.uniform(0.0, 1.0)),
            float(rng.uniform(0.0, 1.0)),
            float(rng.uniform(2.8, 5.8)),
            float(rng.uniform(1.5, 4.0)),
            int(rng.integers(0, 3)),
        )
        for _ in range(70)
    ]

    magic_motes = [
        (
            float(rng.uniform(-0.42, 0.42)),
            float(rng.uniform(-0.36, 0.42)),
            float(rng.uniform(0.02, 0.07)),
            float(rng.uniform(1.1, 2.4)) * (1.0 if i % 2 == 0 else -1.0),
            float(rng.uniform(0.0, TAU)),
            int(rng.integers(0, 3)),
        )
        for i in range(68)
    ]

    sim_t = 0.0
    keys = KeyPoll()
    init_terminal()
    try:
        while True:
            t0 = time.perf_counter()
            k = keys.poll()
            if k == "q":
                break
            elif k == "r":
                sim_t = 0.0

            nw, nh = get_term_size()
            if (nw, nh) != (w, h):
                w, h = nw, nh
                sys.stdout.write(f"{BG_DARK}\x1b[2J{HOME_CURSOR}")

            frame = render_frame(sim_t, w, h, model, snow_seeds, magic_motes)
            sys.stdout.write(frame)
            sys.stdout.flush()

            sim_t += FRAME_DELAY
            elapsed = time.perf_counter() - t0
            time.sleep(max(0.002, FRAME_DELAY - elapsed))
    except KeyboardInterrupt:
        pass
    finally:
        keys.close()
        restore_terminal()


if __name__ == "__main__":
    main()