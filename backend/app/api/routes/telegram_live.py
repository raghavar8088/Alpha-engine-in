"""Telegram Live Trading Indian Option (REAL MONEY) - /api/telegram-live.

The option-buying calls of four Telegram channels as real option orders on Angel One
(app/services/telegram_live_engine.py). Each channel has its own On/Off switch, lots and "follow the channel's exit
messages"; all start OFF at 1 lot. Switching a channel ON needs the confirmation phrase, so a stray request can never
start real trading. Close and close-all are exits: Main Control lets them through even while the module is OFF.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.services import telegram_live_engine as engine

router = APIRouter(prefix="/api/telegram-live", tags=["telegram-live"])

CONFIRM = "REAL MONEY"


class ChannelRequest(BaseModel):
    channel: str = Field(..., min_length=3, max_length=64)        # the channel's name in t.me, e.g. "SMOC_Trading"
    on: bool | None = None
    lots: int | None = Field(default=None, ge=1, le=engine.MAX_LOTS)
    follow_exits: bool | None = None                               # sell when the channel says book profit / exit
    confirm: str | None = None                                     # "REAL MONEY" to switch a channel ON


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


@router.get("/calls")
async def calls(channel: str | None = Query(None, max_length=64), limit: int = Query(100, ge=1, le=500),
                current_user: dict = Depends(get_current_user)):
    return {"calls": await engine.calls(channel, limit)}


@router.get("/daily")
async def daily(limit: int = Query(120, ge=1, le=400), current_user: dict = Depends(get_current_user)):
    return {"days": await engine.daily(limit)}


@router.get("/orders")
async def orders(limit: int = Query(100, ge=1, le=500), current_user: dict = Depends(get_current_user)):
    return {"orders": await engine.order_log(limit)}


@router.post("/channel")
async def channel(req: ChannelRequest, current_user: dict = Depends(get_current_user)):
    if req.on is None and req.lots is None and req.follow_exits is None:
        raise HTTPException(400, "Nothing to change: send on, lots and/or follow_exits.")
    if req.on is True and not _confirmed(req.confirm):
        raise HTTPException(400, f"Switching a channel ON places real orders on Angel One: send confirm '{CONFIRM}'.")
    try:
        s = await engine.set_channel(req.channel, on=req.on, lots=req.lots, follow_exits=req.follow_exits)
    except engine.TelegramLiveError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"channel": req.channel, **s}


@router.post("/positions/{position_id}/close")
async def close_position(position_id: str, current_user: dict = Depends(get_current_user)):
    try:
        return await engine.request_close(position_id)
    except engine.TelegramLiveError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/close-all")
async def close_all(req: CloseAllRequest, current_user: dict = Depends(get_current_user)):
    if not _confirmed(req.confirm):
        raise HTTPException(400, f"Closing every real position needs confirm '{CONFIRM}'.")
    return await engine.close_all(switch_off=req.switch_off)
