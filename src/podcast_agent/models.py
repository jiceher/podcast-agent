from datetime import date, datetime

from pydantic import BaseModel


class Location(BaseModel):
    latitude: float
    longitude: float
    city: str
    timestamp: datetime | None = None
    source: str  # "phone" | "last_known" | "default"


class DayForecast(BaseModel):
    date: date
    weather_code: int
    description: str
    temp_min: float
    temp_max: float
    precipitation_mm: float
    precipitation_probability: int
    wind_max_kmh: float


class Weather(BaseModel):
    city: str
    days: list[DayForecast]


class NewsItem(BaseModel):
    title: str
    source: str | None = None
    link: str
    published: str | None = None


class NewsSection(BaseModel):
    topic: str
    items: list[NewsItem]


class Quote(BaseModel):
    text: str
    author: str
    url: str | None = None


class CalendarEvent(BaseModel):
    title: str
    start: datetime
    end: datetime | None = None
    all_day: bool = False
    location: str | None = None
    calendar: str | None = None


class Reminder(BaseModel):
    title: str
    due: datetime | None = None
    list: str | None = None
    overdue: bool = False
    priority: int | None = None


class MailDigestItem(BaseModel):
    account: str
    sender: str
    subject: str
    category: str  # personal | administrative
    summary: str = ""
    date: datetime


class MailDigest(BaseModel):
    total_new: int
    items: list[MailDigestItem]
    ignored: dict[str, int]
    failed_accounts: list[str] = []


class Outing(BaseModel):
    title: str
    category: str  # concert, exhibition, movie, theater
    date: str | None = None
    location: str | None = None
    description: str = ""
    link: str | None = None
    pick: str | None = None  # LLM-extracted top recommendation from the source article


class SpotifyRelease(BaseModel):
    title: str
    artist: str
    album_type: str  # album, single, ep
    release_date: str
    link: str | None = None
