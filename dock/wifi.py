"""maOS on the Dock: its home Wi-Fi, by NetworkManager (docs/BRIDGE.md, "Wi-Fi").

The console's own network (Diffusion, console-on-tv.py) is never shown here."""
import re
import subprocess
import threading

OURS = "maos-direct"


def nmcli(*args, timeout=10):
    """What nmcli says; None when it fails or is not here."""
    try:
        r = subprocess.run(["nmcli", *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, timeout=timeout, check=False)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def rows(out):
    """The lines of nmcli -t: fields apart by ":", a ":" inside one written "\\:"."""
    return [[re.sub(r"\\(.)", r"\1", f) for f in re.split(r"(?<!\\):", line)] for line in (out or "").splitlines() if line]


def bars(signal):
    return max(1, min(3, (int(signal or 0) + 20) // 30))


class Wifi:
    def __init__(self, tell):
        self.tell = tell                          # tell(event, dict)
        self.joining = ""

    def device(self):
        return next((r[0] for r in rows(nmcli("-t", "-f", "DEVICE,TYPE", "device")) if r[1:] == ["wifi"]), None)

    def available(self):
        return self.device() is not None

    def seen(self):
        """Networks around, the strongest of each name: {name: (signal, secure, in use)}."""
        out = {}
        for r in rows(nmcli("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no")):
            if len(r) == 4 and r[1] and r[1] != OURS:
                on, signal = r[0] == "*", int(r[2] or 0)
                was = out.get(r[1], (0, False, False))
                out[r[1]] = (max(signal, was[0]), r[3] not in ("", "--"), on or was[2])
        return out

    def status(self):
        on = [(n, s) for n, (s, _, used) in self.seen().items() if used]
        got = {"type": "status", "enabled": True, "connected": bool(on), "ssid": on[0][0] if on else "",
               "level": bars(on[0][1]) if on else 0}
        return dict(got, connecting=self.joining) if self.joining else got

    def level(self):
        """For the status bar; a cable counts as the best signal."""
        now = self.status()
        if now["connected"]:
            return now["level"]
        wired = any(r[:2] == ["ethernet", "connected"] for r in rows(nmcli("-t", "-f", "TYPE,STATE", "device")))
        return 3 if wired else 0

    def networks(self):
        found = sorted(self.seen().items(), key=lambda n: (not n[1][2], -n[1][0]))
        return {"type": "scan", "networks": [{"ssid": n, "level": bars(s), "secure": secure} for n, (s, secure, _) in found]}

    def scan(self):
        def look():
            nmcli("device", "wifi", "list", "--rescan", "yes", timeout=20)
            self.tell("maosWifiEvent", self.networks())
        threading.Thread(target=look, daemon=True).start()
        return self.networks()

    def connect(self, ssid, password):
        if not isinstance(ssid, str) or not ssid or ssid == OURS or self.joining or not self.available():
            return False
        self.joining = ssid
        threading.Thread(target=self._connect, args=(ssid, password or ""), daemon=True).start()
        return True

    def _connect(self, ssid, password):
        error = ""
        try:
            self.tell("maosWifiEvent", self.status())
            known = any(r[0] == ssid for r in rows(nmcli("-t", "-f", "NAME", "connection")))
            said = nmcli("device", "wifi", "connect", ssid, *(["password", password] if password else []), timeout=45)
            if said is None:
                error = "wrong-password" if password else "timeout"
                if not known:                     # the try leaves nothing behind
                    nmcli("connection", "delete", ssid)
        finally:
            self.joining = ""
        now = self.status()
        self.tell("maosWifiEvent", dict(now, error=error) if error else now)

    def disconnect(self):
        dev = self.device()
        return bool(dev) and nmcli("device", "disconnect", dev) is not None
