"""
live_buzzbee.py - BuzzBee delivery robot: SEE (camera + YOLO) -> DECIDE (state machine) -> ACT (command).

  python src/vision/live_buzzbee.py --source 0                         # laptop webcam
  python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.1.5     # IP Webcam app (port 8080)
  python src/vision/live_buzzbee.py --app droidcam --phone-ip 192.168.1.5     # DroidCam app (port 4747)
  python src/vision/live_buzzbee.py --source http://192.168.1.5:8080/video   # or give any stream URL yourself
  python src/vision/live_buzzbee.py --source dataset/test/images --shuffle     # replay still images (no camera)
  python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.1.5 --esp-ip 192.168.137.200   # full robot
  python src/vision/live_buzzbee.py --selftest                         # checks the decision logic, no camera needed

Keys:  SPACE = Start / Start again   C = learn floor colour   D = change destination (while stopped)   E = EMERGENCY STOP   S = screenshot   F = fullscreen on/off   Q or ESC = quit

THE RULES (what the robot does)
  men's / women's restroom = the two target destinations. BOTH must be reached, in whatever order the camera sees them.
    reached first  -> STOP, beep, "First BuzzBee Delivery Done!", then drive on
    reached second -> STOP, beep, "All BuzzBee Delivery Done!", then drive on to the exit
    a target seen again after its delivery -> "BuzzBee's Done There" (keeps driving, no second delivery)
  exit = end destination. Only counts after BOTH deliveries. Then STOP, "BuzzBee's Done for the Day!".
       Signs seen afterwards are still shown, with "Press Start to use BuzzBee Delivery Again".
       Exit seen too early -> ignored ("Exit seen - N delivery left").
  slippery_floor = "BuzzBee is Slowing Down" (SLOW) while it is visible (or only when near: --slow-h).
  no_entry = STOP (pause), "BuzzBee Can't Go Here", then TURN until the sign is out of view, then search again.
COMMANDS sent to the ESP32 over UDP (only printed when --esp-ip is not given): GO, SLOW, STOP, TURN, TURNL, BEEP, plus LED:R / LED:OFF.
SAFETY: starts in READY (does not move until SPACE). E = emergency stop. No camera frames for 1 s -> STOP.
        Turning ends by what the camera sees, never by a timer. A turn that finds nothing for 20 s -> STOP ("lost").
        Waiting times (pause, dwell) are pauses with the motors stopped, not timed driving.
OBSTACLES: camera only. FloorGuard learns the floor colour (press C while facing clear floor). If the floor ahead is
        blocked, GO/SLOW is replaced by a spin (TURN / TURNL) toward the freer side. It refuses to drive until the floor is learned.
        Turn it off with --no-avoid. Not used when replaying still images.
DISTANCE: "reached" = the sign's box height is >= --reach-h of the frame height (bigger = closer). These
        defaults are GUESSES: calibrate them on the real robot with the phone mounted.
"""
import argparse
import csv
import random
import socket
import sys
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

TARGETS = {"mens_restroom": "Men's Restroom", "womens_restroom": "Women's Restroom"}
# Destination choices: which restroom(s) BuzzBee must deliver to before it goes to the exit.
#   both = men's + women's (any order)   mens / womens = just one   exit = no delivery, go straight to the exit
DESTS = {"both": ["mens_restroom", "womens_restroom"], "mens": ["mens_restroom"],
         "womens": ["womens_restroom"], "exit": []}
DEST_ORDER = ["both", "mens", "womens", "exit"]
CLASSES = ["exit", "mens_restroom", "womens_restroom", "no_entry", "slippery_floor"]
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


# =============================================================================== DECIDE
@dataclass
class Config:
    n_confirm: int = 3        # frames in a row a sign must be seen before it counts
    n_reach: int = 4          # frames in a row it must be close enough to count as "reached"
    reach_h: float = 0.30     # box height / frame height for target + exit "reached"
    noentry_h: float = 0.25   # no_entry reacts when its box is at least this tall
    slow_h: float = 0.0       # slippery_floor slows when box at least this tall (0 = whenever visible)
    pause: float = 1.5        # seconds stopped when a no_entry sign is hit, before turning
    dwell: float = 3.0        # seconds stopped (with beep) after a delivery
    turn_clear: int = 20      # frames with no_entry out of view -> stop turning
    turn_wanted: int = 5      # ...or this many if a wanted sign is already in view
    turn_timeout: float = 20.0  # turning this long without success -> STOP (lost)


@dataclass
class Det:
    name: str
    conf: float
    box: tuple      # x1, y1, x2, y2 in pixels
    hfrac: float    # box height / frame height


@dataclass
class Decision:
    cmd: str
    state: str
    banner: str
    sub: str = ""
    events: list = field(default_factory=list)


class Track:
    """Counts consecutive frames; forgives a single missed frame (flicker)."""

    def __init__(self):
        self.n = 0
        self.miss = 0

    def update(self, present):
        if present:
            self.n += 1
            self.miss = 0
        else:
            self.miss += 1
            if self.miss >= 2:
                self.n = 0
        return self.n


