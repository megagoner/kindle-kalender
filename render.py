import math
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import recurring_ical_events
import requests
from icalendar import Calendar
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 758, 1024
TZ = ZoneInfo(os.environ.get("TZ_NAME", "Europe/Berlin"))
DAYS_AHEAD = int(os.environ.get("DAYS_AHEAD", "2"))
OUT = sys.argv[1] if len(sys.argv) > 1 else "_site/kalender.png"
ICS_FILE = os.environ.get("ICS_FILE")
ICS_URL = os.environ.get("ICS_URL")
ABFALL_ICS = os.environ.get("ABFALL_ICS")
WEATHER_LAT, WEATHER_LON = 51.2167, 6.9167
WEATHER_BLOCK_Y = HEIGHT - 260
ABFALL_BLOCK_Y = WEATHER_BLOCK_Y - 135
CALENDAR_END_Y = ABFALL_BLOCK_Y - 30

WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
FONT_CANDIDATES = {
    False: [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    True: [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}


def load_calendar():
    if ICS_FILE:
        with open(ICS_FILE, "rb") as f:
            return Calendar.from_ical(f.read())
    if not ICS_URL:
        sys.exit("ICS_URL oder ICS_FILE muss gesetzt sein.")
    response = requests.get(ICS_URL, timeout=30)
    response.raise_for_status()
    return Calendar.from_ical(response.content)


def load_abfall():
    if not ABFALL_ICS:
        return None
    return Calendar.from_ical(ABFALL_ICS.encode("utf-8"))


def font(size, bold=False):
    for path in FONT_CANDIDATES[bold]:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def fetch_weather():
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": WEATHER_LAT,
            "longitude": WEATHER_LON,
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "Europe/Berlin",
            "forecast_days": 3,
        },
        timeout=30,
    )
    response.raise_for_status()
    daily = response.json()["daily"]
    return [
        {
            "date": datetime.strptime(daily["time"][i], "%Y-%m-%d").date(),
            "code": daily["weather_code"][i],
            "tmax": daily["temperature_2m_max"][i],
            "tmin": daily["temperature_2m_min"][i],
            "rain": daily["precipitation_probability_max"][i],
        }
        for i in range(len(daily["time"]))
    ]


def draw_icon(draw, code, x, y, size):
    """Zeichnet ein einfaches Wetter-Piktogramm in Graustufen."""
    s = size / 100
    def p(v):
        return int(v * s)

    if code in (0, 1):
        cx, cy, r = x + p(50), y + p(50), p(22)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
        for k in range(8):
            a = k * math.pi / 4
            draw.line(
                (cx + math.cos(a) * p(30), cy + math.sin(a) * p(30),
                 cx + math.cos(a) * p(42), cy + math.sin(a) * p(42)),
                fill=0, width=max(2, p(5)),
            )
        return

    if code in (2, 3, 45, 48):
        draw.ellipse((x + p(15), y + p(10), x + p(55), y + p(50)), fill=0)
    cloud_top = y + p(35) if code in (2, 3, 45, 48) else y + p(20)
    draw.rounded_rectangle((x + p(10), cloud_top, x + p(90), cloud_top + p(40)), radius=p(20), fill=0)
    draw.ellipse((x + p(30), cloud_top - p(22), x + p(65), cloud_top + p(15)), fill=0)

    if code in (45, 48):
        for k in range(3):
            yy = y + p(82 + k * 8)
            draw.line((x + p(15), yy, x + p(85), yy), fill=0, width=max(2, p(4)))
    elif code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        for k in range(3):
            dx = x + p(25 + k * 20)
            draw.line((dx, y + p(84), dx - p(6), y + p(96)), fill=0, width=max(2, p(5)))
    elif code in (71, 73, 75, 77, 85, 86):
        for k in range(3):
            cx = x + p(25 + k * 20)
            draw.ellipse((cx - p(4), y + p(86), cx + p(4), y + p(94)), fill=0)
    elif code in (95, 96, 99):
        draw.polygon(
            [(x + p(55), y + p(70)), (x + p(42), y + p(86)), (x + p(53), y + p(86)),
             (x + p(46), y + p(100)), (x + p(62), y + p(80)), (x + p(51), y + p(80))],
            fill=0,
        )


