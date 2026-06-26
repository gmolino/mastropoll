from datetime import datetime, timezone, timedelta
from uuid import UUID
from jose import jwt

from fastapi import Body
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer

from sqlmodel import Session, create_engine, SQLModel, select
from src.core.database import DB_URL, engine
from src.core.config import settings
from src.api.schemas import (
    ScheduleTrialsForm
)
from src.models.models import (
    ScheduleTrials,
    TrialStatus
    )

from fastapi import APIRouter

# Definimos el router. 'tags' ayuda a organizar la documentación interactiva (/docs)
router = APIRouter(
    prefix="/trials",
    tags=["Trials"]
)

auth_scheme = HTTPBearer()

# --- Endpoints ---

# NO esta securizado porque viene de grafana
@router.post("/schedule/{node_source}")
def schedule_trial(form_data: ScheduleTrialsForm, node_source):
    with Session(engine) as session:

        db_trial = ScheduleTrials(
            name_trial=form_data.name_trial,
            start_time=form_data.start_time,
            duration=form_data.duration,
            status=TrialStatus.PENDING,
            node_source=node_source
        )
        session.add(db_trial)
        session.commit()
        session.refresh(db_trial)
        return db_trial

# NO esta securizado porque viene de grafana: , token: str = Depends(auth_scheme)
@router.post("/update/{trial_id}")
async def update_trial_status(trial_id:UUID,
    status: TrialStatus = Body(..., embed=True)):

    with Session(engine) as session:
        # 1. Buscar el ensayo por ID
        db_trial = session.get(ScheduleTrials, trial_id)
        if not db_trial:
            raise HTTPException(status_code=404, detail="Ensayo no encontrado")

        db_trial.status = status

        # 3. Guardar cambios
        session.add(db_trial)
        session.commit()
        session.refresh(db_trial)

        print(f"[*] Ensayo {trial_id} actualizado a {status}")
        return db_trial


@router.get("/pending/{node_source}")
async def pending_trials(node_source, token: str = Depends(auth_scheme)):

    with Session(engine) as session:
        statement = select(ScheduleTrials).where(
            ScheduleTrials.status==TrialStatus.PENDING,
            ScheduleTrials.node_source == node_source
        )
        results = session.exec(statement)
        configs = results.all()
        return configs


@router.get("/cancelled/{node_source}/{trial_id}")
async def pending_trials(node_source, trial_id:UUID, token: str = Depends(auth_scheme)):

    with Session(engine) as session:
        statement = select(ScheduleTrials).where(
            ScheduleTrials.id == trial_id,
            ScheduleTrials.node_source == node_source,
            ScheduleTrials.status==TrialStatus.CANCELLED)
        results = session.exec(statement)
        configs = results.first()
        return configs
