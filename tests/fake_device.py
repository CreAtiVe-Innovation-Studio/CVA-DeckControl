"""Ein simuliertes DECK ONE fuer Tests: nimmt Bilder entgegen, loest Tastendruecke aus, ohne USB."""
from __future__ import annotations

from streamdeck_driver.devices.base import DeviceInfo


class FakeDeckOne:
    def __init__(self) -> None:
        self.info = DeviceInfo(name="Fake DECK ONE", vendor_id=0x0100, product_id=0x1000, num_keys=15, grid_rows=3, grid_cols=5, image_size=(100, 100))
        self.connected = True
        self.images: dict[int, object] = {}
        self.history: list[tuple[int, object]] = []
        self.callback = None
        self.commits = 0

    def connect(self) -> bool:
        self.connected = True
        return True

    def disconnect(self) -> None:
        self.connected = False

    def set_brightness(self, percent: int) -> bool:
        return True

    def set_key_image(self, key_index: int, img) -> bool:
        self.images[key_index] = img
        self.history.append((key_index, img))
        return True

    def end_batch(self) -> bool:
        self.commits += 1
        return True

    def invalidate_image_cache(self) -> None:
        pass

    def start_event_loop(self, callback) -> None:
        self.callback = callback

    def stop_event_loop(self) -> None:
        self.callback = None

    # -- Test-Helfer --
    def press(self, key_index: int, held_s: float = 0.0, clock=None) -> None:
        """Taste druecken und nach held_s loslassen (clock = monkeypatchbare time.monotonic)."""
        self.callback(key_index, True)
        if clock is not None:
            clock.advance(held_s)
        self.callback(key_index, False)
