import argparse
import os
import sys
from datetime import date
from pathlib import Path

from openpyxl import load_workbook


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def clean(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def first_non_empty(current, new_value):
    return current if current not in (None, "", []) else new_value


def build_company_payload(row: dict) -> dict | None:
    company_id = clean(row.get("公司ID"))
    if company_id is None:
        return None

    short_name = clean(row.get("公司简称"))
    legal_name = clean(row.get("工商全称"))

    return {
        "itjuzi_id": str(company_id),
        "name": short_name or legal_name,
        "short_name": short_name,
        "legal_name": legal_name,
        "credit_code": clean(row.get("统一信用代码")),
        "website": clean(row.get("官网")),
        "business": clean(row.get("一句话简介")),
        "description": clean(row.get("公司简介")),
        "province": clean(row.get("省")),
        "city": clean(row.get("市")),
        "founded_year": clean(row.get("成立时间")),
        "operating_status": clean(row.get("运营状态")),
        "address": clean(row.get("地址")),
        "company_phone": clean(row.get("电话")),
        "company_email": clean(row.get("邮箱")),
        "source": "itjuzi_excel",
        "source_url": f"https://www.itjuzi.com/company/{company_id}",
        "itjuzi_url": f"https://www.itjuzi.com/company/{company_id}",
        "itjuzi_crawled_at": date.today(),
    }


def merge_company(existing: dict, new_payload: dict) -> dict:
    if not existing:
        return new_payload
    for key, value in new_payload.items():
        existing[key] = first_non_empty(existing.get(key), value)
    if not existing.get("name"):
        existing["name"] = existing.get("short_name") or existing.get("legal_name")
    return existing


def load_excel_rows(file_path: Path) -> list[dict]:
    workbook = load_workbook(file_path, read_only=True, data_only=True)
    try:
        sheet = workbook[workbook.sheetnames[0]]
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        workbook.close()

    headers = [clean(item) for item in rows[0]]
    data_rows = []
    for values in rows[1:]:
        data_rows.append({headers[index]: values[index] for index in range(len(headers))})
    return data_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="导入 daoru 目录下的 IT 桔子 Excel")
    parser.add_argument(
        "--folder",
        default=r"C:\Users\test\Downloads\daoru",
    )
    parser.add_argument(
        "--database-url",
        default="sqlite:///./data/itjuzi_data.db",
    )
    args = parser.parse_args()

    os.environ["DATABASE_URL"] = args.database_url

    from app.core.database import SessionLocal, init_db
    from app.services.import_service import ImportService

    init_db()

    folder = Path(args.folder)
    aggregated: dict[str, dict] = {}
    file_count = 0
    row_count = 0

    for file_path in sorted(folder.glob("*.xlsx")):
        file_count += 1
        for row in load_excel_rows(file_path):
            row_count += 1
            payload = build_company_payload(row)
            if not payload:
                continue
            aggregated[payload["itjuzi_id"]] = merge_company(
                aggregated.get(payload["itjuzi_id"], {}),
                payload,
            )

    db = SessionLocal()
    try:
        service = ImportService(db)
        result = service.batch_upsert_companies(
            list(aggregated.values()),
            source_platform="itjuzi_excel",
        )
    finally:
        db.close()

    print("excel_import_done")
    print(f"files={file_count}")
    print(f"rows={row_count}")
    print(f"unique_companies={len(aggregated)}")
    print(f"created={result['created']}")
    print(f"updated={result['updated']}")
    print(f"errors={len(result['errors'])}")
    if result["errors"]:
        for item in result["errors"][:20]:
            print(f"error={item}")


if __name__ == "__main__":
    main()
