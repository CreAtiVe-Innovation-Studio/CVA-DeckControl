#!/usr/bin/env python3
"""Wetter-Pruefer: holt alle 5 Minuten das aktuelle Wetter aus ZWEI unabhaengigen Quellen und gibt es als JSON-Zeile aus.
  - Open-Meteo (Modell, 15-Minuten-Niederschlag)             https://open-meteo.com
  - Deutscher Wetterdienst ueber Brightsky (echte Messstation) https://brightsky.dev
Regen/Schnee/Gewitter/Nebel gibt es im Overlay nur, wenn sie BESTAETIGT sind (Messwert > 0 bzw. beide Quellen sehen es).
Hintergrund: wttr.in meldete 'Patchy rain nearby' (= "irgendwo in der Naehe koennte es regnen") und das Overlay regnete bei
trockenem Wetter. wttr.in wird nur noch einmalig zur Ortsbestimmung und als Notnagel genutzt, wenn beide Quellen ausfallen.
Jeder Lauf wird in ~/.cache/jahreszeit/wetter-check.log protokolliert (Rohwerte beider Quellen + Entscheidung);
Aufruf `python3 wetter_probe.py --pruefen` zeigt den Vergleich sofort an.
Ort: ~/.config/jahreszeit/ort.json {"lat":..,"lon":..} (sonst per IP-Ortung einmalig ermittelt und gespeichert)."""
import json
import os
import sys
import time
import urllib.request

parent = os.getppid()
CACHE_DIR = os.path.expanduser("~/.cache/jahreszeit")
CHECK_LOG = os.path.join(CACHE_DIR, "wetter-check.log")
ORT = os.path.expanduser("~/.config/jahreszeit/ort.json")
DEFAULT_LAT, DEFAULT_LON = 52.52, 13.40   # Ersatzwert (Berlin), wenn der Standort nicht ermittelt werden kann
INTERVALL = 300           # s zwischen zwei Pruefungen
MIN_REGEN = 0.1           # mm, ab dem ein Messwert als Niederschlag zaehlt
WMO_RAIN = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
WMO_SNOW = {71, 73, 75, 77, 85, 86}
WMO_BESCHREIBUNG = {0: "Klar", 1: "Ueberwiegend klar", 2: "Teils bewoelkt", 3: "Bedeckt", 45: "Nebel", 48: "Reifnebel",
                    51: "Leichter Nieselregen", 53: "Nieselregen", 55: "Starker Nieselregen", 61: "Leichter Regen",
                    63: "Regen", 65: "Starker Regen", 71: "Leichter Schnee", 73: "Schnee", 75: "Starker Schnee",
                    80: "Leichte Schauer", 81: "Schauer", 82: "Starke Schauer", 95: "Gewitter", 96: "Gewitter mit Hagel",
                    99: "Gewitter mit Hagel"}


def get_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "jahreszeit-overlay"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def ort():
    try:
        with open(ORT) as f:
            o = json.load(f)
        return float(o["lat"]), float(o["lon"])
    except (OSError, ValueError, KeyError):
        pass
    try:   # einmalig per IP-Ortung (wttr.in), dann gespeichert
        d = get_json("https://wttr.in/?format=j1")["nearest_area"][0]
        lat, lon = float(d["latitude"]), float(d["longitude"])
        os.makedirs(os.path.dirname(ORT), exist_ok=True)
        with open(ORT, "w") as f:
            json.dump({"lat": lat, "lon": lon, "ort": d["areaName"][0]["value"]}, f)
        return lat, lon
    except Exception:
        return DEFAULT_LAT, DEFAULT_LON


def quelle_openmeteo(lat, lon):
    d = get_json("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto"
                 "&current=temperature_2m,precipitation,snowfall,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m"
                 "&minutely_15=precipitation&past_minutely_15=4&forecast_minutely_15=0" % (lat, lon))
    c = d["current"]
    m15 = [v for v in d.get("minutely_15", {}).get("precipitation", []) if v is not None]
    return {"temp": float(c["temperature_2m"]), "p15": float(c.get("precipitation") or 0), "p60": round(sum(m15[-4:]), 2),
            "schnee": float(c.get("snowfall") or 0), "wmo": int(c["weather_code"]), "wolken": float(c["cloud_cover"]),
            "wind": float(c["wind_speed_10m"]), "richtung": float(c["wind_direction_10m"]),
            "lat": float(d["latitude"]), "lon": float(d["longitude"])}


def quelle_dwd(lat, lon):
    d = get_json("https://api.brightsky.dev/current_weather?lat=%s&lon=%s" % (lat, lon))
    w = d["weather"]
    s = d["sources"][0] if d.get("sources") else {}
    return {"temp": w.get("temperature"), "p10": float(w.get("precipitation_10") or 0), "p30": float(w.get("precipitation_30") or 0),
            "p60": float(w.get("precipitation_60") or 0), "zustand": w.get("condition"), "wolken": w.get("cloud_cover"),
            "wind": w.get("wind_speed_10"), "richtung": w.get("wind_direction_10"), "sicht": w.get("visibility"),
            "station": s.get("station_name"), "entfernung_km": round((s.get("distance") or 0) / 1000, 1)}


