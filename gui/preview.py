"""Vorschau einer Taste, so wie der Treiber sie auf dem Geraet zeichnet (gleicher Render-Code).

Live-Kacheln (Systemwerte, Timer, ...) bekommen echte bzw. Beispielwerte, damit die
Vorschau in der Einstellungs-GUI nicht nur ein Platzhalter ist."""
from __future__ import annotations

import io

from PIL import Image


def render_preview(key: dict, size: int = 200) -> bytes:
    from streamdeck_driver import hw_monitor, icon_render, process_monitor, state_probe

    dims = (size, size)
    action = key.get("action") or {}
    atype = action.get("type") or ""
    label = key.get("title") or key.get("name") or ""
    try:
        if atype == "live_stat":
            metric = action.get("metric", "cpu")
            stats = hw_monitor.snapshot()
            if metric == "ram_gb":
                used, total = stats.get("ram_used_gb"), stats.get("ram_total_gb")
                text = f"{used:.0f}/{total:.0f}GB" if used is not None else None
                img = icon_render.render_stat_card(dims, label, None, "", value_text=text, color_percent=stats.get("ram"))
            else:
                unit = {"cpu_temp": "°C", "gpu_temp": "°C", "gpu_hotspot": "°C", "mobo_temp": "°C", "cpu_power": "W", "gpu_power": "W",
                        "cpu_clock": "MHz", "gpu_clock": "MHz", "cpu_fan": "rpm", "gpu_fan": "rpm"}.get(metric, "%")
                value = stats.get(metric)
                img = icon_render.render_stat_card(dims, label, value, unit, color_percent=value if unit in ("%", "°C") else 0)
        elif atype == "top_process":
            rank = int(action.get("rank", 0))
            ranking = process_monitor.top_programs_tagged(action.get("metric", "cpu"), n=rank + 1)
            if rank < len(ranking):
                name, pct, tag = ranking[rank]
                img = icon_render.render_stat_card(dims, f"{tag} {name}"[:11], pct, "%", color_percent=pct)
            else:
                img = icon_render.render_stat_card(dims, f"Platz {rank + 1}", None, "", value_text="--", color_percent=0)
        elif atype == "timer":
            minutes = float(action.get("duration_min", 25) or 25)
            img = icon_render.render_timer_card(dims, label, "idle", minutes * 60, "bereit", action.get("style", "digital"), minutes * 60)
        elif atype == "live_view_toggle":
            img = icon_render.render_toggle_card(dims, label, False)
        else:
            img = icon_render.render_key_icon(key.get("icon") or {}, dims, title=label, action_type=atype,
                                              profile=action.get("profile", ""))
    except Exception:  # eine kaputte Taste darf die Vorschau nie sprengen
        img = icon_render.blank_icon(dims)
    if state_probe.has_indicator(key):
        img = icon_render.add_state_badge(img, state_probe._run(str(key["indicator"]["check"])))
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG")
    return out.getvalue()


def normalize_icon(data: bytes, max_side: int = 512) -> bytes:
    """Hochgeladenes Bild pruefen und als PNG (hoechstens max_side Pixel) neu kodieren."""
    img = Image.open(io.BytesIO(data))
    img.load()
    img = img.convert("RGBA")
    img.thumbnail((max_side, max_side))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
