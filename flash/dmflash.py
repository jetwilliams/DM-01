#!/usr/bin/env python3
"""George SD card programmer — writes a Raspberry Pi OS card and provisions it
headlessly, on the ThinkPad, in the panel's own language.

Replaces Raspberry Pi Imager. Same result: image written, then hostname, user,
SSH, Wi-Fi and locale applied through /boot/firmware/custom.toml, so the card
comes out ready to be reached over the network with no screen and no keyboard
attached to the Pi.

Built to be filmed. Palette, DIGITS font, wordmark, box rules and footer plate
are lifted from ~/.config/homelab/panel.py rather than reinvented, and the mark
is the real logo.art. Two frames: the boot lockup, then a write screen where the
progress bar is the card itself, filling.

Camera safety, same convention as the panel: passwords and the Wi-Fi network are
masked, and the host reads NODE 01. --details, or the panel's own
~/.config/homelab/.details, reveals them. No secret is ever passed as an
argument, so nothing lands in `ps`.

Stdlib only. Python 3.9+. Linux. Re-execs under sudo if it isn't already root.
"""

import argparse
import getpass
import json
import lzma
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(HERE, "dmflash.conf")
HOMELAB = os.path.expanduser("~/.config/homelab")
LOGO_ART = os.path.join(HOMELAB, "logo.art")
DETAILS_FLAG = os.path.join(HOMELAB, ".details")
LATEST = "https://downloads.raspberrypi.com/raspios_lite_arm64_latest"
REV = "1.0"

# ── palette ───────────────────────────────────────────────────────────────────
# panel.py's exact codes. Not an approximation of them.
G = "\033[38;5;208m"   # safety orange — the brand
GD = "\033[38;5;130m"  # dimmer orange
E = "\033[38;5;94m"    # ember — rules, boxes, structure
F = "\033[38;5;238m"   # faint
W = "\033[38;5;255m"   # white — values
M = "\033[38;5;245m"   # mid — labels
A = "\033[38;5;214m"   # amber — caution
NO = "\033[38;5;196m"  # red — danger
X = "\033[0m"
B = "\033[1m"
INV = "\033[7m"

# ── type ──────────────────────────────────────────────────────────────────────
DIGITS = {
    "0": ["███", "█ █", "█ █", "█ █", "███"], "1": ["  █", "  █", "  █", "  █", "  █"],
    "2": ["███", "  █", "███", "█  ", "███"], "3": ["███", "  █", "███", "  █", "███"],
    "4": ["█ █", "█ █", "███", "  █", "  █"], "5": ["███", "█  ", "███", "  █", "███"],
    "6": ["███", "█  ", "███", "█ █", "███"], "7": ["███", "  █", "  █", "  █", "  █"],
    "8": ["███", "█ █", "███", "█ █", "███"], "9": ["███", "█ █", "███", "  █", "███"],
    "%": ["█ █", "  █", " █ ", "█  ", "█ █"], " ": ["   ", "   ", "   ", "   ", "   "],
}

WORDMARK = [
    "     ██ ███████ ███████ ██     ██  █████  ██████  ██   ██ ███████",
    "     ██ ██        ██    ██     ██ ██   ██ ██   ██ ██  ██  ██     ",
    "     ██ █████     ██    ██  █  ██ ██   ██ ██████  █████   ███████",
    "██   ██ ██        ██    ██ ███ ██ ██   ██ ██   ██ ██  ██       ██",
    " █████  ███████   ██     ███ ███   █████  ██   ██ ██   ██ ███████",
]

# Only used if logo.art isn't on this box — on the ThinkPad it always is.
FALLBACK_MARK = ["▀▀███▀      ▀███▀▀", "   ██▄  ▄████▄  ▄██", "    ▀██▄ ▀██▀ ▄██▀", "      ▀██ ██ ██▀", "         ▀██▀"]


def big(t):
    rows = ["", "", "", "", ""]
    for ch in str(t):
        g = DIGITS.get(ch, DIGITS[" "])
        for i in range(5):
            rows[i] += g[i] + " "
    return [r.rstrip() for r in rows]


