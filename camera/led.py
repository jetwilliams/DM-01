"""Status LED — the only thing this camera can say out loud.

§6: "A screenless camera that silently stops saving is the worst possible
failure. Build this in Phase 0, not at the end." So it is here, in the first
weekend, before there is anything worth photographing.

The two panic patterns are shaped to be told apart in peripheral vision,
without counting: card-full is three fast ticks, write-fail is long-short-long.
Neither resembles ready, which is a single 120ms flash every two seconds —
present enough to prove the camera is alive, dim enough to forget about.

Ready was 40ms every three seconds until 13 Aug, and that was too subtle to
be worth having: 1.3% duty is invisible in a lit room, and the pin had to be
sampled a million times to prove the LED was working at all. A status light
you cannot see doesn't say the camera is alive — it says nothing, which is
the failure §6 exists to prevent. 6% duty is still discreet on the back of a
camera and can actually be caught out of the corner of an eye.

§2 forbids front-facing lights. This drives the rear status LED only.
"""

import threading
import time

from gpiozero import LED

# (on_seconds, off_seconds) pairs, looped forever.
READY = [(0.12, 1.88)]
BUSY = [(0.50, 0.50)]
CARD_FULL = [(0.06, 0.12), (0.06, 0.12), (0.06, 0.90)]
WRITE_FAIL = [(0.50, 0.15), (0.06, 0.15), (0.50, 0.90)]


class Status:
    """One LED, one pattern at a time, driven from a daemon thread.

    Patterns run off the capture path entirely, so raising a panic never adds
    latency to the frame that failed — which matters because the panic is
    raised from inside an exception handler.
    """

    def __init__(self, pin):
        self._led = LED(pin)
        self._stop = threading.Event()
        self._thread = None
        self.pattern = None

    def set(self, pattern):
        if pattern is self.pattern:
            return
        self._halt()
        self.pattern = pattern
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(pattern, self._stop), daemon=True
        )
        self._thread.start()

    def blip(self, seconds=0.02):
        """A single flash, and the closest Phase 0 gets to a shutter.

        Bench feedback only — the shipped camera confirms capture with the
        haptic (§8), and Phase 4 replaces this. Deliberately shorter than
        anything in the pattern vocabulary so it can't be misread as one.
        """
        resume = self.pattern
        self._halt()
        self.pattern = None
        self._led.on()
        time.sleep(seconds)
        self._led.off()
        if resume:
            self.set(resume)

    # --- internals ---------------------------------------------------------

    def _run(self, pattern, stop):
        # Every sleep goes through the event, so a halt lands within one
        # element rather than at the end of a three-second ready cycle.
        while not stop.is_set():
            for on, off in pattern:
                self._led.on()
                if stop.wait(on):
                    break
                self._led.off()
                if stop.wait(off):
                    break
        self._led.off()

    def _halt(self):
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=1.0)
            self._thread = None

    def close(self):
        self._halt()
        self._led.off()
        self._led.close()


def demo():
    """Walk the vocabulary so you can check the patterns read correctly from
    across a room. §6's whole point is that these are unmistakable — which is
    a claim about your eyes, not about the code, so go and look."""
    import sys

    pin = int(sys.argv[1]) if len(sys.argv) > 1 else 27
    s = Status(pin)
    try:
        for name, pattern in [
            ("ready", READY),
            ("busy", BUSY),
            ("card full", CARD_FULL),
            ("write fail", WRITE_FAIL),
        ]:
            print(f"  {name}")
            s.set(pattern)
            time.sleep(6)
        print("  capture blip x3")
        for _ in range(3):
            s.blip()
            time.sleep(0.8)
    finally:
        s.close()


if __name__ == "__main__":
    demo()
