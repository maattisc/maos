"""maOS on the Kubb: its Wi-Fi, by NetworkManager (docs/BRIDGE.md, "Wi-Fi")."""
import os
import re
import subprocess
import threading

NEW = "maos-new"                                  # a network's name while its password is tried


def run(*args, timeout=10):
    """nmcli: (whether it did it, what it says, its error)."""
    try:
        r = subprocess.run(["nmcli", *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, timeout=timeout, check=False, env=dict(os.environ, LC_ALL="C.UTF-8"))
        return r.returncode == 0, r.stdout, r.stderr
    except (OSError, subprocess.SubprocessError) as e:
        return False, "", type(e).__name__        # never its text: the password would be in it


def nmcli(*args, timeout=10):
    """What nmcli says; None when it fails or is not here."""
    did, out, _ = run(*args, timeout=timeout)
    return out if did else None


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
            if len(r) == 4 and r[1]:
                on, signal = r[0] == "*", int(r[2] or 0)
                was = out.get(r[1], (0, False, False))
                out[r[1]] = (max(signal, was[0]), r[3] not in ("", "--"), on or was[2])
        return out

    def saved(self):
        """The networks kept: {name: [their ids]}."""
        out = {}
        for r in rows(nmcli("-t", "-f", "UUID,TYPE", "connection")):
            if r[1:] == ["802-11-wireless"]:
                for name in rows(nmcli("-g", "802-11-wireless.ssid", "connection", "show", r[0])):
                    out.setdefault(name[0], []).append(r[0])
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
        saved = self.saved()
        return {"type": "scan", "networks": [{"ssid": n, "level": bars(s), "secure": secure, "known": n in saved}
                                              for n, (s, secure, _) in found]}

    def scan(self):
        def look():
            nmcli("device", "wifi", "list", "--rescan", "yes", timeout=20)
            self.tell("maosWifiEvent", self.networks())
        threading.Thread(target=look, daemon=True).start()
        return self.networks()

    def connect(self, ssid, password):
        if not isinstance(ssid, str) or not ssid or self.joining or not self.available():
            return False
        self.joining = ssid
        threading.Thread(target=self._connect, args=(ssid, password or ""), daemon=True).start()
        return True

    def _connect(self, ssid, password):
        error = ""
        try:
            self.tell("maosWifiEvent", self.status())
            did, why = self.join(ssid, password)
            if not did:
                print(f"wifi: {why.strip()}", flush=True)
                error = "wrong-password" if "Secrets were required" in why else "timeout"
        finally:
            self.joining = ""
        now = self.status()
        self.tell("maosWifiEvent", dict(now, error=error) if error else now)

    def join(self, ssid, password):
        """(whether it is joined, nmcli's error). A network kept is joined as it is; a new
        password is tried apart: the network kept is replaced only once it works."""
        kept = self.saved().get(ssid, [])
        if ssid not in self.seen():
            nmcli("device", "wifi", "list", "--rescan", "yes", timeout=20)
        if not password:
            if not kept:
                did, _, why = run("device", "wifi", "connect", ssid, timeout=45)
                if not did:                       # the try leaves nothing behind
                    for id_ in self.saved().get(ssid, []):
                        nmcli("connection", "delete", "uuid", id_)
                return did, why
            did, why = False, ""
            for id_ in kept:
                # On the mains: no power saving, which adds up to 0.2 s to every answer.
                nmcli("connection", "modify", "uuid", id_, "802-11-wireless.powersave", "2")
                did, _, why = run("--wait", "30", "connection", "up", "uuid", id_, timeout=35)
                if did:
                    break
            return did, why
        nmcli("connection", "delete", "id", NEW)  # what a power cut left
        did, _, why = run("connection", "add", "type", "wifi", "con-name", NEW, "ifname", self.device() or "*", "ssid", ssid,
                          "802-11-wireless.powersave", "2", "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password)
        if did:
            did, _, why = run("--wait", "30", "connection", "up", "id", NEW, timeout=35)
        if did:
            for id_ in kept:
                nmcli("connection", "delete", "uuid", id_)
            nmcli("connection", "modify", "id", NEW, "connection.id", ssid)
            return True, ""
        nmcli("connection", "delete", "id", NEW)
        for id_ in kept:                          # back on the one that worked
            if nmcli("--wait", "30", "connection", "up", "uuid", id_, timeout=35) is not None:
                break
        return False, why

    def disconnect(self):
        dev = self.device()
        return bool(dev) and nmcli("device", "disconnect", dev) is not None
