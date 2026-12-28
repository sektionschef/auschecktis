#!/usr/bin/env python3
"""
Sanity checks for input/heurigen_list.json, input/feste.json and data/*.json.
Exits with status 1 if any error is found, so the build/deploy stops.
"""

import json
import os
import re
import sys
from datetime import datetime

REQUIRED_MASTER_FIELDS = ["label", "website", "address", "link_opening_hours_page", "comment", "location", "lat", "lng"]
DETAIL_FIELDS = ["phone", "food", "garden", "transit", "parking", "payment", "notes", "sources", "checked"]
REQUIRED_EVENT_FIELDS = ["title", "start", "end"]
REQUIRED_FEST_FIELDS = ["slug", "name", "description", "location", "website", "link_dates_page", "comment", "dates"]


def validate_feste(base_dir: str) -> list:
    """Festivals may last several days, and their dates may have no times yet"""
    try:
        with open(os.path.join(base_dir, "input", "feste.json"), encoding="utf-8") as f:
            feste = json.load(f)
    except Exception as e:
        return [f"input/feste.json: {e}"]

    errors = []
    slugs = set()
    for i, fest in enumerate(feste):
        where = f"feste.json [{fest.get('slug', f'#{i}')}]"
        missing = [f for f in REQUIRED_FEST_FIELDS if f not in fest]
        if missing:
            errors.append(f"{where}: fields missing: {', '.join(missing)}")
            continue
        if fest["slug"] in slugs:
            errors.append(f"{where}: duplicate slug")
        slugs.add(fest["slug"])

        seen = set()
        for d in fest["dates"]:
            try:
                start, end = datetime.fromisoformat(d["start"]), datetime.fromisoformat(d["end"])
            except (KeyError, ValueError) as e:
                errors.append(f"{where}: invalid or missing date ({e})")
                continue
            if len(d["start"]) != len(d["end"]):
                errors.append(f"{where} {d['start']}: give times for both start and end, or for neither")
            if end < start:
                errors.append(f"{where} {d['start']}: end is before start")
            if start.date() in seen:
                errors.append(f"{where} {d['start']}: duplicate date")
            seen.add(start.date())
    return errors


def validate_details(key: str, details: dict) -> list:
    """All fields are optional, but every entry needs a source and the day it was checked"""
    where = f"heurigen_list.json [{key}] details"
    errors = [f"{where}: unknown field '{f}'" for f in details if f not in DETAIL_FIELDS]
    if not details.get("sources"):
        errors.append(f"{where}: 'sources' missing")
    try:
        datetime.strptime(details.get("checked", ""), "%Y-%m-%d")
    except ValueError:
        errors.append(f"{where}: 'checked' must be a date (YYYY-MM-DD)")
    if "phone" in details and not re.fullmatch(r"\+43 \d+ \d+", details["phone"]):
        errors.append(f"{where}: phone must look like '+43 1 2924106'")
    return errors


def validate(base_dir: str = ".") -> list:
    errors = validate_feste(base_dir)
    data_dir = os.path.join(base_dir, "data")

    try:
        with open(os.path.join(base_dir, "input", "heurigen_list.json"), encoding="utf-8") as f:
            master = json.load(f)
    except Exception as e:
        return [f"input/heurigen_list.json: {e}"]

    for key, entry in master.items():
        for field in REQUIRED_MASTER_FIELDS:
            if field not in entry:
                errors.append(f"heurigen_list.json [{key}]: field '{field}' missing")
        if not isinstance(entry.get("lat"), (int, float)) or not isinstance(entry.get("lng"), (int, float)):
            errors.append(f"heurigen_list.json [{key}]: lat/lng must be numbers")
        if "details" in entry:
            errors += validate_details(key, entry["details"])
        has_data = os.path.exists(os.path.join(data_dir, f"{key}.json"))
        if entry.get("permanently_closed"):
            if has_data:
                errors.append(f"data/{key}.json: '{key}' is permanently closed, move the file to data/archive/")
        elif not has_data:
            errors.append(f"heurigen_list.json [{key}]: data/{key}.json missing")

    for filename in sorted(os.listdir(data_dir)):
        if not filename.endswith(".json"):
            continue
        key = filename[:-5]
        name = f"data/{filename}"
        if key not in master:
            errors.append(f"{name}: no entry '{key}' in heurigen_list.json")
            continue
        try:
            with open(os.path.join(data_dir, filename), encoding="utf-8") as f:
                events = json.load(f)
        except Exception as e:
            errors.append(f"{name}: invalid JSON ({e})")
            continue
        if not isinstance(events, list):
            errors.append(f"{name}: must contain a JSON array")
            continue

        seen = set()
        for i, event in enumerate(events):
            where = f"{name} #{i}"
            missing = [f for f in REQUIRED_EVENT_FIELDS if f not in event]
            if missing:
                errors.append(f"{where}: fields missing: {', '.join(missing)}")
                continue
            where = f"{name} {event['start']}"
            try:
                start = datetime.fromisoformat(event["start"])
                end = datetime.fromisoformat(event["end"])
            except ValueError as e:
                errors.append(f"{where}: invalid date ({e})")
                continue
            if end <= start:
                errors.append(f"{where}: end is not after start")
            if start.date() != end.date():
                errors.append(f"{where}: end is on a different day")
            if event["title"] != master[key]["label"]:
                errors.append(f"{where}: title '{event['title']}' != label '{master[key]['label']}'")
            if event["start"] in seen:
                errors.append(f"{where}: duplicate entry")
            seen.add(event["start"])

    return errors


if __name__ == "__main__":
    errors = validate()
    for error in errors:
        print(f"❌ {error}")
    if errors:
        print(f"\n{len(errors)} error(s) in the data")
        sys.exit(1)
    print("✅ Data is valid")
