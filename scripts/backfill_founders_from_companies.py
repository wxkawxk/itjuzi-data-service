import argparse
import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def has_founding_team(company) -> bool:
    return isinstance(company.founding_team, list) and bool(company.founding_team)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill founder candidates from companies.founding_team")
    parser.add_argument(
        "--database-url",
        default="sqlite:///./data/itjuzi_data.db",
    )
    parser.add_argument("--company-id", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--only-needs-sync",
        action="store_true",
        help="Only process companies with pending or failed founder sync status",
    )
    args = parser.parse_args()

    os.environ["DATABASE_URL"] = args.database_url

    from app.core.database import SessionLocal, init_db
    from app.models.company import Company
    from app.services.import_service import ImportService

    init_db()

    db = SessionLocal()
    try:
        query = db.query(Company).order_by(Company.id.asc())
        if args.company_id:
            query = query.filter(Company.id == args.company_id)

        processed_companies = 0
        processed_founders = 0
        created = 0
        updated = 0
        skipped = 0
        errors: list[str] = []

        for company in query.all():
            if not has_founding_team(company):
                continue
            if args.only_needs_sync and company.founder_sync_status not in (None, "pending", "failed"):
                continue

            try:
                service = ImportService(db)
                result = service.sync_founders_for_company(
                    company,
                    source_platform="backfill_script",
                )
                processed_companies += 1
                processed_founders += result.get("processed", 0)
                created += result.get("created", 0)
                updated += result.get("updated", 0)
                skipped += result.get("skipped", 0)
            except Exception as exc:
                db.rollback()
                errors.append(f"{company.id}:{exc}")

            if args.limit and processed_companies >= args.limit:
                break
    finally:
        db.close()

    print("founder_backfill_done")
    print(f"companies={processed_companies}")
    print(f"founders={processed_founders}")
    print(f"created={created}")
    print(f"updated={updated}")
    print(f"skipped={skipped}")
    print(f"errors={len(errors)}")
    for item in errors[:20]:
        print(f"error={item}")


if __name__ == "__main__":
    main()
