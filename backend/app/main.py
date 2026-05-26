from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.config import settings
from app.database import init_db
from app.routes import router
from app.strategy import check_pending_invites, check_sample_delivery

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.add_job(check_pending_invites, "interval", hours=3, id="check_invites")
    scheduler.add_job(check_sample_delivery, "interval", hours=6, id="check_samples")
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="TikTok Creator Outreach", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