def draw_bin(draw, x, y, size, fill):
    """Zeichnet eine Mülltonne; die Füllung unterscheidet die Tonnenarten in Graustufen."""
    s = size / 100
    def p(v):
        return int(v * s)

    draw.rectangle((x + p(8), y + p(12), x + p(92), y + p(26)), fill=0)
    draw.polygon(
        [(x + p(18), y + p(30)), (x + p(82), y + p(30)), (x + p(76), y + p(95)), (x + p(24), y + p(95))],
        fill=fill, outline=0,
    )
    draw.line((x + p(38), y + p(45), x + p(40), y + p(80)), fill=0, width=max(2, p(4)))
    draw.line((x + p(62), y + p(45), x + p(60), y + p(80)), fill=0, width=max(2, p(4)))


def bin_fill(summary):
    name = summary.lower()
    if "rest" in name:
        return 0
    if "bio" in name:
        return 120
    if "papier" in name:
        return 230
    if "gelb" in name or "wertstoff" in name or "verpackung" in name:
        return 175
    return 90


WEATHER_TEXT = {
    0: "Klar", 1: "Überwiegend klar", 2: "Teilweise bewölkt", 3: "Bedeckt",
    45: "Nebel", 48: "Nebel", 51: "Leichter Nieselregen", 53: "Nieselregen",
    55: "Starker Nieselregen", 61: "Leichter Regen", 63: "Regen", 65: "Starker Regen",
    71: "Leichter Schnee", 73: "Schnee", 75: "Starker Schnee", 80: "Leichte Schauer",
    81: "Schauer", 82: "Starke Schauer", 95: "Gewitter", 96: "Gewitter, Hagel", 99: "Gewitter, Hagel",
}


def render_weather(draw, weather, days):
    margin = 30
    draw.line((margin, WEATHER_BLOCK_Y - 10, WIDTH - margin, WEATHER_BLOCK_Y - 10), fill=0, width=3)
    col_w = (WIDTH - 2 * margin) // max(1, len(days))
    for i, day in enumerate(days):
        x = margin + i * col_w
        label = f"{WEEKDAYS[day['date'].weekday()]} {day['date'].strftime('%d.%m.')}"
        draw.text((x + 10, WEATHER_BLOCK_Y), label, font=font(28, bold=True), fill=0)
        draw_icon(draw, day["code"], x + 10, WEATHER_BLOCK_Y + 45, 110)
        draw.text((x + 10, WEATHER_BLOCK_Y + 165), WEATHER_TEXT.get(day["code"], ""), font=font(20), fill=0)
        draw.text((x + 10, WEATHER_BLOCK_Y + 190), f"{day['tmin']:.0f}–{day['tmax']:.0f} °C", font=font(24), fill=0)
        draw.text((x + 10, WEATHER_BLOCK_Y + 218), f"Regen {day['rain']:.0f} %", font=font(22), fill=60)


def render_abfall(draw, pickups, today):
    margin = 30
    draw.line((margin, ABFALL_BLOCK_Y - 10, WIDTH - margin, ABFALL_BLOCK_Y - 10), fill=0, width=3)
    if not pickups:
        draw.text((margin, ABFALL_BLOCK_Y + 30), "Keine Abfuhr in den nächsten Tagen", font=font(22), fill=110)
        return
    col_w = (WIDTH - 2 * margin) // min(4, len(pickups))
    for i, (day, summary) in enumerate(pickups[:4]):
        x = margin + i * col_w
        offset = (day - today).days
        when = {0: "heute", 1: "morgen"}.get(offset, f"{WEEKDAYS[day.weekday()]} {day.strftime('%d.%m.')}")
        draw_bin(draw, x + 10, ABFALL_BLOCK_Y, 64, bin_fill(summary))
        draw.text((x + 10, ABFALL_BLOCK_Y + 70), when, font=font(22, bold=True), fill=0)
        draw.text((x + 10, ABFALL_BLOCK_Y + 96), summary, font=font(20), fill=0)


