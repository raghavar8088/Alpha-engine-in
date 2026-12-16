"""Indian Market Option Live Trading > Paper Trades (PAPER MONEY) - /api/option-paper. Read only.

Every strategy of the live desk that BUYS options, on its own Rs 50,000 paper account, 1 lot a trade, always on
(app/services/option_paper_engine.py). Its own prefix, so it is not part of the live module's API or its Main Control
switch. There is nothing to switch, size or close here: it trades by itself, and it can never send an order.
"""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_current_user
from app.services import option_paper_engine as engine

router = APIRouter(prefix="/api/option-paper", tags=["option-paper"])


@router.get("/summary")
async def summary(_user: dict = Depends(get_current_user)):
    return await engine.summary()


@router.get("/positions")
async def positions(status: str | None = Query(default=None, pattern="^(open|closed)$"),
                    book: str | None = Query(default=None, max_length=40), limit: int = Query(default=200, ge=1, le=2000),
                    _user: dict = Depends(get_current_user)):
    if book is not None and book not in engine.PICKS_BY_BOOK:
        raise HTTPException(404, f"no paper account for {book}")
    return {"positions": await engine.positions(status.upper() if status else None, book=book, limit=limit)}
