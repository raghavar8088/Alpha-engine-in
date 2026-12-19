"""Indian Market Option Live Trading > Best Backtested Strategies (PAPER MONEY) - /api/best-bt. Read only.

The 63 option-BUYING strategies of the owner's 19 Dec 2026 backtest tables, each on its own Rs 50,000 paper account, 1 lot
a trade, always on (app/services/best_bt_engine.py). Its own prefix, so it is not part of the live module's API or its Main
Control switch. There is nothing to switch, size or close here: it trades by itself, and it can never send an order.
"""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_current_user
from app.services import best_bt_engine as engine

router = APIRouter(prefix="/api/best-bt", tags=["best-bt"])


@router.get("/summary")
async def summary(_user: dict = Depends(get_current_user)):
    return await engine.summary()


@router.get("/positions")
async def positions(status: str | None = Query(default=None, pattern="^(open|closed)$"),
                    book: str | None = Query(default=None, max_length=40), limit: int = Query(default=200, ge=1, le=2000),
                    _user: dict = Depends(get_current_user)):
    if book is not None and book not in engine.BOOKS_BY_ID:
        raise HTTPException(404, f"no paper account {book}")
    return {"positions": await engine.positions(status.upper() if status else None, book=book, limit=limit)}
