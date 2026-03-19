import uvicorn
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI

from src.api.trials_router import router as trials_router
from src.api.devices_router import router as devices_router

    
app = FastAPI(title="MastroPoll API Gateway")

origins = [
    "http://127.0.0.1:8000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://localhost:3000",
    "https://grafana.reinvent.witmo.eu"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(devices_router)
app.include_router(trials_router)


if __name__ == "__main__":
    uvicorn.run("api_rest:app", host="0.0.0.0", port=8000, reload=True)
