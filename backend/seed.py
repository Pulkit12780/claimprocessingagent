"""Rebuild the database from data/: uv run -m backend.seed"""

from backend import db


def main() -> None:
    """Rebuild the database and print what was loaded."""
    counts = db.seed()
    print(f"Seeded {db.path()}")
    for name, count in counts.items():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