class Brain:
    def __init__(self, cfg=None, autostart=False, dest="both"):
        self.cfg = cfg or Config()
        self.dest, self.targets = dest, list(DESTS[dest])
        self.seen = defaultdict(Track)
        self.near = defaultdict(Track)
        self.ne_absent = 0
        self.until = 0.0
        self.turn_start = 0.0
        self.dwell_msg = ""
        self.reset()
        self.state = "RUNNING" if autostart else "READY"

    def reset(self):
        self.delivered = []          # order in which targets were reached
        self.state = "RUNNING"
        self.seen.clear()            # signs must be re-confirmed from fresh frames after (re)start
        self.near.clear()
        self.ne_absent = 0

    # ---- operator buttons
    def start(self):
        if self.state in ("READY", "FINISHED", "LOST", "ESTOP"):
            self.reset()

    def estop(self):
        self.state = "ESTOP"

    def set_dest(self, name):
        """Change the destination. Only allowed while the robot is stopped."""
        if self.state not in ("READY", "FINISHED", "LOST", "ESTOP"):
            print("Destination can only be changed while stopped (E = emergency stop first).")
            return False
        self.dest, self.targets, self.delivered = name, list(DESTS[name]), []
        print(f"[DEST] {name}: " + (" + ".join(TARGETS[c] for c in self.targets) + " -> Exit" if self.targets else "Exit only"))
        return True

    def next_dest(self):
        self.set_dest(DEST_ORDER[(DEST_ORDER.index(self.dest) + 1) % len(DEST_ORDER)])

    # ---- helpers
    def _thr(self, c):
        return {"no_entry": self.cfg.noentry_h, "slippery_floor": self.cfg.slow_h}.get(c, self.cfg.reach_h)

    def _pending(self):
        return [c for c in self.targets if c not in self.delivered]

    def update(self, dets, t):
        cfg = self.cfg
        best = {}
        for d in dets:
            best[d.name] = max(best.get(d.name, 0.0), d.hfrac)
        for c in CLASSES:
            p = c in best
            self.seen[c].update(p)
            self.near[c].update(p and best[c] >= self._thr(c))
        self.ne_absent = 0 if "no_entry" in best else self.ne_absent + 1
        conf = lambda c: self.seen[c].n >= cfg.n_confirm
        reached = lambda c: self.near[c].n >= cfg.n_reach
        any_sign = any(conf(c) for c in CLASSES)
        s, ev = self.state, []

        if s == "READY":
            return Decision("STOP", s, "Press SPACE to start BuzzBee Delivery")
        if s == "ESTOP":
            return Decision("STOP", s, "EMERGENCY STOP", "Press SPACE to start again")
        if s == "LOST":
            return Decision("STOP", s, "BuzzBee is lost - stopped", "Press SPACE to start again")
        if s == "FINISHED":
            return Decision("STOP", s, "BuzzBee's Done for the Day!",
                            "Press Start to use BuzzBee Delivery Again" if any_sign else "")
        if s == "DWELL":
            if t < self.until:
                return Decision("STOP", s, self.dwell_msg)
            self.state = s = "RUNNING"
        if s == "NOENTRY_PAUSE":
            if t < self.until:
                return Decision("STOP", s, "BuzzBee Can't Go Here")
            self.state = s = "TURNING"
            self.turn_start = t
        if s == "TURNING":
            wanted = (self._pending() and any(conf(c) for c in self._pending())) or \
                     (not self._pending() and conf("exit"))
            if self.ne_absent >= cfg.turn_clear or (self.ne_absent >= cfg.turn_wanted and wanted):
                self.state = s = "RUNNING"
            elif t - self.turn_start > cfg.turn_timeout:
                self.state = "LOST"
                return Decision("STOP", "LOST", "BuzzBee is lost - stopped", "Press SPACE to start again")
            else:
                return Decision("TURN", s, "BuzzBee Can't Go Here", "Turning to look for the destination")

        # ---- RUNNING, highest priority first
        if self.near["no_entry"].n >= cfg.n_confirm:
            self.state, self.until = "NOENTRY_PAUSE", t + cfg.pause
            return Decision("STOP", "NOENTRY_PAUSE", "BuzzBee Can't Go Here")
        for c in sorted(self._pending(), key=lambda c: -best.get(c, 0)):
            if reached(c):
                self.delivered.append(c)
                self.dwell_msg = "All BuzzBee Delivery Done!" if not self._pending() else "First BuzzBee Delivery Done!"
                self.state, self.until = "DWELL", t + cfg.dwell
                return Decision("STOP", "DWELL", self.dwell_msg, TARGETS[c], ["BEEP"])
        if reached("exit"):
            if not self._pending():
                self.state = "FINISHED"
                return Decision("STOP", "FINISHED", "BuzzBee's Done for the Day!")
            left = len(self._pending())
            return Decision("GO", "RUNNING", f"Exit seen - {left} deliver{'y' if left == 1 else 'ies'} left")
        if self.near["slippery_floor"].n >= cfg.n_confirm:
            return Decision("SLOW", "RUNNING", "BuzzBee is Slowing Down")
        pend_seen = [c for c in self._pending() if conf(c)]
        done_seen = [c for c in self.delivered if conf(c)]
        if pend_seen:
            return Decision("GO", "RUNNING", f"Heading to {TARGETS[pend_seen[0]]}")
        if done_seen:
            return Decision("GO", "RUNNING", "BuzzBee's Done There")
        other_seen = [c for c in TARGETS if c not in self.targets and conf(c)]
        if other_seen:
            return Decision("GO", "RUNNING", f"{TARGETS[other_seen[0]]} - not the assigned destination")
        if not self._pending():
            return Decision("GO", "RUNNING", "Heading to the Exit")
        return Decision("GO", "RUNNING", "BuzzBee is searching")


def led_for(dec):
    """Red LED: on while the robot is stopped at a reached destination (same moment as the buzzer beep)."""
    return "R" if dec.state == "DWELL" else "OFF"


# =============================================================================== ACT
class Commander:
    """Sends GO / SLOW / STOP / TURN / BEEP to the ESP32 over UDP.
    Without --esp-ip it only prints the commands (dry run, same as before)."""
    HEARTBEAT = 0.1      # resend the current command this often; the ESP32 stops if it hears nothing for 0.5 s

    def __init__(self, esp_ip=None, port=4210):
        self.addr = (esp_ip, port) if esp_ip else None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if esp_ip else None
        self.last = None
        self.last_tx = 0.0
        self.last_led, self.led_tx = None, 0.0
        if self.addr:
            print(f"[CMD] sending to ESP32 at {esp_ip}:{port}")
        else:
            print("[CMD] dry run (no --esp-ip): commands are only printed")

    def _tx(self, cmd):
        if self.sock:
            try:
                self.sock.sendto(cmd.encode(), self.addr)
            except OSError as e:
                print(f"[CMD] send failed: {e}")

    def send(self, cmd):
        now = time.monotonic()
        if cmd != self.last:
            print(f"[CMD] {cmd}")
            self.last = cmd
            self._tx(cmd)
            self.last_tx = now
        elif now - self.last_tx >= self.HEARTBEAT:
            self._tx(cmd)
            self.last_tx = now

    def led(self, code):
        """Red LED on the ESP32: R / OFF. Resent like a heartbeat; the ESP32 turns it off if it goes quiet."""
        now = time.monotonic()
        if code != self.last_led:
            print(f"[LED] {code}")
            self.last_led = code
            self._tx(f"LED:{code}")
            self.led_tx = now
        elif now - self.led_tx >= self.HEARTBEAT:
            self._tx(f"LED:{code}")
            self.led_tx = now

    def one_shot(self, cmd):
        print(f"[CMD] {cmd}")
        for _ in range(2):            # UDP can drop a packet, so send twice
            self._tx(cmd)


