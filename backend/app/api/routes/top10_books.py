"""Top-10 paper books API - Rs 2 lakh / Rs 10 lakh accounts on six desks' top 10 by Rank.

  GET  /api/top10-books/desks                          the desks, their picks and when they were picked
  GET  /api/top10-books/{desk}/summary?book=top2L      capital, equity, return, costs, skips
  GET  /api/top10-books/{desk}/leaderboard?book=       the ten: their record here and where they stood when picked
  GET  /api/top10-books/{desk}/positions?book=&status= OPEN | CLOSED | ALL
  POST /api/top10-books/{desk}/run                     copy that desk once, now
  GET  /api/top10-books/{desk}/accounts?group=         one group of picked accounts, each summarised
  GET  /api/top10-books/{desk}/accounts/positions?group=&status=   the positions of all of a group's accounts

The books copy the desks' own trades (app.services.top10_books); nothing here places an order or
asks a broker for a price. `book` is normalized rather than rejected, as on the other book APIs.
Besides top2L / top10L, a desk may carry picked books (16 Nov 2026: prem2L and prem50k, "Premium
Strategy", on nifty-scalp), named in /desks.
"""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_current_user
from app.services import top10_books as t10

router = APIRouter(prefix="/api/top10-books", tags=["top10-books"])


def _desk(desk: str) -> str:
    if t10.desk(desk) is None:
        raise HTTPException(status_code=404, detail=f"No top-10 books on '{desk}'")
    return desk


@router.get("/desks")
async def desks(_user: dict = Depends(get_current_user)):
    return {"picked_at": t10.PICKED_AT, "books": t10.BOOKS, "book_labels": t10.BOOK_LABEL,
            "desks": [{"desk": d.key, "label": d.label, "route": d.route, "instrument": d.instrument,
                       "max_open_positions": d.max_open,
                       "picks": [{"key": p.key, "name": p.name, "rank": p.rank, "score": p.score,
                                  "trades": p.trades} for p in d.picks],
                       # every book on the desk, picked books included, with its own label
                       "desk_books": [{"book": b, "label": t10.book_label(d.key, b),
                                       "capital": t10.book_capital(d.key, b),
                                       "picks": [p.key for p in t10.book_desk(d, b).picks]}
                                      for b in t10.book_keys(d.key)]}
                      for d in t10.DESKS.values()]}


@router.get("/{desk}/accounts")
async def accounts(desk: str, group: str = Query(..., description="rank-band | paper-top4 | top25-each | ready-live"),
                   _user: dict = Depends(get_current_user)):
    """One group of picked accounts with every account's summary (17 Nov 2026, nifty-scalp: the 20
    Rank-band accounts and the 8 Paper-book top-4 accounts). 404 for a group the desk does not have, so
    a page can tell "not deployed yet" from an empty account."""
    rows = await t10.accounts(_desk(desk), group)
    if not rows:
        raise HTTPException(status_code=404, detail=f"No '{group}' accounts on '{desk}'")
    return {"desk": desk, "group": group, "groups": t10.groups(desk), "accounts": rows, "total": len(rows)}


@router.get("/{desk}/accounts/positions")
async def account_positions(desk: str, group: str = Query(..., description="ready-live | top25-each | ..."),
                            status: str = Query("OPEN", description="OPEN | CLOSED | ALL"),
                            limit: int = Query(200, ge=1, le=1000), _user: dict = Depends(get_current_user)):
    """The positions of every account in one group together, newest first, each with its `book` (29 Nov 2026: the
    Ready to live strategies account on nifty-scalp, fifteen strategies with Rs 50,000 each). 404 for a group the
    desk does not have, as /accounts answers."""
    if group not in t10.groups(_desk(desk)):
        raise HTTPException(status_code=404, detail=f"No '{group}' accounts on '{desk}'")
    return {"desk": desk, "group": group, "status": status.upper(),
            "positions": await t10.group_positions(desk, group, status, limit)}


@router.get("/{desk}/summary")
async def summary(desk: str, book: str = Query("top2L"), _user: dict = Depends(get_current_user)):
    return await t10.summary(_desk(desk), book)


@router.get("/{desk}/leaderboard")
async def leaderboard(desk: str, book: str = Query("top2L"), _user: dict = Depends(get_current_user)):
    rows = await t10.leaderboard(_desk(desk), book)
    return {"desk": desk, "book": t10.normalize_book(book, desk), "rows": rows, "total": len(rows)}


@router.get("/{desk}/positions")
async def positions(desk: str, book: str = Query("top2L"),
                    status: str = Query("OPEN", description="OPEN | CLOSED | ALL"),
                    limit: int = Query(200, ge=1, le=1000), _user: dict = Depends(get_current_user)):
    return {"desk": desk, "book": t10.normalize_book(book, desk), "status": status.upper(),
            "positions": await t10.positions(_desk(desk), book, status, limit)}


@router.post("/{desk}/run")
async def run(desk: str, _user: dict = Depends(get_current_user)):
    return await t10.sync(entries=True, only=_desk(desk))
