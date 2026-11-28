from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly from command line
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, init_db
from app.services.catalog_seeder import seed_all_tiwa_data


def main() -> None:
    init_db()
    with SessionLocal() as db:
        result = seed_all_tiwa_data(db)
        print("Seeding completed:", result)


if __name__ == "__main__":
    main()
