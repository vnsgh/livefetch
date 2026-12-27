#!/usr/bin/env python3
"""livefetch: animated fastfetch + live dashboard. Only q (or Ctrl+C) quits."""
import copy, faulthandler, traceback, glob, math, os, re, select, shutil, subprocess, sys, termios, threading, time, tty
from collections import deque

def rgb(h): return "\033[38;2;%d;%d;%dm" % tuple(bytes.fromhex(h))
CYAN, TEXT, DIM, LINE = rgb("11cdcd"), rgb("dddddd"), rgb("777777"), rgb("1f6f78")
GREEN, YELLOW, RED = rgb("19cb00"), rgb("cecb00"), rgb("f2201f")
R, B = "\033[0m", ""  # B left empty: one regular weight everywhere

LOGO = r"""                  -`
                 .o+`
                `ooo/
               `+oooo:
              `+oooooo:
              -+oooooo+:
            `/:-:++oooo+:
           `/++++/+++++++:
          `/++++++++++++++:
         `/+++ooooooooooooo/`
        ./ooosssso++osssssso+`
       .oossssso-````/ossssss+`
      -osssssso.      :ssssssso.
     :osssssss/        osssso+++.
    /ossssssss/        +ssssooo/-
  `/ossssso+/:-        -:/+osssso+-
 `+sso+:-`                 `.-/+oso:
`++:.                           `-/+/
.`                                 `/""".split("\n")
LOGO = ["".join(LOGO[round(y * 18 / 16)].ljust(38)[round(x * 37 / 32)] for x in range(33)) for y in range(17)]
LW = 33

def read(p, d=""):
    try:
        with open(p, errors="replace") as f: return f.read().strip()
    except OSError: return d

def num(p, d=0):
    try: return int(read(p))
    except ValueError: return d

def run(cmd, terminal=False):
    try: return subprocess.run(cmd, capture_output=True,
                              stdin=None if terminal else subprocess.DEVNULL,
                              start_new_session=not terminal, text=True, errors="replace", timeout=3).stdout
    except (OSError, subprocess.SubprocessError): return ""

def info(terminal=False):
    out = run(["fastfetch", "--logo", "none", "--pipe"], terminal)
    rows = [l.split(": ", 1) for l in out.splitlines() if ": " in l]
    sh = os.path.basename(os.getenv("SHELL", "bash"))
    ver = re.search(r"\d+\.\d+(\.\d+)?", run([sh, "--version"]))
    for r in rows:
        if r[0] == "Shell": r[1] = f"{sh} {ver[0]}" if ver else sh
    return rows or [["fastfetch", "not found"]]

def tc(c): return "\033[38;2;%d;%d;%dm" % tuple(c)
def mix(a, b, k): return [round(x + (y - x) * k) for x, y in zip(a, b)]
def hx(*h): return [list(bytes.fromhex(x)) for x in h]

ACCENTS = {"CPU": ("22e0e0", "4d9fff"), "Intel": ("4d9fff", "a78bfa"), "NVIDIA": ("7ee787", "d7ff5f"),
           "AMD": ("ff5f5f", "ff9e64"), "Memory": ("a78bfa", "ff6ac1"), "Temperatures": ("ff9e64", "ff5f5f"),
           "Fans": ("5fffd7", "22e0e0"), "Battery": ("ffd75f", "7ee787"), "Storage": ("ff6ac1", "ff9e64"),
           "Network": ("4d9fff", "5fffd7")}
accent = hx("22e0e0", "4d9fff")

