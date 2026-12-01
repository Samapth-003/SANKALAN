import hashlib
import re
import warnings
from datetime import datetime, time, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo
from dateutil.parser import UnknownTimezoneWarning, parse

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc

def now():
    return datetime.now(UTC)

def floor_date(moment):
    today = moment.astimezone(IST).date()
    monday = today - timedelta(days=today.weekday())
    start = monday + timedelta(days=4) if today.weekday() >= 5 else monday
    return int(datetime.combine(start, time.min, IST).timestamp())

def eligible(ts, moment):
    return (floor_date(moment) <= ts <= int(moment.timestamp())
            and datetime.fromtimestamp(ts, IST).weekday() < 5)

def stamp(raw, local_zone=""):
    """Require the publisher's date and clock. Only known local conventions get a default zone."""
    raw = str(raw or "").strip()
    if not re.search(r"\d{1,2}:\d{2}", raw) or not re.search(r"\b(?:19|20)\d{2}\b|^\d{4}-", raw):
        return None
    try:
        clean = re.sub(r"\bIST\b", "+0530", raw) if local_zone == "Asia/Kolkata" else raw
        # Two defaults expose partial dates. A parser must never fill missing fields
        # with today's day or month. Parsing once via email.utils can also discard PM.
        options = dict(dayfirst=bool(re.match(r"^\d{1,2}[-/]\d{1,2}[-/]\d{4}", clean)),
                       tzinfos={"EST": -18000, "EDT": -14400, "GMT": 0, "UTC": 0})
        with warnings.catch_warnings():
            warnings.simplefilter("error", UnknownTimezoneWarning)
            dt = parse(clean, default=datetime(2000, 1, 1), **options)
            other = parse(clean, default=datetime(2004, 2, 2), **options)
        if dt != other:
            return None
        if dt.tzinfo is None:
            if not local_zone or re.search(r"\s[A-Z]{2,5}$", clean, re.ASCII) and not clean.endswith(("AM","PM")):
                return None
            dt = dt.replace(tzinfo=ZoneInfo(local_zone))
        return int(dt.timestamp())
    except (ValueError, TypeError, OverflowError, UnknownTimezoneWarning):
        return None

def canonical(url):
    try:
        p = urlsplit(str(url).strip())
        if p.scheme not in {"http", "https"} or not p.hostname or p.username or p.password or p.port not in {None,80,443}:
            return ""
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", p.hostname) or p.hostname.endswith((".internal",".local",".localhost",".localdomain")):
            return ""
        query = [(k,v) for k,v in parse_qsl(p.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k.lower() not in {"fbclid","gclid"}]
        return urlunsplit((p.scheme, p.hostname, p.path or "/", urlencode(query), ""))
    except ValueError:
        return ""

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def host(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")

def on_domain(h, domain):
    return h == domain or h.endswith("." + domain)

