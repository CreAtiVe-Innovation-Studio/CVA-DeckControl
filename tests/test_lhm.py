"""LibreHardwareMonitor-Parser: Sensor-Erkennung gegen einen nachgebauten data.json-Baum
(Intel+Nvidia und AMD-Ryzen+Radeon), ohne dass LHM laufen muss."""
from streamdeck_driver import lhm


def sensor(name, value):
    return {"Text": name, "Value": value, "Children": []}


def group(name, *sensors):
    return {"Text": name, "Children": list(sensors)}


def tree(*hardware):
    return {"Text": "Sensor", "Children": [{"Text": "PC", "Children": list(hardware)}]}


INTEL_NVIDIA = tree(
    {"Text": "Intel Core i7-13700K", "ImageURL": "images_icon/cpu.png", "Children": [
        group("Temperatures", sensor("Core #1", "50,0 °C"), sensor("CPU Package", "61,5 °C")),
        group("Powers", sensor("CPU Package", "88,2 W")),
        group("Clocks", sensor("CPU Core #1", "5200,0 MHz"))]},
    {"Text": "NVIDIA GeForce RTX 4070", "ImageURL": "images_icon/nvidia.png", "Children": [
        group("Temperatures", sensor("GPU Core", "47,0 °C"), sensor("GPU Hot Spot", "58,0 °C")),
        group("Powers", sensor("GPU Package", "120,5 W")),
        group("Fans", sensor("GPU Fan", "1450 RPM"))]},
)
AMD = tree(
    {"Text": "AMD Ryzen 7 7800X3D", "ImageURL": "images_icon/cpu.png", "Children": [
        group("Temperatures", sensor("Core (Tctl/Tdie)", "55.0 °C"), sensor("CCD1 (Tdie)", "50.0 °C"))]},
    {"Text": "AMD Radeon RX 9060 XT", "ImageURL": "images_icon/ati.png", "Children": [
        group("Temperatures", sensor("GPU Core", "40.0 °C"), sensor("GPU Memory", "42.0 °C"))]},
)


def values(t):
    sensors = lhm.collect(t)
    return {m: lhm.pick(sensors, m) for m in lhm.METRICS}


def test_intel_nvidia_values_are_split_by_hardware():
    v = values(INTEL_NVIDIA)
    assert v["cpu_temp"] == 61.5 and v["cpu_power"] == 88.2 and v["cpu_clock"] == 5200.0
    assert v["gpu_temp"] == 47.0 and v["gpu_hotspot"] == 58.0 and v["gpu_power"] == 120.5 and v["gpu_fan"] == 1450.0


def test_amd_ryzen_and_radeon_are_recognised():
    v = values(AMD)
    assert v["cpu_temp"] == 55.0
    assert v["gpu_temp"] == 40.0
    assert v["gpu_power"] is None  # nicht vorhanden -> None statt falscher Wert


def test_cpu_sensor_is_not_mistaken_for_gpu():
    sensors = lhm.collect(INTEL_NVIDIA)
    assert all(s["kind"] == "cpu" for s in sensors if "i7" in s["path"])


def test_override_regex_wins():
    sensors = lhm.collect(INTEL_NVIDIA)
    assert lhm.pick(sensors, "cpu_temp", r"Core #1") == 50.0


def test_unreachable_lhm_returns_empty(monkeypatch):
    lhm.reset_for_tests()
    monkeypatch.setattr(lhm, "is_enabled", lambda: True)
    def boom(*a, **k): raise OSError("refused")
    monkeypatch.setattr(lhm, "urlopen", boom)
    assert lhm.read() == {}
    assert lhm.value("cpu_temp") is None