def logo(t):
    """Spin the logo as a thick 3D slab, so it stays solid when seen side-on."""
    c, s = math.cos(t * 1.2), math.sin(t * 1.2)
    mirror = str.maketrans("/\\`.", "\\/.`")
    mid = (LW - 1) / 2
    cells = [[None] * LW for _ in LOGO]
    for y, row in enumerate(LOGO):
        for x, ch in enumerate(row):
            if ch == " ": continue
            if c < 0: ch = ch.translate(mirror)
            for dx in (-0.25, 0.25):      # two samples per character avoids gaps
                for z in (k / 2 for k in range(-4, 5)):    # thickness
                    px = x + dx - mid
                    col = round(mid + px * c + z * s)
                    depth = z * c - px * s
                    if 0 <= col < LW and (cells[y][col] is None or depth > cells[y][col][0]):
                        cells[y][col] = (depth, ch, abs(z) == 2)
    face, side = CYAN, tc(mix([0, 0, 0], hx("11cdcd")[0], 0.6))  # sides are a bit darker
    return [B + "".join(" " if v is None else (face if v[2] else side) + v[1] for v in row) + R
            for row in cells]

def level(p): return RED if p > 80 else YELLOW if p > 50 else GREEN
def bar(p, w):
    w = max(1, w); half = round(max(0, min(100, p)) / 100 * w * 2)
    full, part = half // 2, half % 2
    return level(p) + "━" * full + "╸" * part + LINE + "─" * (w - full - part) + R

def graph(vals, w, h, top=None):
    """Segmented pixel bars, as in the mockup: one column each with a gap."""
    if h < 1 or w < 2: return []
    count = (w + 1) // 2
    v = list(vals)[-count:]
    v = [0] * (count - len(v)) + v
    top = top or max(v + [1])
    n = [max(1, round(min(1, x / top) * h * 3)) for x in v]  # three steps per segment
    return [tc(mix(accent[0], accent[1], y / max(1, h - 1)))
            + " ".join((" ", "▂", "▄", "▆")[max(0, min(3, k - y * 3))] for k in n) + R
            for y in range(h - 1, -1, -1)]

FONT = dict(zip("0123456789.%°C", (
    "█▀█ █ █ ▀▀▀", "▄█   █  ▀▀▀", "▀▀█ █▀▀ ▀▀▀", "▀▀█ ▀▀█ ▀▀▀", "█ █ ▀▀█   ▀",
    "█▀▀ ▀▀█ ▀▀▀", "█▀▀ █▀█ ▀▀▀", "▀▀█   █   ▀", "█▀█ █▀█ ▀▀▀", "█▀█ ▀▀█ ▀▀▀",
    "     ▄ ", "▀ ▄ ▄▀  ▀ ▀", "▄▄ ▀▀   ", "█▀▀ █   ▀▀▀")))

def big(text, color, side=()):
    """Large 3-row headline number with small notes beside it."""
    rows = []
    for r in range(3):
        glyphs = []
        for ch in text:
            g = FONT.get(ch, "")
            if not g: continue
            width = 2 if ch in ".°" else 3
            glyphs.append(g[r * (width + 1):r * (width + 1) + width].ljust(width))
        note = side[r] if r < len(side) else ""
        rows.append(color + " ".join(glyphs) + R + TEXT + "  " + note)
    return rows

def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB": return f"{n:.1f} {u}"
        n /= 1000

def find_gpus():
    gpus = []
    for d in sorted(glob.glob("/sys/bus/pci/devices/*")):
        if not read(d + "/class").startswith("0x03"): continue
        vendor = {"0x10de": "NVIDIA", "0x8086": "Intel", "0x1002": "AMD"}.get(read(d + "/vendor"), "GPU")
        desc = run(["lspci", "-s", os.path.basename(d)])
        m = re.findall(r"\[([^\]]+)\]", desc.split(": ", 1)[-1])
        card = glob.glob(d + "/drm/card[0-9]*")
        gpus.append({"dev": d, "vendor": vendor, "name": f"{vendor} {m[-1]}" if m else vendor,
                     "card": card[0] if card else None, "hist": deque(maxlen=400),
                     "t": 0, "data": None, "rc6": None})
    return gpus