# =============================================================================== SEE
class YoloDetector:
    def __init__(self, path, conf, imgsz, device):
        from ultralytics import YOLO
        self.model, self.conf, self.imgsz, self.device = YOLO(path), conf, imgsz, device

    def __call__(self, frame):
        h = frame.shape[0]
        r = self.model.predict(frame, conf=self.conf, imgsz=self.imgsz, device=self.device, verbose=False)[0]
        names = r.names
        out = []
        for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
            out.append(Det(names[int(k)], float(c), tuple(b), (b[3] - b[1]) / h))
        return out


class LatestFrame:
    """Reads the camera in a thread and keeps ONLY the newest frame, so a slow loop never lags behind the stream."""

    def __init__(self, cap):
        self.cap, self.frame, self.ts, self.seq, self.alive = cap, None, 0.0, 0, True
        self.lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while self.alive:
            ok, f = self.cap.read()
            if not ok:
                time.sleep(0.05)
                continue
            with self.lock:
                self.frame, self.ts, self.seq = f, time.monotonic(), self.seq + 1

    def get(self):
        with self.lock:
            return self.frame, self.ts, self.seq

    def stop(self):
        self.alive = False


class ImageFolder:
    """Plays a folder of still images like a camera: each image is repeated --hold frames, so the
    'seen N frames in a row' rules work. If a labels/ folder sits next to images/, the true class is shown."""

    def __init__(self, cv2, path, hold=8, shuffle=False):
        self.cv2, self.hold, self.i, self.n, self.cur, self.new = cv2, max(1, hold), 0, 0, None, False
        pth = Path(path)
        self.files = [pth] if pth.is_file() else sorted(f for f in pth.iterdir() if f.suffix.lower() in IMG_EXT)
        if shuffle:
            random.Random(0).shuffle(self.files)

    def isOpened(self):
        return bool(self.files)

    def set(self, *a):
        pass

    def release(self):
        pass

    def truth(self):
        f = self.files[min(self.i, len(self.files) - 1)]
        lab = f.parent.parent / "labels" / (f.stem + ".txt")
        if not lab.exists():
            return ""
        ids = sorted({int(l.split()[0]) for l in lab.read_text().splitlines() if l.strip()})
        return ",".join(CLASSES[i] for i in ids if i < len(CLASSES))

    def tag(self):
        f = self.files[min(self.i, len(self.files) - 1)]
        t = self.truth()
        return f"{f.name[:28]}" + (f" (truth: {t})" if t else "")

    def read(self):
        while self.cur is None:
            if self.i >= len(self.files):
                return False, None
            self.cur = self.cv2.imread(str(self.files[self.i]))
            if self.cur is None:
                self.i += 1
            else:
                self.new = True
        frame = self.cur.copy()
        self.n += 1
        if self.n >= self.hold:
            self.i, self.n, self.cur = self.i + 1, 0, None
        return True, frame


