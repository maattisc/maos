"""The Kubb's chips kept awake for the time of a game (docs/KUBB.md, "Speed").

A game asks little, but at once, sixty times a second: the graphics chip saw an
idle machine and stayed at its slowest. In Dolphin the processor, left at its
fastest, reached 100 °C and slowed itself down: a steady pace instead. The right to say so is given once, by
tools/dock/speed.sh; without it, nothing changes."""
import pathlib

SYS = pathlib.Path("/sys")
GRAPHICS_MHZ = 700
STEADY = 70                # % of the processor's fastest: 3.2 GHz on the Kubb


def tell(file, value):
    try:
        file.write_text(str(value))
    except OSError:
        pass


def game(on, steady=False):
    """on: a game starts, else it is over. steady: the processor held at a pace it can keep."""
    tell(SYS / "devices/system/cpu/intel_pstate/max_perf_pct", STEADY if on and steady else 100)
    for card in SYS.glob("class/drm/card[0-9]"):
        try:
            slowest = (card / "gt_RPn_freq_mhz").read_text().strip()
        except OSError:
            continue
        tell(card / "gt_min_freq_mhz", GRAPHICS_MHZ if on else slowest)
    for cpu in SYS.glob("devices/system/cpu/cpu[0-9]*/cpufreq/energy_performance_preference"):
        tell(cpu, "performance" if on else "balance_performance")