def at(r, c):
    return f"\033[{r};{c}H"


def load_mark():
    if os.path.exists(LOGO_ART):
        try:
            with open(LOGO_ART, encoding="utf-8", errors="replace") as fh:
                art = [l.rstrip("\n") for l in fh if l.strip()]
            if art:
                return art
        except OSError:
            pass
    return FALLBACK_MARK


# ── screen ────────────────────────────────────────────────────────────────────
class Screen:
    def __init__(self, details=False):
        self.details = details
        self.mark = load_mark()
        self.mark_w = max(len(l) for l in self.mark)
        self.wm_w = max(len(l) for l in WORDMARK)
        self.measure()
        self.row = 5

    def measure(self):
        s = shutil.get_terminal_size((100, 30))
        self.cols, self.rows = s.columns, s.lines

    def w(self, s):
        sys.stdout.write(s)

    def flush(self):
        sys.stdout.flush()

    def clear(self):
        self.w("\033[2J\033[H")

    def centre(self, body, width):
        return " " * max(0, (self.cols - width) // 2) + body

    # ── chrome ────────────────────────────────────────────────────────────────
    def header(self, status="READY", pulse=True):
        dot = f"{G}●{X}" if pulse else f"{GD}○{X}"
        left = f"  {G}{B}George{X}   {M}SD CARD PROGRAMMER{X}"
        right = f"{M}REV {W}{REV}{M}   {dot}{M} {status}  {W}{time.strftime('%H:%M')}{X}"
        vis_l = 2 + 9 + 3 + 18
        vis_r = 4 + len(REV) + 3 + 2 + len(status) + 2 + 5
        gap = max(1, self.cols - vis_l - vis_r - 2)
        return at(2, 1) + left + " " * gap + right + at(3, 3) + E + "─" * (self.cols - 4) + X

    def plate(self):
        return (at(self.rows - 1, 3) + E + "─" * (self.cols - 6) + X
                + at(self.rows, 3) + F + "George · SYDNEY" + X
                + at(self.rows, self.cols - 13) + F + time.strftime("%Y-%m-%d") + X)

    # ── the boot lockup ───────────────────────────────────────────────────────
    def boot(self, subtitle="SD CARD PROGRAMMER"):
        self.measure()
        self.clear()
        block_h = len(self.mark) + 1 + len(WORDMARK) + 2
        top = max(2, (self.rows - block_h) // 2)
        o = []
        r = top
        for line in self.mark:
            o.append(at(r, 1) + self.centre(G + line.ljust(self.mark_w) + X, self.mark_w))
            r += 1
        r += 1
        for line in WORDMARK:
            o.append(at(r, 1) + self.centre(G + B + line + X, self.wm_w))
            r += 1
        r += 1
        t = " ".join(subtitle)
        rl = max(2, (self.wm_w - len(t) - 4) // 2)
        o.append(at(r, 1) + self.centre(
            E + "─" * rl + "  " + X + M + t + E + "  " + "─" * rl + X, self.wm_w))
        o.append(self.plate())
        self.w("".join(o))
        self.flush()

    # ── sequential mode, for the steps that take input ────────────────────────
    def screen(self, step, title, status="READY"):
        self.measure()
        self.clear()
        self.w(self.header(status) + self.plate())
        self.row = 5
        self.w(at(self.row, 5) + f"{E}{step:02d}{X}  {G}{B}{title}{X}")
        self.row += 1
        self.w(at(self.row, 5) + E + "─" * min(64, self.cols - 10) + X)
        self.row += 2
        self.flush()

    def line(self, body=""):
        self.w(at(self.row, 5) + body)
        self.row += 1
        self.flush()

    def field(self, label, value, colour=W):
        self.line(f"{M}{label.upper():<12}{X}{colour}{value}{X}")

    def ok(self, text):
        self.line(f"{G}✓{X}  {W}{text}{X}")

    def warn(self, text):
        self.line(f"{A}!{X}  {W}{text}{X}")

    def note(self, text):
        self.line(f"{F}{text}{X}")

    def ask(self, prompt):
        self.w(at(self.row, 5) + f"{M}{prompt}{X} ")
        self.flush()
        show_cursor()
        try:
            return input().strip()
        finally:
            hide_cursor()
            self.row += 1

    def secret(self, prompt):
        show_cursor()
        try:
            return getpass.getpass(f"{at(self.row, 5)}{M}{prompt}{X} ")
        finally:
            hide_cursor()
            self.row += 1

    def die(self, text):
        self.row += 1
        self.w(at(self.row, 5) + f"{NO}{B}ABORT{X}  {W}{text}{X}\n\n")
        show_cursor()
        self.flush()
        sys.exit(1)

    def mask(self, s):
        if self.details or not s:
            return s or "—"
        return "•" * min(len(s), 12)

    # ── the write screen: the progress bar is the card ────────────────────────
    def card_frame(self, status, pct, fields, stats, pulse=True):
        self.measure()
        inner = 40
        fill = max(0, min(inner - 2, (inner - 2) * pct // 100))
        contacts = "  ".join("▐█▌" for _ in range(7))
        card = [
            E + "┌" + "─" * inner + "┐" + X,
            E + "│" + X + GD + contacts.center(inner) + X + E + "│" + X,
            E + "│" + " " * inner + "│" + X,
            E + "│ " + X + G + "▮" * fill + F + "▯" * (inner - 2 - fill) + X + E + " │" + X,
            E + "│" + " " * inner + "│" + X,
            E + "╰──┐" + " " * (inner - 3) + "│" + X,
            E + "   └" + "─" * (inner - 3) + "┘" + X,
        ]
        hero = big(f"{pct}%")
        hw = max(len(h) for h in hero)
        block_w = hw + 4 + inner + 2

        o = ["\033[H", self.header(status, pulse), self.plate()]
        top = max(5, (self.rows - (len(card) + len(fields) + 8)) // 2)
        r = top
        for i in range(len(card)):
            h = hero[i - 1] if 1 <= i <= len(hero) else " " * hw
            o.append(at(r, 1) + "\033[K" + self.centre(
                G + B + h.ljust(hw) + X + "    " + card[i], block_w))
            r += 1
        r += 1
        fw = max((len(l) + 2 + len(v) for l, v in fields), default=40)
        fw = max(fw, 46)
        for lab, val in fields:
            o.append(at(r, 1) + "\033[K" + self.centre(f"{M}{lab:<10}{X}{W}{val}{X}", fw))
            r += 1
        r += 1
        o.append(at(r, 1) + "\033[K" + self.centre(E + "─" * 56 + X, 56))
        r += 1
        o.append(at(r, 1) + "\033[K" + self.centre(stats, len(strip(stats))))
        r += 1
        o.append(at(r, 1) + "\033[J")
        self.w("".join(o))
        self.flush()


def strip(s):
    return re.sub(r"\033\[[0-9;]*m", "", s)


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def clock(sec):
    sec = int(max(0, sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def stat_line(rate, elapsed, eta):
    return (f"{F}RATE{X} {W}{human(rate)}/s{X}     {F}ELAPSED{X} {W}{clock(elapsed)}{X}"
            f"     {F}REMAINING{X} {W}{clock(eta)}{X}")


def hide_cursor():
    sys.stdout.write("\033[?25l")
    sys.stdout.flush()


def show_cursor():
    sys.stdout.write("\033[?25h")
    sys.stdout.flush()


# ── config ────────────────────────────────────────────────────────────────────
DEFAULTS = {
    "HOSTNAME": "dm01", "USERNAME": "dm01", "PASSWORD": "",
    "WIFI_SSID": "", "WIFI_PASSWORD": "", "WIFI_COUNTRY": "AU",
    "TIMEZONE": "Australia/Sydney", "KEYMAP": "us",
    "SSH_AUTHORIZED_KEY": "", "IMAGE": "latest",
}


def load_conf(path):
    conf = dict(DEFAULTS)
    if not os.path.exists(path):
        return conf
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            conf[k.strip().upper()] = v.strip().strip('"').strip("'")
    return conf


# ── block devices ─────────────────────────────────────────────────────────────
def lsblk():
    out = subprocess.run(
        ["lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,MODEL,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS"],
        capture_output=True, text=True)
    if out.returncode != 0:
        return []
    try:
        return json.loads(out.stdout).get("blockdevices", [])
    except json.JSONDecodeError:
        return []


def system_disk():
    src = subprocess.run(["findmnt", "-n", "-o", "SOURCE", "/"],
                         capture_output=True, text=True).stdout.strip()
    return re.sub(r"p?\d+$", "", src)


def candidates():
    sysdisk = system_disk()
    out = []
    for d in lsblk():
        if d.get("type") != "disk":
            continue
        if d.get("path") and sysdisk and d["path"] == sysdisk:
            continue          # never offer the disk we booted from
        if not int(d.get("size") or 0):
            continue          # empty reader slots report 0B
        if not (bool(d.get("rm")) or bool(d.get("hotplug")) or d.get("tran") in ("usb", "mmc")):
            continue
        out.append(d)
    return out


def partition_of(dev, n=1):
    return f"{dev}p{n}" if dev[-1].isdigit() else f"{dev}{n}"


def unmount_all(dev):
    for d in lsblk():
        if d.get("path") != dev:
            continue
        for child in d.get("children", []) or []:
            for mp in child.get("mountpoints", []) or []:
                if mp:
                    subprocess.run(["umount", mp], capture_output=True)


# ── image ─────────────────────────────────────────────────────────────────────
def find_staged(dirs):
    for d in dirs:
        if not os.path.isdir(d):
            continue
        hits = sorted(f for f in os.listdir(d) if re.search(r"raspios.*arm64.*\.img(\.xz)?$", f))
        if hits:
            return os.path.join(d, hits[-1])
    return None


def resolve_image(scr, spec, cache):
    if spec and spec != "latest" and not spec.startswith("http"):
        if not os.path.exists(spec):
            scr.die(f"IMAGE in dmflash.conf points at nothing: {spec}")
        return spec
    if spec == "latest" or not spec:
        staged = find_staged([HERE, cache, os.path.expanduser("~/Downloads")])
        if staged:
            return staged
        spec = LATEST

    os.makedirs(cache, exist_ok=True)
    req = urllib.request.Request(spec, headers={"User-Agent": "dmflash"})
    with urllib.request.urlopen(req) as resp:
        name = os.path.basename(resp.geturl()) or "raspios.img.xz"
        dest = os.path.join(cache, name)
        total = int(resp.headers.get("Content-Length") or 0)
        if os.path.exists(dest) and total and os.path.getsize(dest) == total:
            return dest
        t0, done, last = time.time(), 0, 0.0
        with open(dest + ".part", "wb") as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                now = time.time()
                if now - last > 0.25:
                    last, el = now, now - t0
                    rate = done / el if el else 0
                    scr.card_frame(
                        "FETCHING", int(done * 100 / total) if total else 0,
                        [("IMAGE", name), ("SIZE", human(total) if total else "unknown"),
                         ("SOURCE", "downloads.raspberrypi.com")],
                        stat_line(rate, el, (total - done) / rate if rate else 0),
                        pulse=int(now * 2) % 2 == 0)
    os.replace(dest + ".part", dest)
    return dest


def open_image(path):
    """(stream, compressed_pos_fn, compressed_total). Progress tracks the
    compressed file — close enough to write progress, no header parsing needed."""
    raw = open(path, "rb")
    total = os.path.getsize(path)
    if path.endswith(".xz"):
        return lzma.open(raw), raw.tell, total
    return raw, raw.tell, total


# ── write ─────────────────────────────────────────────────────────────────────
def write_image(scr, img, dev, size, dry):
    stream, pos, total = open_image(img)
    fields = [("TARGET", f"{dev}   {human(size)}"),
              ("IMAGE", os.path.basename(img)),
              ("WRITTEN", "—")]
    t0, written, last = time.time(), 0, 0.0
    fd = None if dry else os.open(dev, os.O_WRONLY)
    try:
        while True:
            chunk = stream.read(4 << 20)
            if not chunk:
                break
            if fd is not None:
                off = 0
                while off < len(chunk):
                    off += os.write(fd, chunk[off:])
            else:
                time.sleep(0.03)     # a dry run still has to look like work
            written += len(chunk)
            now = time.time()
            if now - last > 0.25:
                last, el = now, now - t0
                rate = pos() / el if el else 0
                fields[2] = ("WRITTEN", f"{human(written)} expanded")
                scr.card_frame(
                    "WRITING" if not dry else "DRY RUN",
                    int(pos() * 100 / total) if total else 0, fields,
                    stat_line(rate, el, (total - pos()) / rate if rate else 0),
                    pulse=int(now * 2) % 2 == 0)
        if fd is not None:
            os.fsync(fd)
    finally:
        if fd is not None:
            os.close(fd)
        stream.close()

    fields[2] = ("WRITTEN", f"{human(written)} expanded")
    scr.card_frame("FLUSHING", 100, fields, f"{F}waiting on the card's own cache{X}")
    os.sync()
    el = time.time() - t0
    scr.card_frame("COMPLETE", 100, fields,
                   f"{G}{human(written)} written in {clock(el)}{X}")
    time.sleep(1.2)
    return written, el


# ── provision ─────────────────────────────────────────────────────────────────
def hash_password(pw):
    try:
        import crypt  # deprecated in 3.11, gone in 3.13; present on Mint 22.2's 3.12
        return crypt.crypt(pw, crypt.mksalt(crypt.METHOD_SHA512))
    except Exception:
        out = subprocess.run(["openssl", "passwd", "-6", "-stdin"],
                             input=pw, capture_output=True, text=True)
        if out.returncode != 0:
            raise RuntimeError("no crypt module and openssl refused")
        return out.stdout.strip()


def tq(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def custom_toml(conf, pw_hash):
    lines = [
        "# George — written by the SD card programmer. Applied on first boot,",
        "# then removed by the Pi itself.",
        "config_version = 1", "",
        "[system]", f'hostname = "{tq(conf["HOSTNAME"])}"', "",
        "[user]", f'name = "{tq(conf["USERNAME"])}"',
        f'password = "{tq(pw_hash)}"', "password_encrypted = true", "",
        "[ssh]", "enabled = true", "password_authentication = true",
    ]
    if conf["SSH_AUTHORIZED_KEY"]:
        lines.append(f'authorized_keys = [ "{tq(conf["SSH_AUTHORIZED_KEY"])}" ]')
    if conf["WIFI_SSID"]:
        lines += ["", "[wlan]", f'ssid = "{tq(conf["WIFI_SSID"])}"',
                  f'password = "{tq(conf["WIFI_PASSWORD"])}"',
                  "password_encrypted = false", "hidden = false",
                  f'country = "{tq(conf["WIFI_COUNTRY"])}"']
    lines += ["", "[locale]", f'keymap = "{tq(conf["KEYMAP"])}"',
              f'timezone = "{tq(conf["TIMEZONE"])}"', ""]
    return "\n".join(lines)


def wait_for(path, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        if os.path.exists(path):
            return True
        time.sleep(0.5)
    return False


def provision(scr, dev, conf, pw_hash, extras, dry):
    if dry:
        scr.ok("dry run — custom.toml not written")
        return
    subprocess.run(["partprobe", dev], capture_output=True)
    subprocess.run(["blockdev", "--rereadpt", dev], capture_output=True)
    subprocess.run(["udevadm", "settle"], capture_output=True)
    part = partition_of(dev, 1)
    if not wait_for(part):
        scr.die(f"boot partition never appeared at {part} — reseat the card and run again")

    mnt = tempfile.mkdtemp(prefix="dmflash-")
    out = subprocess.run(["mount", part, mnt], capture_output=True, text=True)
    if out.returncode != 0:
        scr.die(f"could not mount {part}: {out.stderr.strip()}")
    try:
        path = os.path.join(mnt, "custom.toml")
        with open(path, "w") as fh:
            fh.write(custom_toml(conf, pw_hash))
        os.chmod(path, 0o600)
        scr.ok("custom.toml — hostname · user · ssh · wi-fi · locale")
        if extras and os.path.isdir(extras):
            dest = os.path.join(mnt, "dm01")
            os.makedirs(dest, exist_ok=True)
            n = 0
            for f in sorted(os.listdir(extras)):
                if f.endswith((".py", ".md")):
                    shutil.copy2(os.path.join(extras, f), dest)
                    n += 1
            if n:
                scr.ok(f"{n} camera files staged at /boot/firmware/dm01/")
        os.sync()
    finally:
        subprocess.run(["umount", mnt], capture_output=True)
        os.rmdir(mnt)


# ── flow ──────────────────────────────────────────────────────────────────────
def choose_device(scr, forced):
    devs = candidates()
    scr.screen(1, "TARGET")
    if not devs:
        scr.warn("no removable card found")
        scr.note("seat the microSD in a reader and run this again")
        show_cursor()
        sys.exit(1)
    for i, d in enumerate(devs, 1):
        model = (d.get("model") or "unknown").strip()
        tran = (d.get("tran") or "?").upper()
        scr.line(f"{G}[{i}]{X}  {W}{d['path']:<12}{X}{G}{human(d['size']):>10}{X}"
                 f"   {M}{tran:<5}{X}{F}{model}{X}")
    scr.row += 1
    if forced:
        hit = [d for d in devs if d["path"] == forced]
        if not hit:
            scr.die(f"{forced} is not in the removable list — refusing")
        return hit[0]
    if len(devs) == 1:
        scr.note("only one removable device — selected")
        time.sleep(0.8)
        return devs[0]
    raw = scr.ask(f"SELECT [1-{len(devs)}]")
    if not raw.isdigit() or not (1 <= int(raw) <= len(devs)):
        scr.die("no target selected")
    return devs[int(raw) - 1]


def confirm(scr, dev):
    scr.row += 1
    scr.line(f"{NO}{B}EVERYTHING ON {dev['path']} ({human(dev['size'])}) WILL BE DESTROYED{X}")
    scr.note("check that size against the card in your hand")
    scr.row += 1
    if scr.ask("TYPE 'WRITE' TO PROCEED") != "WRITE":
        scr.die("not confirmed — nothing was written")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", help="skip selection, e.g. /dev/sda")
    ap.add_argument("--image", help="path or URL, overrides dmflash.conf")
    ap.add_argument("--details", action="store_true", help="unmask values — not on camera")
    ap.add_argument("--dry-run", action="store_true", help="rehearse; touches nothing")
    ap.add_argument("--yes", action="store_true", help="skip the WRITE confirmation")
    ap.add_argument("--hold", type=float, default=6.0,
                    help="seconds to hold the boot lockup — long enough to film")
    args = ap.parse_args()

    if sys.platform != "linux":
        print("This runs on the George box, not here.")
        sys.exit(1)
    if os.geteuid() != 0 and not args.dry_run:
        os.execvp("sudo", ["sudo", "-E", sys.executable] + sys.argv)

    conf = load_conf(CONF)
    if args.image:
        conf["IMAGE"] = args.image

    scr = Screen(details=args.details or os.path.exists(DETAILS_FLAG))
    # Force true black regardless of the terminal's profile, and put it back on
    # the way out. OSC 11/10 set the pair; 111/110 reset them.
    sys.stdout.write("\033]11;#000000\007\033]10;#ffffff\007")
    hide_cursor()
    signal.signal(signal.SIGINT, lambda *_: (show_cursor(), sys.exit(130)))
    cache = os.path.expanduser("~/.cache/dmflash")

    try:
        scr.boot("SD CARD PROGRAMMER" if not args.dry_run else "DRY RUN")
        time.sleep(args.hold)

        scr.screen(0, "SELF TEST")
        for label, fn in [
            ("PRIVILEGE", lambda: "ROOT" if os.geteuid() == 0 else "USER"),
            ("HOST", lambda: os.uname().nodename.upper() if scr.details else "NODE 01"),
            ("REMOVABLE", lambda: f"{len(candidates())} DEVICE(S)"),
            ("IMAGE CACHE", lambda: "STAGED" if find_staged([HERE, cache]) else "EMPTY — WILL FETCH"),
            ("MARK", lambda: "logo.art" if os.path.exists(LOGO_ART) else "FALLBACK"),
        ]:
            scr.w(at(scr.row, 5) + f"{M}{label:<14}{X}{E}{'·' * 20}{X} ")
            scr.flush()
            time.sleep(0.22)
            try:
                scr.w(f"{G}{fn()}{X}")
            except Exception as exc:
                scr.w(f"{NO}FAIL — {exc}{X}")
            scr.row += 1
            scr.flush()
        time.sleep(0.8)

        dev = choose_device(scr, args.device)
        img = resolve_image(scr, conf["IMAGE"], cache)

        scr.screen(2, "SOURCE")
        scr.field("image", os.path.basename(img))
        scr.field("size", human(os.path.getsize(img))
                  + (" compressed" if img.endswith(".xz") else ""))
        scr.field("target", f"{dev['path']}   {human(dev['size'])}")
        time.sleep(1.0)

        scr.screen(3, "CREDENTIALS")
        if not conf["WIFI_SSID"]:
            conf["WIFI_SSID"] = scr.ask("WI-FI NETWORK")
        pw = conf["PASSWORD"] or scr.secret(f"PASSWORD FOR {conf['USERNAME'].upper()}")
        if not pw:
            scr.die("a password is required — the Pi has no screen to set one on")
        if conf["WIFI_SSID"] and not conf["WIFI_PASSWORD"]:
            conf["WIFI_PASSWORD"] = scr.secret("WI-FI PASSWORD")
        conf["PASSWORD"] = pw
        pw_hash = hash_password(pw)
        scr.row += 1
        scr.field("network", scr.mask(conf["WIFI_SSID"]))
        scr.field("country", conf["WIFI_COUNTRY"])
        scr.field("timezone", conf["TIMEZONE"])
        scr.field("operator", conf["USERNAME"])
        scr.field("ssh key", "INSTALLED" if conf["SSH_AUTHORIZED_KEY"] else "PASSWORD ONLY")

        if not args.yes:
            confirm(scr, dev)
        if not args.dry_run:
            unmount_all(dev["path"])

        written, secs = write_image(scr, img, dev["path"], dev["size"], args.dry_run)

        scr.screen(5, "PROVISION")
        scr.ok(f"{human(written)} written in {clock(secs)}")
        # ../camera when the repo is intact, ./camera when only the flash dir
        # was copied to the box — the second is what actually happens.
        extras = next((p for p in (os.path.join(HERE, "camera"),
                                   os.path.join(os.path.dirname(HERE), "camera"))
                       if os.path.isdir(p)), None)
        provision(scr, dev["path"], conf, pw_hash, extras, args.dry_run)
        time.sleep(1.0)

        scr.screen(6, "READY", status="DONE")
        scr.field("unit", conf["HOSTNAME"])
        scr.field("board", "RASPBERRY PI 3 MODEL A+")
        scr.field("sensor", "SONY IMX477 · HQ CAMERA")
        scr.field("reach it", f"ssh {conf['USERNAME']}@{conf['HOSTNAME']}.local")
        scr.row += 1
        scr.note("pull the card · ribbon before power · first boot ~90 seconds")
        scr.row += 1
        scr.w(at(scr.row, 5) + E + "─" * min(64, scr.cols - 10) + X + "\n\n")
        scr.flush()
    finally:
        show_cursor()
        sys.stdout.write("\033]111\007\033]110\007")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