# =============================================================================== OBSTACLE AVOIDANCE (vision only)
class FloorGuard:
    """Camera-only wall / obstacle avoidance (no sensors).

    Idea: the patch of floor right in front of the robot tells us what 'floor' looks like (colour in CIELAB).
    Every frame, the near part of the image (a band low in the frame) is compared with that colour. Floor pixels
    are 'free'; anything else (a wall, a box, a person's legs) is 'not floor'. When a wall gets close, its bottom
    edge moves down into the band and the share of floor in the band's centre drops. If the centre is not
    free enough, GO/SLOW is replaced by a spin toward the side with more floor, until the centre is free again.
    Signs, STOP and TURN commands from the Brain pass through untouched."""
    GAP = 3                                  # this many floor-less rows in a row ends a column's free path (grout lines are thinner)
    SMALL = (160, 120)                       # analysis size (fast on a laptop CPU)
    PATCH = (0.72, 0.94, 0.30, 0.70)         # calibration patch: rows, cols (fractions) = floor just ahead of the robot

    def __init__(self, band_top=0.62, floor_min=0.55, timeout=15.0, side_min=0.35, back_time=0.6, min_turn=0.4):
        self.band_top, self.floor_min, self.timeout, self.side_min = band_top, floor_min, timeout, side_min
        self.back_time, self.min_turn = back_time, min_turn   # reverse for back_time s, then turn at least min_turn s
        self.mean = self.tol = None
        self.mask = None
        self.fr = (1.0, 1.0, 1.0)            # floor share in the left / centre / right third of the near band
        self.blocked, self.low, self.ok, self.dir, self.since = False, 0, 0, "TURN", 0.0
        self.status = "CALIBRATE: face clear floor, press C"

    @property
    def calibrated(self):
        return self.mean is not None

    def _lab(self, cv2, frame):
        small = cv2.resize(frame, self.SMALL, interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2LAB).astype("float32")

    def calibrate(self, cv2, frame):
        import numpy as np
        lab = self._lab(cv2, frame)
        h, w = lab.shape[:2]
        r0, r1, c0, c1 = self.PATCH
        patch = lab[int(h * r0):int(h * r1), int(w * c0):int(w * c1)].reshape(-1, 3)
        self.mean = patch.mean(axis=0)
        self.tol = np.clip(3.0 * patch.std(axis=0), [28, 7, 7], [60, 18, 18])   # L may vary (shading), colour less
        self.blocked, self.low, self.ok = False, 0, 0
        self.status = "floor learned"
        print(f"[FLOOR] calibrated (Lab mean {self.mean.round(0).tolist()}, tolerance {self.tol.round(0).tolist()})")

    def update(self, cv2, frame):
        """Measure how much of each box is free. Call once per frame.
        For every image column, walk UP from the bottom of the image while the pixels still look like floor.
        A column is 'free' only if its floor reaches the trigger line (--floor-row) without a break. So a thin
        bar lying across the floor ends every column it crosses, however thin it is. Each box's number is the
        share of its columns that are free."""
        import numpy as np
        if not self.calibrated:
            self.mask = None
            return
        lab = self._lab(cv2, frame)
        d = np.abs(lab - self.mean)
        m = ((d[..., 0] <= self.tol[0]) & (d[..., 1] <= self.tol[1]) & (d[..., 2] <= self.tol[2])).astype("uint8")
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), "uint8"))
        self.mask = m
        h, w = m.shape
        alive = np.ones(w, bool)
        gap = np.zeros(w, int)
        for y in range(int(h * 0.97) - 1, int(h * self.band_top) - 1, -1):
            gap = np.where(m[y] == 0, gap + 1, 0)
            alive &= gap < self.GAP
        free = alive.astype(float)
        t = w // 3
        self.fr = (float(free[:t].mean()), float(free[t:2 * t].mean()), float(free[2 * t:].mean()))

    def reset(self):
        self.blocked, self.low, self.ok = False, 0, 0

    def _want(self, margin=0.0):
        """Which way the car should turn for the current three box values (None = path is fine).
        Centre box blocked  -> turn toward the freer side.
        Only the LEFT box blocked  -> turn right.   Only the RIGHT box blocked -> turn left.
        Both side boxes blocked but the centre is free = a gap between obstacles -> keep going."""
        l, c, r = self.fr
        left_bad = l < self.side_min + margin if self.side_min > 0 else False
        right_bad = r < self.side_min + margin if self.side_min > 0 else False
        if c < self.floor_min + margin:
            return "TURNL" if l > r else "TURN"
        if left_bad and not right_bad:
            return "TURN"
        if right_bad and not left_bad:
            return "TURNL"
        return None

    def filter(self, cmd, now):
        """Returns the command that is safe to send."""
        if cmd not in ("GO", "SLOW"):
            self.reset()
            return cmd
        if not self.calibrated:
            return "STOP"                                  # never drive without knowing what the floor looks like
        if not self.blocked:
            want = self._want()
            self.low = self.low + 1 if want else 0
            if self.low >= 2:                               # 2 frames in a row, so one bad frame does nothing
                self.blocked, self.ok, self.since, self.dir = True, 0, now, want
                l, c, r = self.fr
                print(f"[FLOOR] blocked (L{l:.2f} C{c:.2f} R{r:.2f}) -> {self.dir}")
        else:
            if now - self.since >= self.back_time + self.min_turn:      # always finish the back-up and a short turn first
                self.ok = self.ok + 1 if self._want(0.15) is None else 0   # must be clearly free again
            else:
                self.ok = 0
            if self.ok >= 2:
                self.blocked = False
                self.low = 0
                print("[FLOOR] clear")
        if self.blocked:
            if now - self.since > self.timeout:
                self.status = "STUCK - stopped (press C on clear floor)"
                return "STOP"
            if now - self.since < self.back_time:
                self.status = "OBSTACLE - backing up"
                return "BACK"
            self.status = f"OBSTACLE - turning {'left' if self.dir == 'TURNL' else 'right'}"
            return self.dir
        self.status = "path clear"
        return cmd

    def overlay(self, cv2, frame):
        """Draws the near band, the free-space shares and the non-floor area in red."""
        import numpy as np
        out = frame.copy()
        h, w = out.shape[:2]
        y0, y1 = int(h * self.band_top), int(h * 0.97)
        if self.mask is not None:
            m = cv2.resize(self.mask, (w, h), interpolation=cv2.INTER_NEAREST)
            red = out.copy()
            red[:, :] = (0, 0, 255)
            bad = (m == 0)
            bad[:y0] = False
            bad[y1:] = False
            out[bad] = (0.65 * out[bad] + 0.35 * red[bad]).astype("uint8")
        sc = h / 480.0
        limits = (self.side_min if self.side_min > 0 else -1, self.floor_min, self.side_min if self.side_min > 0 else -1)
        for i, v in enumerate(self.fr):                   # each box is green when free, red when it counts as blocked
            bad = (not self.calibrated) or v < limits[i]
            col = (0, 0, 255) if bad else (0, 200, 0)
            x0, x1 = w * i // 3, w * (i + 1) // 3
            cv2.rectangle(out, (x0 + 1, y0), (x1 - 2, y1), col, 2)
            cv2.putText(out, f"{v:.2f}", (x0 + 8, y0 + int(24 * sc)), cv2.FONT_HERSHEY_SIMPLEX, 0.7 * sc, col, 2)
        scol = (0, 0, 255) if self.blocked or not self.calibrated else (0, 200, 0)
        cv2.putText(out, self.status, (8, int(28 * sc)), cv2.FONT_HERSHEY_SIMPLEX, 0.7 * sc, scol, 2)
        return out


# =============================================================================== DISPLAY
COLORS = {"GO": (70, 160, 60), "SLOW": (0, 165, 255), "STOP": (50, 50, 220), "TURN": (180, 80, 160)}
BOX = {"exit": (80, 200, 80), "mens_restroom": (230, 160, 40), "womens_restroom": (200, 90, 230),
       "no_entry": (60, 60, 230), "slippery_floor": (0, 215, 255)}


