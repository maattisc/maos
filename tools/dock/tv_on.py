"""maOS Dock (docs/KUBB.md, "A TV that is off"): is the TV on?

An LG TV that is off still says it is plugged in. What tells (measured on the
Kubb, 2026-12-25): when it goes on, the cable says "unplugged" for a second;
while it is on, it answers on the home network (webOS, port 3000); when it
goes off, only that answer stops. When there is no way to know (a TV never
seen on the network, no home network), it counts as on.
"""
import re
import socket
import threading
import time

PORT = 3000
LOOK_S = 5         # between two looks at the network
LOST = 4           # looks without an answer before it is off
START_S = 90       # a TV just turned on is not on the network yet
NO_HOME_S = 45     # the home Wi-Fi takes this long to come back, or is not there
SEARCH = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\n"
          "ST: urn:lge-com:service:webos-second-screen:1\r\n\r\n").encode()


def answers(ip):
    try:
        socket.create_connection((ip, PORT), 1).close()
        return True
    except OSError:
        return False


def search():
    """The address of a webOS TV that is on, "" without one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(1.5)
        try:
            s.sendto(SEARCH, ("239.255.255.250", 1900))
            return s.recvfrom(2048)[1][0]
        except OSError:
            return ""


class TvOn:
    def __init__(self, path, home, clock=time.monotonic):
        self.path = path               # the TV's address, once seen
        self.home = home               # home(): the home network is there
        self.clock = clock
        self.back = None               # when the cable last said "plugged in" again
        self.away = clock()            # since when there is no home network (None: there is)
        self.missed = LOST             # looks without an answer, in a row
        try:
            with open(path, encoding="ascii") as f:
                self.ip = f.read().strip()
        except OSError:
            self.ip = ""
        if not re.fullmatch(r"\d+(\.\d+){3}", self.ip):
            self.ip = ""

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def run(self):
        while True:
            self.look()
            time.sleep(LOOK_S)

    def look(self):
        if not self.home():
            self.missed = LOST         # it may go off meanwhile
            if self.away is None:
                self.away = self.clock()
            return
        ip = self.ip if self.ip and answers(self.ip) else search()
        self.missed = 0 if ip else self.missed + 1
        if ip and ip != self.ip:
            self.ip = ip
            try:
                with open(self.path, "w", encoding="ascii") as f:
                    f.write(ip + "\n")
            except OSError as e:
                print(f"tv: {e}", flush=True)
        self.away = None               # last: on() waits for a first look

    def plugged(self):
        """The cable says "plugged in" after "unplugged": it was just turned on."""
        self.back = self.clock()

    def on(self):
        if not self.ip:
            return True
        now = self.clock()
        if self.back is not None and now - self.back < START_S:
            return True
        away = self.away
        if away is not None:
            return now - away > NO_HOME_S
        return self.missed < LOST
