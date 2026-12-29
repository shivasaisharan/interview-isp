"""
Safe, tenant-scoped administrative role restoration utility for Global Tech Solutions.
Usage:
  .\\venv\\Scripts\\python.exe scripts/restore_org_admin.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import SessionLocal, engine, Base
from app.services.seed_service import ensure_schema_columns, ensure_primary_hr_admin


def main():
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    db = SessionLocal()
    try:
        restored = ensure_primary_hr_admin(db)
        if restored:
            print("SUCCESS: Restored Sarah Jenkins (hr@smartrecruit.io) to ADMIN in Global Tech Solutions.")
        else:
            print("OK: Sarah Jenkins (hr@smartrecruit.io) is already ADMIN in Global Tech Solutions.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
