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

SQLModel.metadata.create_all(engine) 

# echo=True. Muestra el SQL real en la consola
engine = create_engine(
    DB_URL,
    echo=False,
    pool_size=5,    # Mantiene 5 conexiones abiertas para mayor velocidad
    max_overflow=10 # Permite hasta 10 conexiones extra en picos de carga
)

# --- Endpoints ---

# NO esta securizado porque viene de grafana
@router.post("/schedule/{device_source}")
def schedule_trial(form_data: ScheduleTrialsForm, device_source):
    with Session(engine) as session:

        db_trial = ScheduleTrials(
            name_trial=form_data.name_trial,
            start_time=form_data.start_time,
            duration=form_data.duration,
            status=TrialStatus.PENDING,
            device_source=device_source
        )
        session.add(db_trial)
        session.commit()
        session.refresh(db_trial)
        return db_trial


@router.get("/pending/{device_source}")
async def pending_trials(device_source, token: str = Depends(auth_scheme)):

    with Session(engine) as session:
        statement = select(ScheduleTrials).where(
            ScheduleTrials.status==TrialStatus.PENDING)
        results = session.exec(statement)
        configs = results.all()
        return configs


@router.patch("/update/{trial_id}")
async def update_trial_status(trial_id:UUID,
    status: TrialStatus = Body(..., embed=True), token: str = Depends(auth_scheme)):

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
