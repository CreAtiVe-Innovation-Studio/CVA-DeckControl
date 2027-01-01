"""Gemeinsame Hilfen fuer Overlay und Hintergrund-Waechter: Sonnenstand, Jahreszeit, Tageszeit."""
import math


def sun_position(lat, lon, dt_utc):
    n = dt_utc.timetuple().tm_yday
    hours = dt_utc.hour + dt_utc.minute / 60 + dt_utc.second / 3600
    dec = math.radians(23.44) * math.sin(math.tau * (284 + n) / 365)
    b = math.tau * (n - 81) / 364
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    h = math.radians(15 * (hours + lon / 15 + eot / 60 - 12))
    la = math.radians(lat)
    el = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(h))
    az = (math.degrees(math.atan2(math.sin(h), math.cos(h) * math.sin(la) - math.tan(dec) * math.cos(la))) + 180) % 360
    return math.degrees(el), az


def season_of(month):
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "fruehling"
    if month in (6, 7, 8):
        return "sommer"
    return "herbst"


def tageszeit_of(elevation):
    if elevation > 12:
        return "tag"
    if elevation > -6:
        return "goldene-stunde"
    return "nacht"
