"""Shared settings for the pipeline.

Database connection: set the NJT_DB_URL environment variable, e.g.
    export NJT_DB_URL="postgresql://<your_user>@localhost:5432/njtransit"
Passwords are never stored in the code: use PGPASSWORD or a ~/.pgpass file
(libpq reads both). Without NJT_DB_URL the default below connects to a local
server as your operating-system user.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_URL = os.environ.get("NJT_DB_URL", "postgresql://localhost:5432/njtransit")

RAW = ROOT / "data" / "raw"
RAW_NJT = RAW / "njt"              # Kaggle monthly CSVs + invalid_trains files
RAW_WEATHER = RAW / "weather"      # Meteostat hourly CSVs
RAW_EVENTS = RAW / "events"        # nflverse / NHL / NBA schedules
RAW_OFFICIAL = RAW / "official"    # NJ Transit monthly performance
RAW_STATIONS = RAW / "stations"    # reference station list with coordinates
REFERENCE = ROOT / "data" / "reference"
# Output folder: reports/ by default. Set NJT_OUTPUT_DIR (e.g. to sample_output) to write
# tables and figures somewhere else, so a test run never overwrites the published results.
OUTPUT = Path(os.environ["NJT_OUTPUT_DIR"]).resolve() if os.environ.get("NJT_OUTPUT_DIR") else ROOT / "reports"
FIGURES = OUTPUT / "figures"
TABLES = OUTPUT / "tables"
FIGURES.mkdir(parents=True, exist_ok=True)
TABLES.mkdir(parents=True, exist_ok=True)

TZ = "America/New_York"

# Study window
START_DATE = "2018-03-01"
END_DATE = "2020-05-31"

# Time split (by service date, never random)
TRAIN_END = "2019-06-30"     # train: 2018-03 .. 2019-06 (16 months)
VALID_END = "2019-10-31"     # valid: 2019-07 .. 2019-10 (4 months)
TEST_END = "2020-02-29"      # test:  2019-11 .. 2020-02 (4 months, last normal months)
# 2020-03 .. 2020-05 = pandemic stress test

# Event window around game start: a stop counts as an "event stop" if the game
# starts between EVENT_PRE_H hours after and EVENT_POST_H hours before the stop.
# i.e. stop time in [start - EVENT_PRE_H, start + EVENT_POST_H]
EVENT_PRE_H = 3.0     # crowds arriving before the game
EVENT_POST_H = 4.5    # game length (~2.5 to 3.5 h) plus the crowd leaving

LATE_MIN = 5          # main target: 5+ minutes late
LATE_MIN_CHECK = 10   # robustness check
MAX_DELAY_MIN = 360   # delays above 6 hours are treated as scrape errors

for p in (RAW_NJT, RAW_WEATHER, RAW_EVENTS, RAW_OFFICIAL, RAW_STATIONS, REFERENCE, FIGURES, TABLES):
    p.mkdir(parents=True, exist_ok=True)
