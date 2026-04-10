import logging
import threading
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import db_session, verify_crawler_token
from app.core.database import SessionLocal
from app.services.founder_enrichment_service import (
    OPENROUTER_API_KEY,
    run_enrichment_batch,
    select_companies_for_enrichment,
)


router = APIRouter()
logger = logging.getLogger(__name__)

_founder_enrichment_tasks: dict[str, dict[str, Any]] = {}


class FounderEnrichmentStartRequest(BaseModel):
    company_ids: list[int] | None = None
    limit: int | None = None
    only_incomplete: bool = True


def _make_task_state(task_id: str) -> dict[str, Any]:
    return {
        "task_id": task_id,
        "status": "starting",
        "total": 0,
        "processed": 0,
        "discovered": 0,
        "updated": 0,
        "current_company": "",
        "logs": [],
        "started_at": datetime.now().isoformat(),
        "finished_at": None,
        "stop_requested": False,
    }


def _enrichment_worker(task_id: str, company_ids: list[int]) -> None:
    task_state = _founder_enrichment_tasks[task_id]
    db = SessionLocal()
    try:
        run_enrichment_batch(db, company_ids, task_state)
    except Exception as exc:
        task_state["status"] = "error"
        task_state["logs"].append(f"任务出错: {str(exc)[:200]}")
        logger.exception("founder enrichment task failed")
    finally:
        task_state["finished_at"] = datetime.now().isoformat()
        db.close()


@router.post("/start")
def start_founder_enrichment(
    payload: FounderEnrichmentStartRequest,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict[str, Any]:
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=400, detail="OPENROUTER_API_KEY is not configured")

    for task in _founder_enrichment_tasks.values():
        if task.get("status") == "running":
            return {"success": False, "message": "已有任务在运行中", "data": {"task_id": task["task_id"]}}

    companies = select_companies_for_enrichment(
        db,
        company_ids=payload.company_ids,
        limit=payload.limit,
        only_incomplete=payload.only_incomplete,
    )
    if not companies:
        return {"success": False, "message": "没有可处理的公司"}

    task_id = str(uuid.uuid4())[:12]
    task_state = _make_task_state(task_id)
    _founder_enrichment_tasks[task_id] = task_state

    thread = threading.Thread(
        target=_enrichment_worker,
        args=(task_id, [company.id for company in companies]),
        daemon=True,
    )
    thread.start()

    return {
        "success": True,
        "data": {
            "task_id": task_id,
            "company_count": len(companies),
        },
    }


@router.get("/status/{task_id}")
def get_founder_enrichment_status(
    task_id: str,
    _: str = Depends(verify_crawler_token),
) -> dict[str, Any]:
    task_state = _founder_enrichment_tasks.get(task_id)
    if not task_state:
        raise HTTPException(status_code=404, detail="task not found")

    return {
        "success": True,
        "data": {
            "task_id": task_state["task_id"],
            "status": task_state["status"],
            "total": task_state["total"],
            "processed": task_state["processed"],
            "discovered": task_state["discovered"],
            "updated": task_state["updated"],
            "current_company": task_state["current_company"],
            "logs": task_state["logs"][-50:],
            "started_at": task_state["started_at"],
            "finished_at": task_state["finished_at"],
        },
    }


@router.post("/stop/{task_id}")
def stop_founder_enrichment(
    task_id: str,
    _: str = Depends(verify_crawler_token),
) -> dict[str, Any]:
    task_state = _founder_enrichment_tasks.get(task_id)
    if not task_state:
        raise HTTPException(status_code=404, detail="task not found")

    task_state["stop_requested"] = True
    return {"success": True, "message": "已请求停止"}