def put_fit(cv2, img, text, x, y, max_w, scale=0.8, color=(255, 255, 255), thick=2):
    while scale > 0.35 and cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)[0][0] > max_w:
        scale -= 0.05
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def put_right(cv2, img, text, x_right, y, max_w, scale=0.8, color=(255, 255, 255), thick=2):
    while scale > 0.35 and cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)[0][0] > max_w:
        scale -= 0.05
    w = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)[0][0]
    cv2.putText(img, text, (x_right - w, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def draw(cv2, frame, dets, dec, brain, fps, lat_ms, cmd, tag="", W=1280, H=720):
    """Builds the whole screen on a FIXED W x H canvas. The camera image is letterboxed into the middle, so the
    window never changes size and the text is always the same readable size, whatever the image size is."""
    import numpy as np
    k = H / 720.0
    cv = np.full((H, W, 3), (28, 26, 24), np.uint8)
    bh, sh, ph = int(H * 0.115), int(H * 0.05), int(H * 0.19)
    top, bot = bh + sh, H - ph

    # ---- camera image, letterboxed
    fh, fw = frame.shape[:2]
    s = min(W / fw, (bot - top) / fh)
    nw, nh = max(1, int(fw * s)), max(1, int(fh * s))
    ox, oy = (W - nw) // 2, top + ((bot - top) - nh) // 2
    cv[top:bot] = (14, 14, 14)
    cv[oy:oy + nh, ox:ox + nw] = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    font, fs = cv2.FONT_HERSHEY_SIMPLEX, 0.7 * k
    for d in dets:
        x1, y1, x2, y2 = d.box
        x1, x2, y1, y2 = int(ox + x1 * s), int(ox + x2 * s), int(oy + y1 * s), int(oy + y2 * s)
        col = BOX.get(d.name, (255, 255, 255))
        cv2.rectangle(cv, (x1, y1), (x2, y2), col, max(2, int(3 * k)))
        label = f"{d.name} {d.conf:.2f}  h={d.hfrac:.2f}"
        tw, th = cv2.getTextSize(label, font, fs, 2)[0]
        ly = min(max(y1, top + th + 10), bot - 4)
        cv2.rectangle(cv, (x1, ly - th - 10), (x1 + tw + 10, ly), col, -1)
        cv2.putText(cv, label, (x1 + 5, ly - 6), font, fs, (255, 255, 255), 2, cv2.LINE_AA)

    # ---- top: banner + sub line
    cv2.rectangle(cv, (0, 0), (W, bh), COLORS.get(cmd, (90, 90, 90)), -1)
    put_fit(cv2, cv, dec.banner, int(24 * k), int(bh * 0.68), W - int(48 * k), 1.6 * k, thick=max(2, int(3 * k)))
    if dec.sub:
        put_fit(cv2, cv, dec.sub, int(24 * k), bh + int(sh * 0.72), W - int(48 * k), 0.9 * k, (230, 230, 230), 2)

    # ---- bottom: delivery chips, status, hints
    m = int(16 * k)
    cw, ch, cy = (W - 4 * m) // 3, int(ph * 0.34), bot + int(ph * 0.07)
    chips = [("Men's Restroom", "mens_restroom"), ("Women's Restroom", "womens_restroom"), ("Exit", "exit")]
    for i, (label, key) in enumerate(chips):
        x = m + i * (cw + m)
        if key == "exit":
            done = brain.state == "FINISHED"
            txt = f"{label}: " + ("DONE" if done else "waiting")
        elif key not in brain.targets:
            done = False
            txt = f"{label}: not assigned"
        else:
            done = key in brain.delivered
            txt = f"{label}: " + (f"DELIVERED (#{brain.delivered.index(key) + 1})" if done else "waiting")
        cv2.rectangle(cv, (x, cy), (x + cw, cy + ch), (70, 160, 60) if done else (72, 70, 68), -1)
        put_fit(cv2, cv, txt, x + int(14 * k), cy + int(ch * 0.68), cw - int(28 * k), 0.85 * k, (255, 255, 255) if done else (200, 200, 200))
    y2 = cy + ch + int(ph * 0.25)
    put_fit(cv2, cv, f"DEST: {brain.dest.upper()}   STATE: {dec.state}   CMD: {cmd}", m, y2, int(W * 0.62), 0.9 * k)
    put_right(cv2, cv, f"{fps:.0f} FPS | {lat_ms:.0f} ms", W - m, y2, int(W * 0.3), 0.9 * k, (200, 255, 200))
    y3 = H - int(ph * 0.08)
    if tag:
        put_fit(cv2, cv, tag, m, y3, int(W * 0.42), 0.6 * k, (190, 190, 190), 1)
    put_right(cv2, cv, "SPACE start | C learn floor | D destination | E emergency stop | S screenshot | F fullscreen | Q quit", W - m, y3,
              int(W * 0.55), 0.6 * k, (190, 190, 190), 1)
    return cv


# =============================================================================== PHONE CAMERA APPS
PHONE_APPS = {                       # app -> (default port, video path)
    "ipwebcam": (8080, "/video"),    # IP Webcam (Android). If /video fails try --path /videofeed
    "droidcam": (4747, "/video"),    # DroidCam (Wi-Fi mode)
}


def resolve_source(source, app, phone_ip, port, path):
    """--phone-ip 192.168.1.5 (+ --app) -> http://192.168.1.5:8080/video. Otherwise --source is used as it is."""
    if not phone_ip:
        return source
    dport, dpath = PHONE_APPS[app]
    host = phone_ip.replace("http://", "").strip("/")
    if ":" not in host.split("@")[-1]:          # no port typed -> add the app's default (user:pass@ is allowed)
        host = f"{host}:{port or dport}"
    return f"http://{host}{path or dpath}"


# =============================================================================== MAIN LOOP
def run(a, detector=None):
    import cv2
    cfg = Config(a.n_confirm, a.n_reach, a.reach_h, a.noentry_h, a.slow_h, a.pause, a.dwell,
                 a.turn_clear, 5, a.turn_timeout)
    brain, cmdr = Brain(cfg, autostart=a.autostart, dest=a.dest), Commander(a.esp_ip, a.esp_port)
    if detector is None:
        detector = YoloDetector(a.model, a.conf, a.imgsz, a.device)
    s = str(a.source)
    folder = (not s.isdigit()) and Path(s).exists() and (Path(s).is_dir() or Path(s).suffix.lower() in IMG_EXT)
    src = int(s) if s.isdigit() else a.source
    cap = ImageFolder(cv2, a.source, a.hold, a.shuffle) if folder else cv2.VideoCapture(src)
    if not cap.isOpened():
        sys.exit(f"Cannot open video source {a.source}\n"
                "Phone stream: check the app is started ('Start server'), phone and laptop are on the SAME Wi-Fi,\n"
                "and open the URL in a browser first. IP Webcam alternative: --path /videofeed")
    guard = None if (folder or a.no_avoid) else FloorGuard(a.floor_row, a.floor_min, a.avoid_timeout, a.side_min, a.back_time)
    cur_frame = [None]
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    is_stream = isinstance(src, int) or str(src).lower().startswith(("http", "rtsp"))
    threaded = is_stream if a.threaded is None else a.threaded
    fps_cap = a.fps if a.fps else (5.0 if folder else 0.0)     # still images are replayed slowly enough to watch
    next_t = 0.0
    grab = LatestFrame(cap) if threaded else None

    logdir = Path(a.log_dir)
    logdir.mkdir(parents=True, exist_ok=True)
    shotdir = Path(a.shot_dir)
    logf = open(logdir / f"run_{datetime.now():%Y%m%d_%H%M%S}.csv", "w", newline="", encoding="utf-8")
    log = csv.writer(logf)
    log.writerow(["time", "state", "cmd", "banner", "event", "detections"])
    last_key, last_seq, fps, t_prev = None, -1, 0.0, time.monotonic()
    win = "BuzzBee"
    UI_W = a.ui_width
    UI_H = int(round(UI_W * 9 / 16))
    full = [False]
    if not a.headless:
        cv2.namedWindow(win, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(win, UI_W, UI_H)

    def handle(k, out=None):
        """Keys. Returns True to quit. Works even while waiting for camera frames."""
        if k == 32:
            brain.start()
        elif k in (ord("e"), ord("E")):
            brain.estop()
            cmdr.send("STOP")
        elif k in (ord("d"), ord("D")):
            brain.next_dest()
        elif k in (ord("c"), ord("C")):
            if guard and cur_frame[0] is not None:
                guard.calibrate(cv2, cur_frame[0])
            elif guard:
                print("[FLOOR] no camera frame yet")
        elif k in (ord("f"), ord("F")):
            full[0] = not full[0]
            cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN if full[0] else cv2.WINDOW_NORMAL)
            if not full[0]:
                cv2.resizeWindow(win, UI_W, UI_H)
        elif k in (ord("s"), ord("S")) and out is not None:
            shotdir.mkdir(parents=True, exist_ok=True)
            fn = shotdir / f"buzzbee_{datetime.now():%Y%m%d_%H%M%S_%f}"[:-3]
            cv2.imwrite(str(fn) + ".png", out)
            print("saved", fn.name + ".png")
        return k in (ord("q"), 27)

    print("BuzzBee ready. SPACE = start, C = learn floor, D = change destination, E = emergency stop, S = screenshot, F = fullscreen, Q/ESC = quit.")
    try:
        while True:
            if grab:
                frame, ts, seq = grab.get()
                if frame is None or seq == last_seq:
                    if frame is not None and time.monotonic() - ts > a.frame_timeout:
                        cmdr.send("STOP")           # camera lost: never keep driving blind
                        if a.headless:
                            break
                    time.sleep(0.003)
                    if not a.headless:
                        if handle(cv2.waitKey(1) & 0xFF):
                            break
                    continue
                last_seq, frame = seq, frame.copy()
            else:
                if fps_cap:
                    time.sleep(max(0.0, next_t - time.monotonic()))
                    next_t = time.monotonic() + 1.0 / fps_cap
                ok, frame = cap.read()
                if not ok:
                    print("End of images." if folder else "Video ended.")
                    break
                ts = time.monotonic()
                if folder and cap.new:
                    cap.new = False
                    print(f"[IMG] {cap.tag()}")
            dets = detector(frame)
            now = time.monotonic()
            dec = brain.update(dets, now)
            cmd = dec.cmd
            if guard:
                cur_frame[0] = frame
                guard.update(cv2, frame)
                cmd = guard.filter(cmd, now)
            cmdr.send(cmd)
            cmdr.led(led_for(dec))
            for e in dec.events:
                cmdr.one_shot(e)
            lat = (time.monotonic() - ts) * 1000
            fps = 0.9 * fps + 0.1 / max(now - t_prev, 1e-6) if fps else 1 / max(now - t_prev, 1e-6)
            t_prev = now
            key = (dec.state, cmd, dec.banner)
            if key != last_key or dec.events:
                log.writerow([datetime.now().isoformat(timespec="milliseconds"), dec.state, cmd, dec.banner,
                              "|".join(dec.events), ";".join(f"{d.name}:{d.conf:.2f}:{d.hfrac:.2f}" for d in dets)])
                logf.flush()
                last_key = key
                print(f"[{dec.state}] {dec.banner}" + (f"  ({dec.sub})" if dec.sub else ""))
            if a.headless:
                continue
            shown = guard.overlay(cv2, frame) if guard else frame
            out = draw(cv2, shown, dets, dec, brain, fps, lat, cmd, cap.tag() if folder else "", UI_W, UI_H)
            cv2.imshow(win, out)
            k = cv2.waitKey(1) & 0xFF
            if handle(k, out) or cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cmdr.one_shot("STOP")
        cmdr.led("OFF")
        if grab:
            grab.stop()
        cap.release()
        logf.close()
        cv2.destroyAllWindows()


# =============================================================================== SELF TEST
def selftest():
    cfg = Config()
    b = Brain(cfg)
    t = [0.0]

    def D(name, h=0.4):
        return Det(name, 0.9, (0, 0, 10, 10), h)

    def feed(names, secs=0.5, h=0.4, hs=None):
        r = None
        for _ in range(max(1, int(secs * 10))):
            t[0] += 0.1
            r = b.update([D(n, (hs or {}).get(n, h)) for n in names], t[0])
        return r

    def check(r, cmd, text, label):
        ok = r.cmd == cmd and text in (r.banner + " " + r.sub)
        print(("PASS " if ok else "FAIL ") + f"{label:58s} -> {r.cmd:5s} {r.banner} {r.sub}")
        assert ok, label

    check(feed([]), "STOP", "Press SPACE", "starts READY and does not move")
    b.start()
    check(feed([]), "GO", "searching", "after Start: drives, searching")
    check(feed(["slippery_floor"]), "SLOW", "Slowing Down", "slippery floor visible -> slow")
    check(feed([], 0.5), "GO", "searching", "slippery gone -> normal speed")
    r = feed(["no_entry"], 0.5)
    check(r, "STOP", "Can't Go Here", "no entry -> pause")
    check(feed([], 1.7), "TURN", "Can't Go Here", "after pause -> turn")
    check(feed(["no_entry"], 0.5), "TURN", "Can't Go Here", "still sees no_entry -> keeps turning")
    check(feed([], 2.2), "GO", "searching", "no_entry out of view -> search again")
    check(feed(["womens_restroom"], 0.5, h=0.1), "GO", "Heading to Women's", "target far away -> just approach")
    r = feed(["womens_restroom"], 0.5, h=0.4)
    check(r, "STOP", "First BuzzBee Delivery Done!", "first target reached (women's first)")
    assert b.delivered == ["womens_restroom"]
    check(feed(["womens_restroom"], 1.0), "STOP", "First BuzzBee Delivery Done!", "stays stopped during dwell")
    check(feed(["womens_restroom"], 3.0), "GO", "Done There", "sees women's again -> BuzzBee's Done There")
    check(feed(["exit"], 0.6), "GO", "Exit seen - 1 delivery left", "exit too early is ignored")
    r = feed(["mens_restroom"], 0.6)
    check(r, "STOP", "All BuzzBee Delivery Done!", "second target reached -> All done")
    check(feed([], 3.2), "GO", "Heading to the Exit", "then heads to exit")
    check(feed(["exit"], 0.6), "STOP", "Done for the Day!", "exit reached -> done for the day")
    check(feed([], 0.5), "STOP", "Done for the Day!", "stays stopped")
    r = feed(["mens_restroom"], 0.5)
    check(r, "STOP", "Press Start to use BuzzBee Delivery Again", "signs seen after finish -> Press Start hint")
    b.start()
    check(feed([]), "GO", "searching", "Start again -> new delivery, memory reset")
    assert b.delivered == []
    r = feed(["mens_restroom"], 0.5)
    check(r, "STOP", "First BuzzBee Delivery Done!", "new run: first delivery again")
    b.estop()
    check(feed([]), "STOP", "EMERGENCY STOP", "emergency stop")
    b.start(); feed([], 0.3)
    feed(["no_entry"], 0.5); feed([], 1.7)
    check(feed(["no_entry"], 21.0), "STOP", "lost", "turn cannot clear the sign for 20 s -> STOP (lost)")
    # ---- single destination: women's restroom only
    b = Brain(cfg, autostart=True, dest="womens")
    t[0] = 0.0
    check(feed([]), "GO", "searching", "dest=womens: drives, searching")
    check(feed(["mens_restroom"], 0.5), "GO", "not the assigned destination", "dest=womens: men's sign is ignored")
    check(feed(["womens_restroom"], 0.5), "STOP", "All BuzzBee Delivery Done!", "dest=womens: one delivery = all done")
    check(feed([], 3.2), "GO", "Heading to the Exit", "dest=womens: then heads to exit")
    check(feed(["exit"], 0.6), "STOP", "Done for the Day!", "dest=womens: exit -> done")
    assert b.set_dest("mens") and b.targets == ["mens_restroom"]
    # ---- exit only
    b = Brain(cfg, autostart=True, dest="exit")
    t[0] = 0.0
    check(feed(["mens_restroom"], 0.5), "GO", "not the assigned destination", "dest=exit: restroom sign ignored")
    check(feed(["exit"], 0.6), "STOP", "Done for the Day!", "dest=exit: exit reached -> done")
    # ---- cannot change destination while driving
    b = Brain(cfg, autostart=True)
    assert not b.set_dest("exit") and b.dest == "both"
    # ---- red LED + buzzer at a reached destination
    D_ = lambda cmd, st: Decision(cmd, st, "")
    assert led_for(D_("STOP", "DWELL")) == "R"
    for st, cm in (("RUNNING", "GO"), ("RUNNING", "SLOW"), ("NOENTRY_PAUSE", "STOP"), ("TURNING", "TURN"), ("FINISHED", "STOP"), ("READY", "STOP")):
        assert led_for(D_(cm, st)) == "OFF", st
    print("PASS red LED: on only while stopped at a reached destination")
    # ---- camera-only obstacle avoidance (FloorGuard) on synthetic frames
    import numpy as np, cv2
    rng = np.random.default_rng(0)
    def scene(wall=None):
        f = np.full((480, 640, 3), (150, 160, 170), np.uint8)
        f = np.clip(f.astype(int) + rng.integers(-6, 7, f.shape), 0, 255).astype(np.uint8)
        f[:230] = (70, 90, 200)                              # far wall / background colour
        if wall:
            y0, x0, x1 = wall
            f[y0:, x0:x1] = (40, 40, 200)                    # a wall-coloured obstacle in front
        return f
    g = FloorGuard(back_time=0)
    g.update(cv2, scene())
    assert g.filter("GO", 0.0) == "STOP", "no calibration -> no driving"
    print("PASS floor guard: refuses to drive before the floor is learned")
    g.calibrate(cv2, scene())
    g.update(cv2, scene()); assert g.filter("GO", 1.0) == "GO"
    print("PASS floor guard: clear floor -> GO")
    wall = scene((260, 150, 640))                            # wall covers centre + right, left is free
    for i in range(3):
        g.update(cv2, wall); c = g.filter("GO", 2.0 + i * 0.1)
    assert c == "TURNL", c
    print("PASS floor guard: wall ahead -> spins toward the free (left) side")
    assert g.filter("STOP", 2.5) == "STOP" and not g.blocked
    for i in range(3):
        g.update(cv2, scene()); c = g.filter("GO", 3.0 + i * 0.1)
    assert c == "GO", c
    print("PASS floor guard: STOP passes through; clear again -> GO")
    gs = FloorGuard(back_time=0); gs.calibrate(cv2, scene())
    for i in range(3):
        gs.update(cv2, scene((300, 0, 200))); c = gs.filter("GO", 10.0 + i * 0.1)
    assert c == "TURN", c
    print("PASS floor guard: obstacle only in the LEFT box -> turns right")
    gs = FloorGuard(back_time=0); gs.calibrate(cv2, scene())
    for i in range(3):
        gs.update(cv2, scene((300, 440, 640))); c = gs.filter("GO", 20.0 + i * 0.1)
    assert c == "TURNL", c
    print("PASS floor guard: obstacle only in the RIGHT box -> turns left")
    gs = FloorGuard(side_min=0, back_time=0); gs.calibrate(cv2, scene())
    for i in range(3):
        gs.update(cv2, scene((300, 0, 200))); c = gs.filter("GO", 30.0 + i * 0.1)
    assert c == "GO", c
    print("PASS floor guard: --side-min 0 ignores the side boxes")
    gs = FloorGuard(back_time=0); gs.calibrate(cv2, scene())
    gap = scene(); gap[300:, 0:200] = (40, 40, 200); gap[300:, 440:] = (40, 40, 200)
    for i in range(3):
        gs.update(cv2, gap); c = gs.filter("GO", 40.0 + i * 0.1)
    assert c == "GO", c
    print("PASS floor guard: obstacles on both sides, free centre -> drives through the gap")
    gb = FloorGuard(); gb.calibrate(cv2, scene())
    outs = []
    for t_, sc_ in ((0.0, wall), (0.1, wall), (0.4, wall), (0.8, wall), (0.9, None), (1.0, None), (1.1, None), (1.2, None)):
        gb.update(cv2, sc_ if sc_ is not None else scene()); outs.append(gb.filter("GO", t_))
    assert outs == ["GO", "BACK", "BACK", "TURNL", "TURNL", "TURNL", "TURNL", "GO"], outs
    print("PASS floor guard: obstacle -> backs up first, then turns, then resumes once clear")
    bar = scene(); bar[330:350, :] = (150, 90, 190)           # thin low bar across the whole path, floor on both sides of it
    gt = FloorGuard(back_time=0); gt.calibrate(cv2, scene())
    for i in range(3):
        gt.update(cv2, bar); c = gt.filter("GO", 50.0 + i * 0.1)
    assert c in ("TURN", "TURNL") and gt.fr[1] < 0.2, (c, gt.fr)
    print("PASS floor guard: a thin low bar across the path is detected")
    g2 = FloorGuard(timeout=2.0); g2.calibrate(cv2, scene())
    for i in range(3):
        g2.update(cv2, wall); g2.filter("GO", 0.1 * i)
    g2.update(cv2, wall); assert g2.filter("GO", 5.0) == "STOP"
    print("PASS floor guard: turns too long without a clear path -> STOP")
    print("\nALL DECISION-LOGIC CHECKS PASSED")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="webcam number or stream URL (DroidCam: http://IP:4747/video)")
    ap.add_argument("--app", choices=list(PHONE_APPS), default="ipwebcam", help="phone camera app (used with --phone-ip)")
    ap.add_argument("--phone-ip", default=None, help="phone IP shown in the app, e.g. 192.168.1.5")
    ap.add_argument("--port", type=int, default=None, help="override the app's default port")
    ap.add_argument("--path", default=None, help="override the video path, e.g. /videofeed")
    ap.add_argument("--model", default="models/best.pt")
    ap.add_argument("--dest", choices=list(DESTS), default="both",
                    help="both = men's + women's restroom then exit | mens | womens | exit (press D to change while stopped)")
    ap.add_argument("--no-avoid", action="store_true", help="turn off the camera-only wall/obstacle avoidance")
    ap.add_argument("--floor-row", type=float, default=0.62, help="the trigger line, as a fraction of image height from the top. An obstacle whose base is lower than this line (closer) counts. Lower number = reacts earlier")
    ap.add_argument("--floor-min", type=float, default=0.55, help="minimum share of the centre box that must be free before the car reacts (higher = reacts earlier)")
    ap.add_argument("--side-min", type=float, default=0.35, help="minimum floor share in the LEFT/RIGHT boxes; an obstacle only in the left box turns right and vice versa (0 = ignore the side boxes)")
    ap.add_argument("--back-time", type=float, default=0.6, help="seconds to reverse before turning away from an obstacle (0 = no reversing)")
    ap.add_argument("--avoid-timeout", type=float, default=15.0, help="seconds of avoiding before the robot gives up and stops")
    ap.add_argument("--esp-ip", default=None, help="ESP32 IP address (printed in its Serial Monitor); omit for dry run")
    ap.add_argument("--esp-port", type=int, default=4210)
    ap.add_argument("--conf", type=float, default=0.5)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default=None, help="e.g. 0 for GPU, cpu")
    ap.add_argument("--reach-h", type=float, default=Config.reach_h)
    ap.add_argument("--noentry-h", type=float, default=Config.noentry_h)
    ap.add_argument("--slow-h", type=float, default=Config.slow_h)
    ap.add_argument("--n-confirm", type=int, default=Config.n_confirm)
    ap.add_argument("--n-reach", type=int, default=Config.n_reach)
    ap.add_argument("--pause", type=float, default=Config.pause)
    ap.add_argument("--dwell", type=float, default=Config.dwell)
    ap.add_argument("--turn-clear", type=int, default=Config.turn_clear)
    ap.add_argument("--turn-timeout", type=float, default=Config.turn_timeout)
    ap.add_argument("--frame-timeout", type=float, default=1.0)
    ap.add_argument("--ui-width", type=int, default=1280, help="window width in pixels (height is 9/16 of it); use 1000 on a small screen")
    ap.add_argument("--hold", type=int, default=15, help="folder source: frames each image is shown")
    ap.add_argument("--shuffle", action="store_true", help="folder source: random order instead of sorted")
    ap.add_argument("--fps", type=float, default=None, help="limit the loop speed (folder source default: 5)")
    ap.add_argument("--autostart", action="store_true", help="skip the READY state (for tests only)")
    ap.add_argument("--headless", action="store_true", help="no window (tests)")
    ap.add_argument("--threaded", dest="threaded", action="store_true", default=None)
    ap.add_argument("--no-threaded", dest="threaded", action="store_false")
    ap.add_argument("--log-dir", default="results/tests")
    ap.add_argument("--shot-dir", default="demonstration/screenshots")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return
    a.source = resolve_source(a.source, a.app, a.phone_ip, a.port, a.path)
    if a.phone_ip:
        print("Camera URL:", a.source)
    run(a)


if __name__ == "__main__":
    main()