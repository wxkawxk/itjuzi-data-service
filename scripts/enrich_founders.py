import argparse
import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch enrich founder resumes")
    parser.add_argument("--database-url", default="sqlite:///./data/itjuzi_data.db")
    parser.add_argument("--company-id", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--all",
        action="store_true",
        help="Process all candidate companies instead of only incomplete ones",
    )
    args = parser.parse_args()

    os.environ["DATABASE_URL"] = args.database_url

    from app.core.database import SessionLocal, init_db
    from app.services.founder_enrichment_service import (
        run_enrichment_batch,
        select_companies_for_enrichment,
    )

    init_db()

    db = SessionLocal()
    try:
        companies = select_companies_for_enrichment(
            db,
            company_ids=[args.company_id] if args.company_id else None,
            limit=args.limit,
            only_incomplete=not args.all,
        )
        task_state = {
            "task_id": "script",
            "status": "starting",
            "total": 0,
            "processed": 0,
            "discovered": 0,
            "updated": 0,
            "current_company": "",
            "logs": [],
            "stop_requested": False,
        }
        result = run_enrichment_batch(db, [company.id for company in companies], task_state)
    finally:
        db.close()

    print("founder_enrichment_done")
    print(f"companies={result['companies_processed']}")
    print(f"discovered={result['discovered']}")
    print(f"updated={result['updated']}")
    print(f"errors={result['errors']}")


if __name__ == "__main__":
    main()
