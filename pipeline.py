"""Read the normalized CRM and touch CSV and calculate attributed totals."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
from datetime import date
import io
import re

HEADER = ["record_type", "record_id", "company_id", "date",
          "campaign_id", "stage", "amount_usd"]
ID = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2_000
MAX_CAMPAIGNS = 100


def ordinal(day):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ValueError("date must use YYYY-MM-DD")
    return date.fromisoformat(day).toordinal()


def cents(value):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value):
        raise ValueError("amount_usd must be a nonnegative amount with at most two decimals")
    whole, _, fraction = value.partition(".")
    return 100 * int(whole) + int(fraction.ljust(2, "0"))


class Pipeline:
    def __init__(self, path):
        if not path.is_file():
            raise ValueError("--csv requires one local regular file")
        with path.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("CSV exceeds the 2 MiB limit")
        self.opportunities = {}
        self.touches = defaultdict(lambda: defaultdict(list))
        self.load(data.decode("utf-8-sig"))

    def load(self, data):
        reader = csv.reader(io.StringIO(data, newline=""), strict=True)
        if next(reader, None) != HEADER:
            raise ValueError("CSV header must match the documented seven columns in order")
        known = {}
        campaigns = set()
        for index, row in enumerate(reader, 1):
            if index > MAX_ROWS:
                raise ValueError(f"CSV exceeds the {MAX_ROWS}-record limit")
            try:
                self.load_row(row, known, campaigns)
            except ValueError as error:
                raise ValueError(f"CSV record {index}: {error}") from error
        if not self.opportunities:
            raise ValueError("CSV must contain at least one opportunity")
        for company in self.touches.values():
            for days in company.values():
                days.sort()

    def load_row(self, row, known, campaigns):
        if len(row) != len(HEADER):
            raise ValueError("expected seven fields")
        kind, record, company, day, campaign, stage, amount = row
        if not re.fullmatch(ID, record) or not re.fullmatch(ID, company):
            raise ValueError("invalid company or record ID")
        day = ordinal(day)
        key = kind, record
        if key in known:
            if row != known[key]:
                raise ValueError("conflicting duplicate record ID")
            return
        known[key] = row
        if kind == "opportunity":
            if campaign or stage not in {"open", "won", "lost"}:
                raise ValueError("opportunity requires a valid stage and blank campaign_id")
            self.opportunities[record] = (company, day, stage, cents(amount))
        elif kind == "touch":
            if stage or amount or not re.fullmatch(ID, campaign):
                raise ValueError("touch requires campaign_id and blank stage and amount_usd")
            campaigns.add(campaign)
            if len(campaigns) > MAX_CAMPAIGNS:
                raise ValueError(f"CSV exceeds the {MAX_CAMPAIGNS}-campaign limit")
            self.touches[company][campaign].append(day)
        else:
            raise ValueError("record_type must be opportunity or touch")

    def summarize(self, lookback):
        portfolio = Totals()
        by_campaign = defaultdict(Totals)
        for company, created, stage, amount in self.opportunities.values():
            if stage == "lost":
                continue
            matched = False
            for campaign, days in self.touches.get(company, {}).items():
                links = bisect_right(days, created) - bisect_left(days, created - lookback)
                if links:
                    by_campaign[campaign].add(stage, amount, links)
                    matched = True
            if matched:
                portfolio.add(stage, amount)
        return portfolio.as_dict(), [
            {"campaign_id": key, **value.as_dict(), "qualifying_touch_links": value.links}
            for key, value in sorted(by_campaign.items())
        ]


class Totals:
    def __init__(self):
        self.opportunities = 0
        self.pipeline = 0
        self.won = 0
        self.links = 0

    def add(self, stage, amount, links=0):
        self.opportunities += 1
        self.pipeline += amount
        if stage == "won":
            self.won += amount
        self.links += links

    def as_dict(self):
        return {"opportunities": self.opportunities, "pipeline_usd": dollars(self.pipeline),
                "won_usd": dollars(self.won)}


def dollars(value):
    return value // 100 if value % 100 == 0 else value / 100
