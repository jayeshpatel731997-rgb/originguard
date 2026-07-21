"""Create the deterministic local demonstration database."""

from pathlib import Path

from originguard import seed_database


if __name__ == "__main__":
    target = seed_database(Path("var/originguard.db"))
    print(f"Created synthetic demo database at {target}")
