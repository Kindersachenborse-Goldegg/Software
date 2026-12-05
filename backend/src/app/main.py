from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.routers import admin, auth, internal, items, lists, sales

app = FastAPI(title="KSB Backend")

app.include_router(auth.router, prefix="/api")
app.include_router(lists.router, prefix="/api")
app.include_router(items.router, prefix="/api")
app.include_router(internal.router, prefix="/api")
app.include_router(sales.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "error", "db": "down"})
    return {"status": "ok", "db": "ok"}
