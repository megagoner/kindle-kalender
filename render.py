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


def font(size, bold=False):
    for path in FONT_CANDIDATES[bold]:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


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


def render(events, now):
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(img)
    margin = 30

    draw.text((margin, 25), now.strftime("Stand %d.%m.%Y %H:%M"), font=font(26), fill=0)
    draw.line((margin, 75, WIDTH - margin, 75), fill=0, width=3)

    y = 95
    today = now.date()
    for offset in range(DAYS_AHEAD):
        day = today + timedelta(days=offset)
        if y > HEIGHT - 60:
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
            if y > HEIGHT - 60:
                break
            draw.text((margin + 20, y), f"{time_str}  {summary}", font=font(24), fill=0)
            y += 38
        y += 14
        draw.line((margin, y - 7, WIDTH - margin, y - 7), fill=160, width=1)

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
    render(events, now)


if __name__ == "__main__":
    main()