def poll_gpu(g, now):
    """Return (usage %, list of detail lines). None usage means unknown."""
    d, card = g["dev"], g["card"]
    if read(d + "/power/runtime_status") == "suspended":
        g["data"] = None
        return 0, ["Asleep (saving power)"]
    if g["vendor"] == "NVIDIA":
        # Poll rarely while idle so the card gets a chance to suspend.
        busy = g["data"] and g["data"][0] not in ("0", "[N/A]")
        if not g["data"] or now - g["t"] > (3 if busy else 30):
            q = "utilization.gpu,temperature.gpu,memory.used,memory.total,clocks.gr,power.draw"
            o = run(["nvidia-smi", "-i", os.path.basename(d), "--query-gpu=" + q,
                     "--format=csv,noheader,nounits"]).split("\n")[0].split(", ")
            g["data"], g["t"] = (o if len(o) == 6 else None), now
        if not g["data"]: return None, ["nvidia-smi unavailable"]
        u, t, used, total, clk, watt = g["data"]
        lines = [f"Temp {t}°C   Clock {clk} MHz", f"VRAM {used} / {total} MiB"]
        if "N/A" not in watt: lines.append(f"Power {watt} W")
        return (float(u) if u.isdigit() else None), lines
    use, lines = None, []
    if card:
        if read(d + "/gpu_busy_percent"): use = num(d + "/gpu_busy_percent")
        rc6 = read(card + "/power/rc6_residency_ms")
        if rc6:  # Intel: time not spent in the idle state
            if g["rc6"]:
                use = max(0, min(100, 100 - (int(rc6) - g["rc6"][0]) / ((now - g["rc6"][1]) * 10)))
            g["rc6"] = (int(rc6), now)
        cur, top = num(card + "/gt_cur_freq_mhz"), num(card + "/gt_max_freq_mhz")
        if top: lines.append(f"Clock {cur} / {top} MHz")
    if g["vendor"] == "Intel": lines.append("Memory shared with system RAM")
    return use, lines

def proc_name(pid, comm):
    """Program name, so all of Firefox's helpers count as 'firefox'."""
    try: exe = os.path.basename(os.readlink(f"/proc/{pid}/exe")).replace(" (deleted)", "")
    except OSError: return comm
    return comm if exe.startswith(("python", "wine")) else exe

LOG = os.path.expanduser("~/.cache/livefetch.log")

def log_error():
    with open(LOG, "a") as f: f.write(time.ctime() + "\n" + traceback.format_exc())

