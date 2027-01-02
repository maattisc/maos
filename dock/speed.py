"""The Kubb's chips kept awake for the time of a game (docs/KUBB.md, "Speed").

A game asks little, but at once, sixty times a second: the graphics chip saw an
idle machine and stayed at its slowest. The right to say so is given once, by
tools/dock/speed.sh; without it, nothing changes."""
import pathlib

SYS = pathlib.Path("/sys")
GRAPHICS_MHZ = 700
# The processor wakes up at once, but not to its 4.5 GHz: a game needs half a core of it, and
# the Kubb reached 100 °C and held itself back.
PROCESSOR_MHZ = 3000


def tell(file, value):
    try:
        file.write_text(str(value))
    except OSError:
        pass


def game(on):
    for card in SYS.glob("class/drm/card[0-9]"):
        try:
            slowest = (card / "gt_RPn_freq_mhz").read_text().strip()
        except OSError:
            continue
        tell(card / "gt_min_freq_mhz", GRAPHICS_MHZ if on else slowest)
    for cpu in SYS.glob("devices/system/cpu/cpu[0-9]*/cpufreq/energy_performance_preference"):
        tell(cpu, "performance" if on else "balance_performance")
        try:
            fastest = int((cpu.parent / "cpuinfo_max_freq").read_text())
        except (OSError, ValueError):
            continue
        tell(cpu.parent / "scaling_max_freq", min(fastest, PROCESSOR_MHZ * 1000) if on else fastest)
