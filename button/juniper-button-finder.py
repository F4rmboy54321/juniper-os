#!/usr/bin/env python3
"""Find which GPIO line the front button is wired to.

Run it, then press and release the button a few times. Every free GPIO line
is read with a pull-up; whichever one drops to 0 while you press is the
button. Press Ctrl+C to stop.

    sudo juniper-button-finder
"""

import glob
import sys
import time

try:
    import gpiod
    from gpiod.line import Bias, Direction, Value
except ImportError:
    sys.exit("python3-libgpiod is not installed (apt install python3-libgpiod)")


def open_free_lines():
    requests = []
    for path in sorted(glob.glob("/dev/gpiochip*")):
        try:
            chip = gpiod.Chip(path)
            n = chip.get_info().num_lines
            free = [i for i in range(n) if not chip.get_line_info(i).used]
            chip.close()
        except OSError:
            continue
        settings = gpiod.LineSettings(direction=Direction.INPUT, bias=Bias.PULL_UP)
        for i in free:  # one request per line so one failure doesn't block others
            try:
                req = gpiod.request_lines(path, consumer="juniper-finder",
                                          config={i: settings})
                requests.append((path, i, req))
            except OSError:
                pass
    return requests


def main():
    lines = open_free_lines()
    if not lines:
        sys.exit("No free GPIO lines could be opened (try running with sudo).")
    print(f"Watching {len(lines)} free GPIO lines. Press the front button now…")
    print("(Ctrl+C to stop)\n")

    last = {(p, i): r.get_value(i) for p, i, r in lines}
    hits = {}
    try:
        while True:
            for path, i, req in lines:
                v = req.get_value(i)
                if v != last[(path, i)]:
                    state = "PRESSED " if v == Value.INACTIVE else "released"
                    print(f"  {state}  chip={path}  line={i}")
                    if v == Value.INACTIVE:
                        hits[(path, i)] = hits.get((path, i), 0) + 1
                    last[(path, i)] = v
            time.sleep(0.02)
    except KeyboardInterrupt:
        pass

    print()
    if hits:
        (path, i), count = max(hits.items(), key=lambda kv: kv[1])
        print(f"Most likely button: chip = {path}, line = {i} ({count} presses)")
        print("Put these in /etc/juniper/button.conf:")
        print(f"  chip = {path}\n  line = {i}")
    else:
        print("No button presses seen. The pin may be in use by another")
        print("function (like I2C). We can free it with a device-tree overlay.")


if __name__ == "__main__":
    main()
