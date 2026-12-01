from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.orchestrator import _serialize_agent_record, execute_agent_pipeline
from database.database import get_db
from database.repository import get_latest_agent_runs

router = APIRouter(prefix="/api/agents", tags=["agents"])


class RunAgentsRequest(BaseModel):
    model: str | None = None


@router.post("/run")
async def run_agents(payload: RunAgentsRequest | None = None, db: Session = Depends(get_db)):
    model_override = payload.model if payload else None
    result = await execute_agent_pipeline(db, model_override=model_override)
    return result


@router.get("/status")
def get_agents_status(db: Session = Depends(get_db)):
    runs = get_latest_agent_runs(db)
    serialized = [_serialize_agent_record(r) for r in runs]
    return {
        "last_run_id": serialized[0]["run_id"] if serialized else None,
        "agents": serialized,
    }
