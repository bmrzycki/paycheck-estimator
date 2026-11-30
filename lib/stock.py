"Fetch a stock price from online"

from datetime import datetime, timedelta, timezone
from json import dumps as json_dumps
from json import loads as json_loads
from pathlib import Path
from re import escape, search
from urllib import request
from urllib.parse import unquote, urlparse

from log import error

_BASE = Path(__file__).parent.resolve()

# urllib's default User-Agent is often redirected.
_UA = "Mozilla/5.0"


def _last_price(url, html):
    "Return the last price from a Finance quote page, or None."
    quote = unquote(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    if ":" not in quote:
        return None
    symbol, exchange = quote.split(":", 1)
    # ["SYMBOL","EXCHANGE"],"Name",0,"USD",[price,change,change_pct,...]
    pattern = (
        rf'\["{escape(symbol)}","{escape(exchange)}"\],'
        r'"(?:\\.|[^"\\])*",\d+,"[A-Z]{3}",\[(\d+(?:\.\d+)?)'
    )
    match = search(pattern, html)
    if match is None:
        return None
    return float(match.group(1))


class Stock:
    "Fetch a stock price from online."

    def __init__(self, url, cache_name="stock-price", cache_hours=24):
        self.url = url
        self.cache = _BASE.parent / f"{cache_name}.json"
        self.cache_hours = cache_hours

    def _cached(self, data=None):
        if isinstance(data, dict):
            json = json_dumps(data, sort_keys=True, indent=2)
            self.cache.write_text(f"{json}\n", encoding="utf-8")
        if not self.cache.is_file():
            return None, None
        raw = json_loads(self.cache.read_text("utf-8"))
        if raw["url"] != self.url:
            return None, None
        time_utc = datetime(*raw["time_utc"], tzinfo=timezone.utc)
        cache_limit = time_utc + timedelta(hours=self.cache_hours)
        if datetime.now(timezone.utc) > cache_limit:
            return None, None
        return time_utc, raw["price"]

    def price_dict(self):
        "Return a price dict"
        time_utc, price = self._cached()
        update_cache = False
        if not isinstance(price, float):
            time_utc = datetime.now(timezone.utc)
            update_cache = True
            req = request.Request(self.url, headers={"User-Agent": _UA})
            with request.urlopen(req) as fetched:
                html = fetched.read().decode("utf-8")
            price = _last_price(self.url, html)
            if price is None:
                error(f"can't get stock '{self.url}'")

        data = {
            "time_utc": [
                time_utc.year,
                time_utc.month,
                time_utc.day,
                time_utc.hour,
                time_utc.minute,
                time_utc.second,
            ],
            "url": self.url,
            "price": price,
        }
        if update_cache:
            self._cached(data)
        return data

    def price(self):
        "Returns a float price"
        return self.price_dict()["price"]