class Stats:
    def __init__(self):
        self.prev, self.net, self.t = {}, None, 0
        self.ticks, self.total, self.avg = {}, 0, {}
        self.hist = {k: deque(maxlen=400) for k in ("cpu", "mem", "down")}
        self.gpus = find_gpus()

    def top_procs(self, total):
        """CPU share per program since the last reading, averaged to stay steady."""
        ticks, used = {}, {}
        for p in glob.glob("/proc/[0-9]*/stat"):
            head, _, tail = read(p).rpartition(")")
            if not tail: continue
            pid, comm = head.split(" (", 1)
            f = tail.split()
            ticks[pid] = int(f[11]) + int(f[12])
            delta = ticks[pid] - self.ticks.get(pid, ticks[pid])
            if delta > 0:
                name = proc_name(pid, comm)
                used[name] = used.get(name, 0) + delta
        span = max(1, total - self.total)
        self.ticks, self.total = ticks, total
        avg = {n: 0.6 * self.avg.get(n, 0) + 0.4 * 100 * used.get(n, 0) / span
               for n in set(used) | set(self.avg)}
        self.avg = {n: v for n, v in avg.items() if v > 0.05}
        self.procs = sorted(self.avg.items(), key=lambda x: -x[1])[:5]

    def update(self):
        self.top_procs(sum(map(int, read("/proc/stat").split("\n")[0].split()[1:9])))
        now = time.time()
        self.cores = []
        for l in read("/proc/stat").splitlines():
            if not l.startswith("cpu"): continue
            name, *v = l.split()
            v = list(map(int, v[:8]))
            total, idle = sum(v), v[3] + v[4]
            pt, pi = self.prev.get(name, (0, 0))
            self.prev[name] = (total, idle)
            use = 100 * (1 - (idle - pi) / max(1, total - pt))
            if name == "cpu": self.cpu = use
            else:
                ghz = num(f"/sys/devices/system/cpu/{name}/cpufreq/scaling_cur_freq") / 1e6
                self.cores.append((use, ghz))
        m = {l.split(":")[0]: int(l.split()[1]) / 1048576 for l in read("/proc/meminfo").splitlines()}
        self.m = m
        self.mt, self.mu = m["MemTotal"], m["MemTotal"] - m["MemAvailable"]
        self.st, self.su = m["SwapTotal"], m["SwapTotal"] - m["SwapFree"]
        rx = tx = 0
        for d in glob.glob("/sys/class/net/*"):
            if os.path.exists(d + "/device"):
                rx += num(d + "/statistics/rx_bytes"); tx += num(d + "/statistics/tx_bytes")
        dt = max(0.1, now - self.t)
        self.down, self.up = ((rx - self.net[0]) / dt, (tx - self.net[1]) / dt) if self.net else (0, 0)
        self.net, self.t = (rx, tx), now
        self.temps, self.fans = [], []
        for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            chip = read(h + "/name")
            for p in sorted(glob.glob(h + "/temp*_input")):
                v = num(p) / 1000
                label = read(p.replace("input", "label")) or chip
                if 0 < v < 150: self.temps.append((label.replace("Package id 0", "CPU")[:11], v))
            for p in sorted(glob.glob(h + "/fan*_input")):
                label = read(p.replace("input", "label")) or chip + " " + os.path.basename(p)[:4]
                self.fans.append((label, num(p)))
        for g in self.gpus:
            g["use"], g["lines"] = poll_gpu(g, now)

ANSI = re.compile(r"(\033\[[\d;]*m)")
def fit(s, w):
    """Clip or pad a colored string to exactly w columns."""
    out, n = "", 0
    for part in ANSI.split(s):
        if ANSI.fullmatch(part): out += part
        else:
            part = part[:max(0, w - n)]; n += len(part); out += part
    return out + R + " " * (w - n)

def box(title, lines, w, h):
    title = title[:w - 6]
    edge = tc(mix([0, 0, 0], accent[0], 0.6))
    top = f"{edge}╭─ {B}{CYAN}{title}{R}{TEXT} {edge}" + "─" * max(0, w - len(title) - 5) + "╮" + R
    lines = (lines + [""] * h)[:h - 2]
    return [top] + [f"{edge}│{R} {fit(TEXT + l, w - 4)} {edge}│{R}" for l in lines] + [f"{edge}╰" + "─" * (w - 2) + "╯" + R]

