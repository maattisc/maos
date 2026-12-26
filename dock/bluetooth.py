"""maOS on the Dock: controllers paired with the Dock itself (docs/CONTROLLERS.md).

Search, pair, disconnect and forget, for the Manettes app on the TV, through BlueZ's own
command (bluetoothctl). Steps are told in the words the interface knows:
searching, found, paired, failed, done, changed (maosControllerEvent).
"""
import os
import re
import subprocess
import threading
import time

ADDRESS = re.compile(r"^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$")
SEEN = re.compile(r"Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2})")
# The Redmi: the portable console, as a controller (its Manette app).
NAMES = re.compile(r"controller|gamepad|manette|dualshock|dualsense|gamesir|xbox|joy-?con|8bitdo|redmi", re.I)
SEARCH_S = 30
# Classic Bluetooth only, a controller's. The Redmi also speaks low energy:
# found with both, BlueZ refused its buttons although it was paired
# ("connection from !bonded device"); found this way it takes them.
CLASSIC = ("menu scan", "transport bredr", "back")


def ask(*args):
    """What bluetoothctl answers, "" when it cannot."""
    try:
        return subprocess.run(["bluetoothctl", *args], timeout=4, check=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def info(address):
    """One device: {"Name", "Icon", "Paired", "Connected", "RSSI" (only while it is seen), ...}."""
    return dict(re.findall(r"^\s+(\w+): (.*)$", ask("info", address), re.M))


def is_pad(d):
    return d.get("Icon") == "input-gaming" or bool(NAMES.search(d.get("Name", "")))


class Talk:
    """bluetoothctl kept open: a search, and its answer to a pairing, last as long as it does."""

    def __init__(self):
        self.seen = set()
        self.p = subprocess.Popen(["bluetoothctl", "--agent", "NoInputNoOutput"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        with self.p.stdout as out:
            for line in out:
                self.seen.update(SEEN.findall(line))

    def say(self, *lines):
        try:
            for line in lines:
                self.p.stdin.write(line + "\n")
            self.p.stdin.flush()
        except (OSError, ValueError):
            pass                                         # it ended: the step after sees nothing change

    def close(self):
        self.say("scan off", "pairable off", "quit")
        try:
            self.p.wait(3)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        try:
            self.p.stdin.close()
        except OSError:
            pass


class Bluetooth:
    def __init__(self, tell):
        self.tell = tell                                 # tell(state)
        self.lock = threading.Lock()
        self.work = None                                 # the thread searching or pairing
        self.stop = threading.Event()
        self.searching, self.pairing = False, None
        self.found = {}                                  # address -> name

    @staticmethod
    def here():
        try:
            return bool(os.listdir("/sys/class/bluetooth"))
        except OSError:
            return False

    def paired(self):
        out = []
        for a in SEEN.findall(ask("devices", "Paired")):
            d = info(a)
            if is_pad(d):
                out.append({"name": d.get("Name", "Manette"), "address": a, "connected": d.get("Connected") == "yes"})
        return out

    def list(self):
        """As the console's Controllers.list: {"bluetooth", "searching", "paired", "found"}."""
        here = self.here()
        return {"bluetooth": here, "searching": self.searching, "paired": self.paired() if here else [],
                "found": [{"name": n, "address": a, "pairing": a == self.pairing} for a, n in list(self.found.items())]}

    def begin(self, work, *args):
        """One search or pairing at a time: the one before ends first."""
        with self.lock:
            before, self.stop = self.work, threading.Event()
            self.work = threading.Thread(target=self.after, args=(before, self.stop, work, *args), daemon=True)
            self.work.start()

    def after(self, before, stop, work, *args):
        if before:
            before.join()
        try:
            work(stop, *args)
        except OSError as e:                             # no bluetoothctl here
            print(f"controllers: {e}", flush=True)
            self.searching, self.pairing = False, None
            self.tell("failed")

    def search(self):
        if not self.here():
            return False
        self.stop.set()
        self.found, self.searching = {}, True
        self.begin(self.look)
        return True

    def look(self, stop):
        self.searching = True
        self.tell("searching")
        talk = Talk()
        talk.say("power on", *CLASSIC, "scan on")
        end = time.monotonic() + SEARCH_S
        while time.monotonic() < end and not stop.wait(1):
            for a in talk.seen - set(self.found):
                d = info(a)
                if "RSSI" in d and d.get("Paired") != "yes" and is_pad(d):      # really there, not remembered
                    self.found[a] = d.get("Name", "Manette")
                    self.tell("found")
        talk.close()
        self.searching = False
        self.tell("done")

    def pair(self, address):
        if address not in self.found or self.pairing:
            return False
        self.stop.set()
        self.pairing = address
        self.begin(self.join, address)
        return True

    @staticmethod
    def until(what, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if what():
                return True
            time.sleep(0.5)
        return False

    def join(self, _stop, a):
        talk = Talk()
        talk.say("power on", "default-agent", "pairable on", *CLASSIC, "scan on")
        ok = self.until(lambda: "RSSI" in info(a), 12)   # BlueZ forgets it soon after a search
        if ok:
            talk.say("scan off", f"pair {a}")
            ok = self.until(lambda: info(a).get("Paired") == "yes", 20)
        if ok:
            talk.say(f"trust {a}", f"connect {a}")       # trusted: the PS button is enough from now on
            self.until(lambda: info(a).get("Connected") == "yes", 8)
            self.found.pop(a, None)
        talk.close()
        self.pairing = None
        self.tell("paired" if ok else "failed")

    def disconnect(self, address):
        """Off, but still paired: its PS button brings it back."""
        if address not in [p["address"] for p in self.paired() if p["connected"]]:
            return False
        ask("disconnect", address)
        gone = self.until(lambda: info(address).get("Connected") != "yes", 3)
        self.tell("changed")
        return gone

    def forget(self, address):
        if not ADDRESS.match(address or "") or address not in [p["address"] for p in self.paired()]:
            return False
        ask("remove", address)
        self.tell("changed")
        return True
