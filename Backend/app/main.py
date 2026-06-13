from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from .database import engine, Base
from .routers import router
from .mqtt_handler import start_mqtt

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="IPS Hospital API",
    description="Sistema de localización en interiores para entornos hospitalarios",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.on_event("startup")
async def startup_event():
    start_mqtt()

@app.get("/")
def root():
    return {"sistema": "IPS Hospital", "version": "1.0.0", "estado": "operativo"}
