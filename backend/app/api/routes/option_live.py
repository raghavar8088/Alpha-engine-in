"""Indian Market Option Live Trading (REAL MONEY) - /api/option-live.

Six Premium Strategies books copied into real NFO option orders on Angel One (app/services/option_live_engine.py).
Each strategy has its own On/Off switch and lots; all start OFF. Switching one ON needs the confirmation phrase, so
a stray request can never start real trading. Close and close-all are exits: Main Control lets them through even
while the module is OFF.

Since 30 Dec 2026 a strategy also has `fast` (off | shadow | on) and `fast_exit` (app/services/option_live_fast.py),
both off until they are set here; "on" and fast_exit need the same phrase. GET /fast shows them and what they recorded.
That module is imported only where it is used: a fault in it can never take the switches or Close away.

Since 1 Jan 2027 strategies are also added from the Premium Strategies page (option_live_engine, "ADDED FROM THE PREMIUM
STRATEGIES PAGE"): GET /page-picks says what the desk lists, GET /page-picks/look what one strategy would buy, and POST
/page-picks/add (with the phrase: the strategy is ON at once) and /page-picks/remove change it. A refusal of the desk is a
normal answer, {"ok": false, "why": ...}, as the Delta desks give it.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.services import option_live_engine as engine

router = APIRouter(prefix="/api/option-live", tags=["option-live"])

CONFIRM = "REAL MONEY"


class StrategyRequest(BaseModel):
    book: str = Field(..., min_length=3, max_length=80)        # "ACCT|MKT", e.g. "AX-03|NIFTY"
    on: bool | None = None
    lots: int | None = Field(default=None, ge=1, le=engine.MAX_LOTS)
    confirm: str | None = None                                   # "REAL MONEY" to switch a strategy ON
    fast: str | None = Field(default=None, pattern="^(off|shadow|on)$")      # its entry at the touch
    fast_exit: bool | None = None                                 # its unfilled exit orders priced again after 2 s


class AddRequest(BaseModel):
    key: str = Field(..., min_length=3, max_length=80)           # "ACCT|MKT", the Premium Strategies row's key
    lots: int | None = Field(default=None, ge=1, le=engine.MAX_LOTS)
    name: str | None = Field(default=None, max_length=300)
    confirm: str | None = None                                   # "REAL MONEY"


class RemoveRequest(BaseModel):
    key: str = Field(..., min_length=3, max_length=80)


class CloseAllRequest(BaseModel):
    confirm: str | None = None
    switch_off: bool = True


def _confirmed(text: str | None) -> bool:
    return (text or "").strip().upper() == CONFIRM


@router.get("/summary")
async def summary(current_user: dict = Depends(get_current_user)):
    return await engine.summary()


@router.get("/positions")
async def positions(status: str | None = Query(None, pattern="^(open|closed|void)$"),
                    limit: int = Query(200, ge=1, le=1000),
                    current_user: dict = Depends(get_current_user)):
    return {"positions": await engine.positions(status, limit)}


@router.get("/daily")
async def daily(limit: int = Query(120, ge=1, le=400), current_user: dict = Depends(get_current_user)):
    return {"days": await engine.daily(limit)}


@router.get("/orders")
async def orders(limit: int = Query(100, ge=1, le=500), current_user: dict = Depends(get_current_user)):
    return {"orders": await engine.order_log(limit)}


@router.post("/strategy")
async def strategy(req: StrategyRequest, current_user: dict = Depends(get_current_user)):
    speed = req.fast is not None or req.fast_exit is not None
    if req.on is None and req.lots is None and not speed:
        raise HTTPException(400, "Nothing to change: send on and/or lots.")
    if req.on is True and not _confirmed(req.confirm):
        raise HTTPException(400, f"Switching a strategy ON places real orders on Angel One: send confirm '{CONFIRM}'.")
    if (req.fast == "on" or req.fast_exit is True) and not _confirmed(req.confirm):
        raise HTTPException(400, f"This changes how real orders are sent to Angel One: send confirm '{CONFIRM}'.")
    try:
        s = {}
        if speed:
            from app.services import option_live_fast
            s = await option_live_fast.set_fast(req.book, fast=req.fast, fast_exit=req.fast_exit)
        if req.on is not None or req.lots is not None:
            s = {**await engine.set_strategy(req.book, on=req.on, lots=req.lots), **s}
    except engine.OptionLiveError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"book": req.book, **s}


@router.get("/page-picks")
async def page_picks(current_user: dict = Depends(get_current_user)):
    return await engine.page_picks()


@router.get("/page-picks/look")
async def look(key: str = Query(..., min_length=3, max_length=80), current_user: dict = Depends(get_current_user)):
    return await engine.look(key)


@router.post("/page-picks/add")
async def add_pick(req: AddRequest, current_user: dict = Depends(get_current_user)):
    if not _confirmed(req.confirm):
        raise HTTPException(400, f"Adding a strategy places real orders on Angel One: send confirm '{CONFIRM}'.")
    try:
        return await engine.add_pick(req.key, req.lots, req.name)
    except engine.OptionLiveError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/page-picks/remove")
async def remove_pick(req: RemoveRequest, current_user: dict = Depends(get_current_user)):
    return await engine.remove_pick(req.key)


@router.get("/fast")
async def fast(days: int = Query(15, ge=1, le=120), current_user: dict = Depends(get_current_user)):
    from app.services import option_live_fast
    return await option_live_fast.view(days)


@router.post("/positions/{position_id}/close")
async def close_position(position_id: str, current_user: dict = Depends(get_current_user)):
    try:
        return await engine.request_close(position_id)
    except engine.OptionLiveError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/close-all")
async def close_all(req: CloseAllRequest, current_user: dict = Depends(get_current_user)):
    if not _confirmed(req.confirm):
        raise HTTPException(400, f"Closing every real position needs confirm '{CONFIRM}'.")
    return await engine.close_all(switch_off=req.switch_off)
