"""Delta Exchange Live Trading -> Delta Options Trading (13 Dec 2026): the two real-money option desks' routes.

Mounted inside the premium-paper router (premium_paper.py, at its end), so they sit under /api/premium-paper/live,
which the API cache never caches. Every route is behind the app's login (get_current_user); every change that can
put money at risk needs the words REAL MONEY (delta_options_live checks them)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException

from app.api.deps import get_current_user

router = APIRouter(prefix="/live/options", tags=["delta-options"])


def _desk(desk: str) -> str:
    from app.services import delta_options_live as O
    if desk not in O.DESKS:
        raise HTTPException(status_code=404, detail="Not Found")
    return desk


@router.get("/desk/{desk}")
async def options_desk_status(desk: str, _user: dict = Depends(get_current_user)):
    from app.services import delta_options_live as O
    return await O.status(_desk(desk))


@router.get("/desk/{desk}/trades")
async def options_desk_trades(desk: str, key: str = "", _user: dict = Depends(get_current_user)):
    """One strategy's real trades on the desk (its View all details). Read only."""
    from app.services import delta_options_live as O
    return await O.trades(_desk(desk), key)


@router.post("/desk/{desk}/mode")
async def options_desk_mode(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """{"mode": "off" | "live", "confirm": "REAL MONEY" (live only), "pin"?}."""
    from app.services import delta_options_live as O
    r = await O.set_mode(_desk(desk), str(payload.get("mode") or ""), payload.get("confirm"), payload.get("pin"))
    return {**r, "status": await O.status(desk)}


@router.post("/desk/{desk}/setting")
async def options_desk_setting(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """{"name": "legs_together", "value": "off" | "shadow" | "on"} or {"name": "look_s", "value": 0 (OFF) | seconds}.
    A step up needs "confirm": "REAL MONEY" (and "pin"?), a step down neither. Counts from the desk's next pass."""
    from app.services import delta_options_live as O
    r = await O.set_setting(_desk(desk), str(payload.get("name") or ""), payload.get("value"), payload.get("confirm"),
                            payload.get("pin"))
    return {**r, "status": await O.status(desk)}


@router.post("/desk/{desk}/pick")
async def options_desk_pick(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """{"key": "acct|mkt", "contracts"? (lots), "on"?, "confirm"? (raising the lots or ON), "pin"?}."""
    from app.services import delta_options_live as O
    lots = payload.get("lots", payload.get("contracts"))
    r = await O.set_pick(_desk(desk), payload.get("key"), lots, payload.get("on"), payload.get("confirm"),
                         payload.get("pin"))
    return {**r, "status": await O.status(desk)}


@router.post("/desk/{desk}/close")
async def options_desk_close(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """One open position closed now: {"id", "confirm": "REAL MONEY"}. The desk's and the strategy's switches stay."""
    from app.services import delta_options_live as O
    r = await O.close_copy(_desk(desk), str(payload.get("id") or ""), payload.get("confirm"))
    return {**r, "status": await O.status(desk)}


@router.get("/page-picks")
async def options_page_picks(_user: dict = Depends(get_current_user)):
    """What the Premium Strategies page reads to add an option book to an options desk. Read only."""
    from app.services import delta_options_live as O
    return await O.page_picks()


@router.post("/desk/{desk}/add-pick")
async def options_desk_add_pick(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """{"key": "acct|mkt", "confirm": "REAL MONEY", "contracts"? (lots), "pin"?, "name"?}."""
    from app.services import delta_options_live as O
    lots = payload.get("lots", payload.get("contracts"))
    r = await O.add_pick(_desk(desk), payload.get("key"), lots, payload.get("confirm"), payload.get("pin"),
                         payload.get("name"))
    return {**r, "page": await O.page_picks()}


@router.post("/desk/{desk}/remove-pick")
async def options_desk_remove_pick(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """{"key": "acct|mkt"}: only a strategy added from the page, and only with no position of it open."""
    from app.services import delta_options_live as O
    r = await O.remove_pick(_desk(desk), payload.get("key"))
    return {**r, "page": await O.page_picks()}