def row(panels, w, h):
    n = len(panels)
    widths = [w // n + (i < w % n) for i in range(n)]
    boxes = []
    global accent
    for (title, fn), bw in zip(panels, widths):
        accent = hx(*ACCENTS.get(title.split()[0], ACCENTS["CPU"]))
        boxes.append(box(title, fn(bw - 4, h - 2), bw, h))
    return ["".join(p) for p in zip(*boxes)]

def disks():
    out, seen = [], set()
    for l in read("/proc/mounts").splitlines():
        dev, mnt = l.split()[:2]
        if not dev.startswith("/dev/") or dev in seen or "/loop" in dev: continue
        seen.add(dev)
        mnt = mnt.replace("\\040", " ")
        try: v = os.statvfs(mnt)
        except OSError: continue
        total = v.f_blocks * v.f_frsize
        if total: out.append((mnt, total - v.f_bfree * v.f_frsize, total))
    return out

def battery(s, w, h):
    out = []
    for b in glob.glob("/sys/class/power_supply/BAT*"):
        c, st = num(b + "/capacity"), read(b + "/status")
        good = GREEN if c > 50 else YELLOW if c > 20 else RED
        out += [f"{good}{c}%{R}  {st}", good + "━" * round(c / 100 * w) + R]
        for kind in ("charge", "energy"):
            full, design = num(f"{b}/{kind}_full"), num(f"{b}/{kind}_full_design")
            if design: out.append(f"Health {100 * full / design:.0f}%")
        watt = num(b + "/power_now") / 1e6 or num(b + "/current_now") * num(b + "/voltage_now") / 1e12
        if watt: out.append(f"Power {watt:.1f} W")
        if num(b + "/voltage_now"): out.append(f"Voltage {num(b + '/voltage_now') / 1e6:.2f} V")
        if num(b + "/cycle_count"): out.append(f"Cycles {num(b + '/cycle_count')}")
    return out or ["No battery"]

def panels(s):
    def cpu(w, h):
        temp = dict(s.temps).get("CPU")
        out = big(f"{s.cpu:.0f}%", level(s.cpu), [
            "load " + " ".join(f"{x:.2f}" for x in os.getloadavg()),
            f"{sum(g for _, g in s.cores) / max(1, len(s.cores)):.1f} GHz", f"{temp:.0f}°C" if temp else ""])
        cells = [f"{i}{level(u)}{u:4.0f}%{R}{TEXT}" for i, (u, _) in enumerate(s.cores)]
        per = max(1, (w + 2) // 8)
        out += ["  ".join(cells[i:i + per]) for i in range(0, len(cells), per)]
        room = max(0, min(5, h - len(out) - 2))  # header plus at least one graph row
        if room:
            out.append(f"{CYAN}{B}{'Top processes':<{w - 6}}   CPU{R}")
            out += [f"{TEXT}{n[:w - 8]:<{w - 7}}{level(p)}{p:5.1f}%{R}" for n, p in s.procs[:room]]
        return out + graph(s.hist["cpu"], w, h - len(out), 100)

    def gpu(g):
        def draw(w, h):
            u = g["use"]
            out = big(f"{u:.0f}%", level(u), ["busy"]) if u is not None else ["Usage not reported", "", ""]
            out += g["lines"]
            return out + graph(g["hist"], w, h - len(out) - 1, 100)
        return draw

    def mem(w, h):
        p, sp = 100 * s.mu / s.mt, 100 * s.su / max(s.st, 0.001)
        out = big(f"{p:.0f}%", level(p), ["RAM used"]) + [
            f"{s.mu:.2f} / {s.mt:.2f} GiB",
            f"Swap {s.su:.2f} / {s.st:.2f} GiB ({level(sp)}{sp:.0f}%{R}{TEXT})",
            f"Cache {s.m.get('Cached', 0):.2f} GiB"]
        return out + graph(s.hist["mem"], w, h - len(out) - 1, 100)

    def hot(t): return RED if t >= 80 else YELLOW if t >= 65 else GREEN

    def thermals(w, h):
        if not s.temps: return ["No sensors found"]
        top = max(t for _, t in s.temps)
        head = big(f"{top:.0f}°C", hot(top), ["hottest"])
        if len(s.temps) > h - 3:  # not enough rows for bars: two readings per line
            cells = [fit(f"{n[:9]} {hot(t)}{t:.0f}°{R}{TEXT}", w // 2) for n, t in s.temps]
            return head + ["".join(cells[i:i + 2]) for i in range(0, len(cells), 2)]
        return head + [
            f"{n:<11} {hot(t)}{'━' * max(0, round(min(t, 100) / 100 * (w - 18)))}{R}{TEXT} {t:.0f}°C"
            for n, t in s.temps]

    def fans(w, h):
        if not s.fans: return ["No fan sensor exposed", "by the kernel on this laptop"]
        rpm = max(v for _, v in s.fans)
        out = big(str(rpm), tc(accent[0]), ["RPM"]) + [f"{n}: {v} RPM" for n, v in s.fans]
        return out + graph(s.hist["fan"], w, h - len(out), max([4500, *s.hist["fan"]]))

    def batt(w, h):
        lines = battery(s, w, h)
        cap = [num(b + "/capacity") for b in glob.glob("/sys/class/power_supply/BAT*")]
        if not cap: return lines
        c = cap[0]
        return big(f"{c}%", GREEN if c > 50 else YELLOW if c > 20 else RED) + lines

    def storage(w, h):
        d = disks()
        if not d: return []
        worst = max(d, key=lambda x: x[1] / x[2])
        p = 100 * worst[1] / worst[2]
        out = big(f"{p:.0f}%", level(p), ["fullest", worst[0]])
        for mnt, used, total in d:
            q = 100 * used / total
            out += [f"{mnt}  {human(used)} / {human(total)} ({level(q)}{q:.0f}%{R}{TEXT})", bar(q, w)]
        return out

    def net(w, h):
        value, unit = human(s.down).split()
        out = big(value, tc(accent[0]), [f"{unit}/s", "download"]) + [f"↑ {human(s.up)}/s"]
        return out + graph(s.hist["down"], w, h - len(out))

    a = [("CPU", cpu)] + [(g["name"], gpu(g)) for g in s.gpus] + [("Memory", mem)]
    b = [("Temperatures", thermals), ("Fans", fans), ("Battery", batt), ("Storage", storage), ("Network", net)]
    return a, b

def paint(k, v):
    """Color percentages the way fastfetch does."""
    def color(m):
        p = int(m[1])
        c = (GREEN if p > 50 else YELLOW if p > 20 else RED) if "Battery" in k else level(p)
        return f"{c}{m[1]}%{TEXT}"
    return R + TEXT + re.sub(r"(\d+)%", color, v)

PALETTE = ["".join(f"\033[{base + i}m   " for i in range(8)) + R for base in (40, 100)]

def frame(s, rows, t):
    w, h = shutil.get_terminal_size((200, 56))
    text = [f"{B}{CYAN}{k}{R}: {paint(k, v)}" for k, v in rows]
    head = [f"{B}{CYAN}{os.getenv('USER', 'n')}{R}@{B}{CYAN}{os.uname().nodename}{R}", TEXT + "------"]
    if w >= 166:  # two info columns leave more height for the boxes
        half, cw = (len(text) + 1) // 2, (w - LW - 6) // 2
        right = text[half:] + [""] * half
        text = [fit(a, cw) + b for a, b in zip(text[:half], right)]
    text = head + text + [""] + PALETTE
    art = logo(t)
    top_h = max(8, min(h - 22, max(len(art) + 4, len(text) + 4, round(h * 0.48))))
    plain = max(len(ANSI.sub("", x).rstrip()) for x in text)
    inner, body = w - 4, top_h - 2  # room inside the border
    pad = " " * max(0, (inner - LW - 6 - plain) // 2)
    up, down = max(0, (body - len(art)) // 2), max(0, (body - len(text)) // 2)
    top = []
    for y in range(body):
        left = art[y - up] if 0 <= y - up < len(art) else " " * LW
        right = text[y - down] if 0 <= y - down < len(text) else ""
        top.append(pad + left + " " * 6 + right)
    global accent
    accent = hx(*ACCENTS["CPU"])
    top = box("fastfetch", top, w, top_h)
    if cache.get("size") != (w, h) or abs(t - cache["t"]) >= 0.12:
        rest = h - top_h
        a, b = panels(s)
        h1 = max(3, (rest + 1) // 2)
        cache.update(size=(w, h), t=t, rows=row(a, w, h1) + (row(b, w, rest - h1) if rest - h1 >= 3 else []))
    return (top + cache["rows"])[:h]

cache = {}

class Smooth:
    """Glide the shown numbers toward the latest readings."""
    def __init__(self):
        self.now, self.sampled = {}, 0
        self.hist = {k: deque(maxlen=800) for k in ("cpu", "mem", "down", "fan")}

    def ease(self, key, target, k):
        self.now[key] = self.now.get(key, target) + (target - self.now.get(key, target)) * k
        return self.now[key]

    def view(self, snap, dt, t):
        k = 1 - math.exp(-dt * 5)
        v = copy.copy(snap)
        v.cpu = self.ease("cpu", snap.cpu, k)
        v.cores = [(self.ease(i, u, k), g) for i, (u, g) in enumerate(snap.cores)]
        v.procs = [(n, self.ease("p:" + n, p, k)) for n, p in snap.procs]
        v.fans = [(n, round(self.ease("f:" + n, r, k))) for n, r in snap.fans]
        v.mu, v.su = self.ease("mu", snap.mu, k), self.ease("su", snap.su, k)
        v.down, v.up = self.ease("down", snap.down, k), self.ease("up", snap.up, k)
        v.gpus = [dict(g, use=None if g["use"] is None else self.ease(g["dev"], g["use"], k)) for g in snap.gpus]
        if t - self.sampled >= 0.25:  # graphs scroll four dots a second
            self.sampled = t
            for key, val in (("cpu", v.cpu), ("mem", 100 * v.mu / v.mt), ("down", v.down), ("fan", max((r for _, r in v.fans), default=0))):
                self.hist[key].append(val)
            for g in v.gpus: g["hist"].append(g["use"] or 0)
        v.hist = self.hist
        return v

def main():
    s, sm, t0 = Stats(), Smooth(), time.monotonic()
    s.update()
    if "--once" in sys.argv or not sys.stdout.isatty():
        time.sleep(0.3); s.update()
        print("\n".join(frame(sm.view(s, 1, 1), info(), 0)))
        return
    # Slow reads (nvidia-smi, fastfetch) run in the background so frames never stall.
    live = {"snap": copy.copy(s), "rows": info(terminal=True)}
    def reader():
        last = time.monotonic()
        while True:
            time.sleep(1)
            try:
                s.update(); live["snap"] = copy.copy(s)
                if time.monotonic() - last >= 30:
                    new, last = dict(info()), time.monotonic()
                    live["rows"] = [[k, new.get(k, v)] for k, v in live["rows"]]
            except Exception: log_error()
    threading.Thread(target=reader, daemon=True).start()
    old = termios.tcgetattr(sys.stdin)
    prev = t0
    shown, shown_size = [], None
    try:
        tty.setcbreak(sys.stdin)
        mode = termios.tcgetattr(sys.stdin)
        mode[0] &= ~termios.IXON  # an accidental Ctrl+S would freeze the screen
        mode[6][termios.VMIN], mode[6][termios.VTIME] = 0, 0  # reads return at once
        termios.tcsetattr(sys.stdin, termios.TCSANOW, mode)
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        stuck = open(LOG, "a")
        sys.stdout.write("\033[?1049h\033[?25l")
        while True:
            faulthandler.dump_traceback_later(10, file=stuck)  # records where a freeze happens
            now = time.monotonic()
            view = sm.view(live["snap"], now - prev, now)
            prev = now
            lines = frame(view, live["rows"], now - t0)
            size = shutil.get_terminal_size()
            if size != shown_size: shown, shown_size = [], size
            out = "".join(f"\033[{y + 1};1H\033[2K{line}" for y, line in enumerate(lines)
                          if y >= len(shown) or shown[y] != line)
            if not shown: out = "\033[2J" + out
            shown = lines
            sys.stdout.write("\033[?2026h" + out + "\033[?2026l")
            sys.stdout.flush()
            wait = max(0, 1 / 30 - (time.monotonic() - now))
            if select.select([sys.stdin], [], [], wait)[0] and b"q" in os.read(sys.stdin.fileno(), 1024):
                break
    except KeyboardInterrupt:
        pass
    except Exception:
        log_error()
        raise
    finally:
        faulthandler.cancel_dump_traceback_later()
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old)
        sys.stdout.write("\033[?25h\033[?1049l")

if __name__ == "__main__":
    main()
