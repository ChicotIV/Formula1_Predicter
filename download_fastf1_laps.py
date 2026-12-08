"""
Downloads FastF1 lap data (tyres, stints, pit stops, lap times) for every race
since 2018 and saves it in CSV_files/fastf1_laps.csv.

You can run it as often as you like. Each run:
  1. reads fastf1_laps.csv to see which races are already saved,
  2. downloads only the races that are still missing,
  3. adds each race to the CSV right after it is downloaded.

FastF1 allows about 500 downloads per hour (roughly 35-45 races), so getting
every race takes a few runs. Just run it again an hour later and it continues
where it stopped.

Run it from your notebook with:
    %run download_fastf1_laps.py
"""

import logging
import os

import fastf1
import pandas as pd
from fastf1.exceptions import RateLimitExceededError

FIRST_YEAR = 2018

FOLDER = os.path.dirname(os.path.abspath(__file__))
RACES_CSV = os.path.join(FOLDER, "CSV_files", "races.csv")
LAPS_CSV = os.path.join(FOLDER, "CSV_files", "fastf1_laps.csv")


def csv_has_data():
    """True if fastf1_laps.csv exists and is not empty."""
    return os.path.exists(LAPS_CSV) and os.path.getsize(LAPS_CSV) > 0


def download_race(year, round_number):
    """Download one race with FastF1 and return its laps as a DataFrame."""
    # The round number points to exactly one race, so FastF1 can't pick the wrong one
    session = fastf1.get_session(year, round_number, "R")
    # Only the lap data: skip car sensors, GPS, weather and race control messages.
    # That is much faster and uses fewer of the 500 downloads per hour.
    session.load(telemetry=False, weather=False, messages=False)
    return pd.DataFrame(session.laps)


def save_race(laps, race_id, year, round_number, name):
    """Label the laps with their race and add them to the end of the CSV."""
    laps.insert(0, "raceId", race_id)  # same raceId as in your other CSV files
    laps.insert(1, "year", year)
    laps.insert(2, "round", round_number)
    laps.insert(3, "race", name)

    # FastF1 times look like "0 days 00:01:31.234". Save them as seconds (91.234).
    for column in laps.select_dtypes("timedelta").columns:
        laps[column] = laps[column].dt.total_seconds()

    if csv_has_data():
        # Same columns in the same order as the rows that are already in the file
        laps = laps.reindex(columns=pd.read_csv(LAPS_CSV, nrows=0).columns)
        laps.to_csv(LAPS_CSV, mode="a", header=False, index=False)  # "a" = add to the end
    else:
        laps.to_csv(LAPS_CSV, index=False)  # first race: new file with column names


def main():
    # FastF1 prints a lot of messages. Only show real errors, so the lines
    # this script prints are easy to read.
    fastf1.set_log_level("ERROR")
    logging.getLogger("requests_cache").setLevel(logging.ERROR)

    # 1. All races since FIRST_YEAR, in calendar order
    races = pd.read_csv(RACES_CSV, na_values="\\N")
    races = races[races["year"] >= FIRST_YEAR].sort_values(["year", "round"])

    # 2. Which of them are already in the CSV?
    if csv_has_data():
        saved_ids = set(pd.read_csv(LAPS_CSV, usecols=["raceId"])["raceId"])
    else:
        saved_ids = set()
    missing = races[~races["raceId"].isin(saved_ids)]
    print(f"{len(races) - len(missing)} of {len(races)} races already saved, "
          f"{len(missing)} to download.\n")

    # 3. Download the missing races one by one
    saved_now = 0
    limit_hits = 0
    failed = []

    for race_id, year, round_number, name in zip(
        missing["raceId"], missing["year"], missing["round"], missing["name"]
    ):
        label = f"{year} {name}"
        try:
            laps = download_race(int(year), int(round_number))
        except RateLimitExceededError:
            limit_hits += 1  # download limit reached: this race is tried again next run
            continue
        except Exception as error:  # usually broken or missing data at FastF1
            failed.append(label)
            print(f"failed  {label}  ({type(error).__name__})")
            continue

        if laps.empty:
            failed.append(label)
            print(f"failed  {label}  (no laps)")
            continue

        save_race(laps, race_id, year, round_number, name)
        saved_now += 1
        print(f"saved   {label}  ({len(laps)} laps)")

    # 4. Summary
    total = len(races) - len(missing) + saved_now
    print(f"\nAdded {saved_now} races this run. "
          f"fastf1_laps.csv now has {total} of {len(races)} races.")
    if limit_hits:
        print(f"Blocked by FastF1's download limit (500 per hour): {limit_hits} races. "
              "Run this again in about an hour to get them.")
    if failed:
        print("Failed for another reason (tried again next run): " + ", ".join(failed))


if __name__ == "__main__":
    main()