def entscheide(om, dwd):
    """Bestaetigtes Wetter aus beiden Quellen -> (wttr-aehnlicher Code, mm/h, Gruende)."""
    p_dwd = max(dwd["p10"] * 6, dwd["p30"] * 2, dwd["p60"]) if dwd else 0.0      # mm/h, gemessen
    p_om = max(om["p15"] * 4, om["p60"]) if om else 0.0                          # mm/h, Modell
    wmo = om["wmo"] if om else 0
    zustand = dwd["zustand"] if dwd else None
    temp = (dwd or {}).get("temp") if (dwd or {}).get("temp") is not None else (om or {}).get("temp", 10)
    gemessen = p_dwd >= MIN_REGEN
    modell = om is not None and (wmo in WMO_RAIN or wmo in WMO_SNOW) and p_om >= 0.5
    # Messwert reicht; reines Modell-Nieseln nicht. Starkes Modell-Signal (>= 0.5 mm/h mit passendem Wettercode) zaehlt,
    # weil die Station kilometerweit weg stehen kann und kurze Schauer verpassen kann.
    nass = gemessen or modell
    mm = max(p_dwd, p_om if modell else 0.0) if nass else 0.0
    gruende = "dwd=%.2f mm/h om=%.2f mm/h wmo=%s zustand=%s" % (p_dwd, p_om, wmo, zustand)
    schnee = nass and (zustand == "snow" or (om and (om["schnee"] > 0 or wmo in WMO_SNOW)) or temp <= 0.5)
    gewitter = (wmo >= 95 and (nass or zustand == "thunderstorm")) or zustand == "thunderstorm"
    sicht = (dwd or {}).get("sicht")
    nebel = wmo in (45, 48) or zustand == "fog" or (sicht is not None and sicht < 1000)
    wolken = (dwd or {}).get("wolken")
    if wolken is None:
        wolken = (om or {}).get("wolken", 0)
    if gewitter:
        code = 389
    elif nass and schnee:
        code = 338 if mm >= 2.5 else 326 if mm < 0.8 else 332
    elif nass:
        code = 308 if mm >= 4 else 296 if mm < 1.0 else 302
    elif nebel:
        code = 248
    else:
        code = 122 if wolken >= 80 else 116 if wolken >= 35 else 113
    return code, round(mm, 2), gruende


def beschreibung(code, om):
    if om and om["wmo"] in WMO_BESCHREIBUNG and code not in (113, 116, 122):
        return WMO_BESCHREIBUNG[om["wmo"]]
    return {113: "Klar", 116: "Teils bewoelkt", 122: "Bedeckt", 248: "Nebel", 389: "Gewitter"}.get(code, "Niederschlag")


def protokoll(zeile):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        try:
            with open(CHECK_LOG) as f:
                alt = f.readlines()[-1500:]
        except OSError:
            alt = []
        alt.append(time.strftime("%Y-%m-%d %H:%M  ") + zeile + "\n")
        with open(CHECK_LOG, "w") as f:
            f.writelines(alt)
    except OSError:
        pass


def fetch(verbose=False):
    lat, lon = ort()
    om = dwd = None
    fehler = []
    for name, fn in (("open-meteo", quelle_openmeteo), ("dwd", quelle_dwd)):
        try:
            r = fn(lat, lon)
            if name == "open-meteo":
                om = r
            else:
                dwd = r
        except Exception as e:
            fehler.append("%s: %s" % (name, type(e).__name__))
    if om is None and dwd is None:
        protokoll("BEIDE QUELLEN AUS (%s) -> trocken angenommen" % ", ".join(fehler))
        raise RuntimeError("keine Wetterquelle erreichbar")
    code, mm, gruende = entscheide(om, dwd)
    wind = (dwd or {}).get("wind") if (dwd or {}).get("wind") is not None else (om or {}).get("wind", 0)
    richtung = (dwd or {}).get("richtung") if (dwd or {}).get("richtung") is not None else (om or {}).get("richtung", 0)
    temp = (dwd or {}).get("temp") if (dwd or {}).get("temp") is not None else (om or {}).get("temp", 10)
    wolken = (dwd or {}).get("wolken") if (dwd or {}).get("wolken") is not None else (om or {}).get("wolken", 0)
    protokoll("code=%s mm/h=%s | %s%s" % (code, mm, gruende, " | AUSFALL " + ", ".join(fehler) if fehler else ""))
    if verbose:
        print("Open-Meteo:", om)
        print("DWD       :", dwd)
    return {"code": code, "temp": float(temp), "wind_kmh": float(wind), "wind_deg": float(richtung), "precip_mm": mm,
            "cloud": float(wolken), "desc": beschreibung(code, om),
            "area": (dwd or {}).get("station") or "", "lat": (om or {"lat": lat})["lat"], "lon": (om or {"lon": lon})["lon"]}


if __name__ == "__main__":
    if "--pruefen" in sys.argv:
        w = fetch(verbose=True)
        print("Entscheidung:", w)
        print("Regen im Overlay:", "JA" if w["precip_mm"] > 0 and w["code"] in (296, 302, 308, 389) else "nein")
        sys.exit(0)
    wait = 0
    while os.getppid() == parent:
        if wait <= 0:
            try:
                print(json.dumps(fetch()), flush=True)
                wait = INTERVALL
            except Exception:
                wait = 60
        time.sleep(5)
        wait -= 5