def collect_abfall(cal, start, end):
    pickups = []
    for ev in recurring_ical_events.of(cal).between(start, end):
        dtstart = ev.get("DTSTART").dt
        if isinstance(dtstart, datetime):
            dtstart = dtstart.astimezone(TZ) if dtstart.tzinfo else dtstart.replace(tzinfo=TZ)
            dtstart = dtstart.date()
        pickups.append((dtstart, str(ev.get("SUMMARY", "Abfuhr"))))
    return sorted(pickups)


def collect_events(cal, start, end):
    events = []
    for ev in recurring_ical_events.of(cal).between(start, end):
        dtstart = ev.get("DTSTART").dt
        summary = str(ev.get("SUMMARY", "(ohne Titel)"))
        categories = ev.get("CATEGORIES")
        if categories is not None:
            cats = ", ".join(str(c) for c in categories.cats)
            if cats:
                summary = f"[{cats}] {summary}"
        location = ev.get("LOCATION")
        if location:
            summary = f"{summary} ({location})"
        if isinstance(dtstart, datetime):
            when = dtstart.astimezone(TZ) if dtstart.tzinfo else dtstart.replace(tzinfo=TZ)
            events.append((when.date(), when.strftime("%H:%M"), summary))
        else:
            events.append((dtstart, "ganztägig", summary))
    events.sort(key=lambda e: (e[0], e[1] != "ganztägig", e[1]))
    return events


def render(events, now, weather, pickups):
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(img)
    margin = 30

    draw.text((margin, 25), now.strftime("Stand %d.%m.%Y %H:%M"), font=font(26), fill=0)
    draw.line((margin, 75, WIDTH - margin, 75), fill=0, width=3)

    y = 95
    today = now.date()
    for offset in range(DAYS_AHEAD):
        day = today + timedelta(days=offset)
        if y > CALENDAR_END_Y:
            break
        label = f"{WEEKDAYS[day.weekday()]} {day.strftime('%d.%m.')}"
        if offset == 0:
            label += "  (heute)"
        draw.text((margin, y), label, font=font(30, bold=True), fill=0)
        y += 44
        day_events = [e for e in events if e[0] == day]
        if not day_events:
            draw.text((margin + 20, y), "keine Termine", font=font(24), fill=110)
            y += 38
        for _, time_str, summary in day_events:
            if y > CALENDAR_END_Y:
                break
            draw.text((margin + 20, y), f"{time_str}  {summary}", font=font(24), fill=0)
            y += 38
        y += 14
        draw.line((margin, y - 7, WIDTH - margin, y - 7), fill=160, width=1)

    if pickups is not None:
        render_abfall(draw, pickups, today)
    if weather:
        render_weather(draw, weather, weather[0:3])

    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    img.save(OUT, format="PNG", optimize=True)
    print("geschrieben:", OUT)


def main():
    now = datetime.now(TZ)
    start = datetime.combine(now.date(), datetime.min.time(), tzinfo=TZ)
    end = start + timedelta(days=DAYS_AHEAD)
    cal = load_calendar()
    events = collect_events(cal, start, end)
    print(f"{len(events)} Termine gefunden")
    pickups = None
    try:
        abfall = load_abfall()
        if abfall is not None:
            pickups = collect_abfall(abfall, start, start + timedelta(days=3))
            print(f"{len(pickups)} Abfuhren gefunden")
    except ValueError as exc:
        print("Abfallkalender nicht lesbar:", exc)
    try:
        weather = fetch_weather()
    except requests.RequestException as exc:
        print("Wetter nicht verfügbar:", exc)
        weather = []
    render(events, now, weather, pickups)


if __name__ == "__main__":
    main()
