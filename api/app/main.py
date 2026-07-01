from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.routers import jobs


def create_tables():
    Base.metadata.create_all(bind=engine)


app = FastAPI(title="Transaction Pipeline API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    create_tables()


@app.get("/", tags=["health"])
def health():
    return {"status": "ok"}


app.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
