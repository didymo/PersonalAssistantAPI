"""Add this database's person, and optionally one example routine.

    python -m db.seed_profile --name Mum --type elder \\
        --timezone Australia/Sydney --example-routine

Safe to run twice: whatever already exists is left as it is.
"""

import argparse
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text

from app.config import Settings
from app.database import database_url


def timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        raise argparse.ArgumentTypeError(f"unknown timezone: {name}") from None
    return name


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Seed one profile database")
    parser.add_argument("--name", required=True)
    parser.add_argument(
        "--type", required=True, choices=["elder", "standard", "caregiver"]
    )
    parser.add_argument("--timezone", required=True, type=timezone)
    parser.add_argument(
        "--example-routine",
        action="store_true",
        help="add 'Morning Medication' at 09:00 every day",
    )
    args = parser.parse_args(argv)

    engine = create_engine(database_url(Settings(), "app"))
    with engine.begin() as connection:
        added = connection.execute(
            text(
                "INSERT INTO profiles (name, type, timezone)"
                " VALUES (:name, :type, :timezone) ON CONFLICT DO NOTHING"
            ),
            {"name": args.name, "type": args.type, "timezone": args.timezone},
        ).rowcount
        print("Profile added." if added else "Profile already there.")
        if args.example_routine:
            added = connection.execute(
                text(
                    "INSERT INTO routines (profile_id, name, category,"
                    " scheduled_time, days_of_week, priority)"
                    " SELECT id, 'Morning Medication', 'medication', '09:00',"
                    " ARRAY[1, 2, 3, 4, 5, 6, 7], 5 FROM profiles"
                    " WHERE NOT EXISTS (SELECT FROM routines"
                    " WHERE name = 'Morning Medication')"
                )
            ).rowcount
            print("Routine added." if added else "Routine already there.")
    engine.dispose()


if __name__ == "__main__":
    main()
