import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError

from app.database import Base, engine
from app.routers import approvals, documents, users


def create_tables_with_retry(max_retries: int = 10, delay: int = 2):
    for attempt in range(max_retries):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except SQLAlchemyError:
            if attempt == max_retries - 1:
                raise
            time.sleep(delay)


create_tables_with_retry()

from app.seed import seed  # noqa: E402

seed()

app = FastAPI(
    title="内部文档版本管理与审批发布系统",
    description="管理内部制度文档的版本、审批流程和发布控制",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={"detail": "数据库操作出错，请稍后重试"},
    )


@app.get("/health", tags=["系统"])
def health_check():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/docs")


app.include_router(documents.router)
app.include_router(approvals.router)
app.include_router(users.router)
