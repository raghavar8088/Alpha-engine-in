"""F&O Positions — user-initiated paper trading desk for index/stock options
and futures. See app.services.fno_positions for the capital-pool/fill/exit
logic; this router is a thin HTTP layer over it, following the same shape as
manual_positions.py.

  GET    /api/fno-positions/underlyings           index/stock underlyings with F&O
  GET    /api/fno-positions/options/expiries       expiry list for an underlying
  GET    /api/fno-positions/options/chain          live option chain (strikes/CE/PE)
  GET    /api/fno-positions/futures/expiries       futures expiry list for an underlying
  GET    /api/fno-positions/top-movers             today's top gaining CE/PE across indices
  GET    /api/fno-positions/margin                 live margin/leverage estimate
  POST   /api/fno-positions/orders                 place a BUY/SELL option or future order
  GET    /api/fno-positions/orders                 order book (pending/filled)
  GET    /api/fno-positions/positions              open+closed positions, with summary
  POST   /api/fno-positions/positions/{id}/exit    exit (fully or partially, in lots)
  POST   /api/fno-positions/reset                  wipe all positions/orders, reset capital
"""

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.api.routes.broker import _get_dhan_client
from app.services.behind import Behind
from app.core.db import fno_orders_collection, fno_positions_collection
from app.services.fno_positions import (
    OrderError,
    create_account,
    delete_account,
    edit_account,
    estimate_basket_margin,
    estimate_margin,
    execute_basket,
    exit_position,
    future_expiries,
    list_accounts,
    max_lots,
    option_chain,
    option_expiries,
    place_order,
    reopen_all_at_the_money,
    reopen_at_the_money,
    reset_account,
    summary,
    sync_positions,
    top_movers,
    underlyings,
)

router = APIRouter(prefix="/api/fno-positions", tags=["fno-positions"])

REFRESH_THROTTLE_SECONDS = 20
_last_refresh = 0.0
_marks = Behind("fno_positions")      # the prices of the open positions, read behind a `ready=1` answer


class PlaceFnoOrderRequest(BaseModel):
    account_id: str
    instrument_kind: str  # OPTION / FUTURE
    symbol: str
    expiry: str
    transaction_type: str  # BUY / SELL
    lots: int
    order_type: str  # MARKET / LIMIT
    product_type: str  # INTRADAY / MARGIN
    strike: float | None = None
    option_type: str | None = None  # CE / PE
    limit_price: float = 0.0


class ExitPositionRequest(BaseModel):
    account_id: str
    lots: int | None = None  # None = exit the full remaining quantity


class CreateAccountRequest(BaseModel):
    name: str
    initial_capital: float | None = None


class EditAccountRequest(BaseModel):
    name: str | None = None
    initial_capital: float | None = None
    roi_start_date: str | None = None      # YYYY-MM-DD; the per-day averages start here


class ResetAccountRequest(BaseModel):
    account_id: str


class BasketLegRequest(BaseModel):
    instrument_kind: str = "OPTION"  # OPTION / FUTURE
    symbol: str
    expiry: str
    transaction_type: str  # BUY / SELL
    lots: int
    strike: float | None = None
    option_type: str | None = None  # CE / PE


class BasketRequest(BaseModel):
    account_id: str
    product_type: str = "MARGIN"
    legs: list[BasketLegRequest]


def _serialize(doc: dict, ts_fields: tuple[str, ...]) -> dict:
    doc.pop("_id", None)
    for key in ts_fields:
        if doc.get(key) is not None:
            doc[key] = doc[key].isoformat()
    return doc


async def _optional_dhan(user_id: str):
    """Dhan if it is connected, else None — quotes, chains and expiries all fall back to
    Angel One, and the auto-roll scheduler runs with None routinely, so its HTTP twin
    must behave identically rather than 400ing where the scheduler would have proceeded."""
    try:
        return await _get_dhan_client(user_id)
    except HTTPException:
        return None


async def _dhan(current_user: dict):
    try:
        return await _get_dhan_client(str(current_user["_id"]))
    except HTTPException:
        raise HTTPException(
            status_code=400,
            detail="Dhan account not connected — the F&O Positions module needs a live broker "
            "connection for real option chains, futures prices, and margin figures.",
        )


@router.get("/accounts")
async def accounts(_current_user: dict = Depends(get_current_user)):
    return {"accounts": [{**a, "created_at": a["created_at"].isoformat()} for a in await list_accounts()]}


@router.post("/accounts")
async def new_account(payload: CreateAccountRequest, _current_user: dict = Depends(get_current_user)):
    try:
        account = await create_account(payload.name, payload.initial_capital)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)
    account["created_at"] = account["created_at"].isoformat()
    return account


@router.patch("/accounts/{account_id}")
async def update_account(account_id: str, payload: EditAccountRequest, _current_user: dict = Depends(get_current_user)):
    try:
        account = await edit_account(account_id, name=payload.name,
                                     initial_capital=payload.initial_capital,
                                     roi_start_date=payload.roi_start_date)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)
    if account.get("created_at") is not None and not isinstance(account["created_at"], str):
        account["created_at"] = account["created_at"].isoformat()
    return account


@router.get("/accounts/{account_id}/performance")
async def account_performance(account_id: str,
                              start: str | None = Query(
                                  None,
                                  description="YYYY-MM-DD; defaults to the account's "
                                              "stored start date"),
                              _current_user: dict = Depends(get_current_user)):
    """Profit since a chosen day, and what it averages per day.

    `start` is a query so the page can preview a date before committing it — dragging the
    calendar should not require saving the account first.
    """
    from app.services.fno_positions import performance
    try:
        return await performance(account_id, start)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.delete("/accounts/{account_id}")
async def delete_account_endpoint(account_id: str,
                                  _u: dict = Depends(get_current_user)):
    """Delete a paper account. Refuses while it still holds open positions."""
    try:
        return await delete_account(account_id)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.get("/underlyings")
async def list_underlyings(_current_user: dict = Depends(get_current_user)):
    return {"underlyings": await underlyings()}


@router.get("/options/expiries")
async def options_expiries(symbol: str, current_user: dict = Depends(get_current_user)):
    # Chain + expiries now come from Angel One / the instrument master, so no Dhan needed.
    try:
        return {"symbol": symbol.upper(), "expiries": await option_expiries(None, symbol)}
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.get("/options/chain")
async def options_chain(symbol: str, expiry: str = Query(description="YYYY-MM-DD"), current_user: dict = Depends(get_current_user)):
    try:
        return await option_chain(None, symbol, expiry)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.get("/futures/expiries")
async def futures_expiries(symbol: str, _current_user: dict = Depends(get_current_user)):
    return {"symbol": symbol.upper(), "expiries": await future_expiries(symbol)}


@router.get("/top-movers")
async def top_movers_route(limit: int = Query(10, ge=1, le=25), current_user: dict = Depends(get_current_user)):
    dhan = await _dhan(current_user)
    return await top_movers(dhan, limit)


@router.get("/margin")
async def margin_estimate(
    security_id: str, exchange_segment: str, transaction_type: str, quantity: int,
    product_type: str, price: float, current_user: dict = Depends(get_current_user),
):
    dhan = await _dhan(current_user)
    return await estimate_margin(dhan, security_id, exchange_segment, transaction_type, quantity, product_type, price)


@router.post("/orders")
async def create_order(payload: PlaceFnoOrderRequest, current_user: dict = Depends(get_current_user)):
    dhan = await _dhan(current_user)
    try:
        result = await place_order(
            dhan, account_id=payload.account_id, instrument_kind=payload.instrument_kind.upper(), symbol=payload.symbol,
            expiry=payload.expiry, transaction_type=payload.transaction_type.upper(), lots=payload.lots,
            order_type=payload.order_type.upper(), product_type=payload.product_type.upper(), strike=payload.strike,
            option_type=payload.option_type.upper() if payload.option_type else None, limit_price=payload.limit_price,
        )
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)
    if "position" in result:
        result["position"] = _serialize(result["position"], ("opened_at", "updated_at", "closed_at"))
    return _serialize(result, ("placed_at", "updated_at", "filled_at"))


def _basket_legs(payload: "BasketRequest") -> list[dict]:
    return [
        {"instrument_kind": leg.instrument_kind.upper(), "symbol": leg.symbol, "expiry": leg.expiry,
         "transaction_type": leg.transaction_type.upper(), "lots": leg.lots, "strike": leg.strike,
         "option_type": leg.option_type.upper() if leg.option_type else None}
        for leg in payload.legs
    ]


@router.post("/basket/margin")
async def basket_margin(payload: BasketRequest, current_user: dict = Depends(get_current_user)):
    """Preview the COMBINED hedge-aware margin (and net premium) for a multi-leg basket
    before placing it — the number a Groww-style order pad shows."""
    dhan = await _dhan(current_user)
    try:
        return await estimate_basket_margin(dhan, payload.account_id, _basket_legs(payload), payload.product_type.upper())
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.post("/basket/max-lots")
async def basket_max_lots(payload: BasketRequest,
                          current_user: dict = Depends(get_current_user)):
    """The largest equal lot count this account can carry across the given legs."""
    dhan = await _dhan(current_user)
    try:
        return await max_lots(dhan, payload.account_id, _basket_legs(payload))
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.post("/basket/execute")
async def basket_execute(payload: BasketRequest, current_user: dict = Depends(get_current_user)):
    """Place every leg of the basket at once, gated on the combined netted margin
    (all-or-nothing: if any leg can't be priced, none are placed)."""
    dhan = await _dhan(current_user)
    try:
        result = await execute_basket(dhan, payload.account_id, _basket_legs(payload), payload.product_type.upper())
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)
    result["positions"] = [_serialize(p, ("opened_at", "updated_at", "closed_at")) for p in result["positions"]]
    return result


@router.get("/orders")
async def list_orders(
    account_id: str = Query(...),
    status: str | None = Query(None, description="PENDING | FILLED"),
    limit: int = Query(100, ge=1, le=500),
    current_user: dict = Depends(get_current_user),
):
    query: dict = {"account_id": account_id}
    if status:
        query["status"] = status.upper()
    cursor = fno_orders_collection.find(query).sort("placed_at", -1).limit(limit)
    orders = [_serialize(d, ("placed_at", "updated_at", "filled_at")) async for d in cursor]
    return {"orders": orders}


@router.get("/positions")
async def list_positions(
    account_id: str = Query(...),
    status: str | None = Query(None, description="OPEN | CLOSED"),
    limit: int = Query(200, ge=1, le=500),
    ready: bool = Query(False, description="answer at once with the last prices and read the new ones behind it"),
    current_user: dict = Depends(get_current_user),
):
    global _last_refresh
    if ready and not _marks.running and time.monotonic() - _last_refresh > REFRESH_THROTTLE_SECONDS:
        _last_refresh = time.monotonic()

        async def read_marks() -> None:
            await sync_positions(await _dhan(current_user))

        _marks.start(read_marks)
    elif not ready and time.monotonic() - _last_refresh > REFRESH_THROTTLE_SECONDS:
        _last_refresh = time.monotonic()
        try:
            dhan = await _dhan(current_user)
            await sync_positions(dhan)
        except HTTPException:
            pass  # no broker connected yet — serve whatever's stored, honestly stale

    refreshing = _marks.running     # before the read: a refresh that ends during it is asked for once more
    query: dict = {"account_id": account_id}
    if status:
        query["status"] = status.upper()
    cursor = fno_positions_collection.find(query).sort("opened_at", -1).limit(limit)
    positions = [_serialize(d, ("opened_at", "updated_at", "closed_at")) async for d in cursor]
    try:
        acct_summary = await summary(account_id)
    except OrderError as exc:
        raise HTTPException(status_code=404, detail=exc.detail)
    if not ready:
        return {"positions": positions, "summary": acct_summary}
    marks_at = _marks.done_at.isoformat() if _marks.done_at else max(
        (p["updated_at"] for p in positions if p.get("status") == "OPEN" and p.get("updated_at")), default=None)
    return {"positions": positions, "summary": acct_summary, "refreshing": refreshing, "marks_at": marks_at}


@router.post("/positions/{position_id}/exit")
async def exit(position_id: str, payload: ExitPositionRequest, current_user: dict = Depends(get_current_user)):
    dhan = await _dhan(current_user)
    try:
        result = await exit_position(dhan, payload.account_id, position_id, payload.lots)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)
    result["position"] = _serialize(result["position"], ("opened_at", "updated_at", "closed_at"))
    return _serialize(result, ("placed_at", "updated_at", "filled_at"))


class ReopenAtmRequest(BaseModel):
    """Which legs to roll. Omit `position_ids` (or send null) to roll the whole book."""
    position_ids: list[str] | None = None


@router.post("/positions/reopen-atm-all")
async def reopen_atm_all_endpoint(account_id: str,
                                  payload: ReopenAtmRequest | None = None,
                                  current_user: dict = Depends(get_current_user)):
    """Roll open option legs to their at-the-money strike — all of them, or a selection."""
    dhan = await _dhan(current_user)
    try:
        return await reopen_all_at_the_money(
            dhan, account_id, payload.position_ids if payload else None)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.post("/positions/{position_id}/reopen-atm")
async def reopen_atm_endpoint(position_id: str, account_id: str,
                              current_user: dict = Depends(get_current_user)):
    """Close this position and re-open the same contract at today's ATM strike."""
    dhan = await _dhan(current_user)
    try:
        return await reopen_at_the_money(dhan, account_id, position_id)
    except OrderError as exc:
        raise HTTPException(status_code=422, detail=exc.detail)


@router.post("/reset")
async def reset(payload: ResetAccountRequest, _current_user: dict = Depends(get_current_user)):
    try:
        return await reset_account(payload.account_id)
    except OrderError as exc:
        raise HTTPException(status_code=404, detail=exc.detail)


# --------------------------------------------------------------------------------
# Auto-roll — the daily 3 PM ATM short-straddle roll on one named paper account.
# See app.services.fno_auto_roll. Read-only status/preview plus a manual trigger, so
# the roll can be rehearsed and verified without waiting for the scheduler slot.
# --------------------------------------------------------------------------------


@router.get("/auto-roll/status")
async def auto_roll_status(_current_user: dict = Depends(get_current_user)):
    from app.services.fno_auto_roll import status as roll_status

    return await roll_status()


@router.get("/auto-roll/preview")
async def auto_roll_preview(current_user: dict = Depends(get_current_user)):
    """Exactly what the next roll would close and open, without touching anything."""
    from app.services.fno_auto_roll import preview

    dhan = await _optional_dhan(str(current_user["_id"]))
    return await preview(dhan)


@router.post("/auto-roll/run")
async def auto_roll_run(current_user: dict = Depends(get_current_user)):
    """Run the roll NOW. Same code path the 15:00 scheduler uses, so a manual run is a
    real rehearsal rather than a separate implementation that could drift from it."""
    from app.services.fno_auto_roll import run_roll

    dhan = await _optional_dhan(str(current_user["_id"]))
    result = await run_roll(dhan, trigger="manual")
    return _serialize(result, ("started_at", "finished_at"))


# --- Stock-universe ATM straddle roll (sibling of the NIFTY auto-roll above) ---------
@router.get("/stock-roll/status")
async def stock_roll_status(_current_user: dict = Depends(get_current_user)):
    from app.services.fno_stock_roll import status as sr_status

    return await sr_status()


@router.get("/stock-roll/preview")
async def stock_roll_preview(_current_user: dict = Depends(get_current_user)):
    from app.services.fno_stock_roll import preview

    return await preview()


@router.post("/stock-roll/run")
async def stock_roll_run(
    force: bool = Query(False, description="bypass the trading-day / window / once-a-day guards"),
    _current_user: dict = Depends(get_current_user),
):
    from app.services.fno_stock_roll import roll

    return await roll(force=force, trigger="manual")


# --- Morning-momentum option buying (09:20 / 09:30 / 10:00 checkpoints) --------------
@router.get("/momentum/status")
async def momentum_status(_current_user: dict = Depends(get_current_user)):
    from app.services.morning_momentum import status as mm_status

    return await mm_status()


@router.get("/momentum/preview")
async def momentum_preview(_current_user: dict = Depends(get_current_user)):
    from app.services.morning_momentum import preview as mm_preview

    return await mm_preview()


@router.post("/momentum/run")
async def momentum_run(
    checkpoint: str | None = Query(None, description="force a specific checkpoint, e.g. 09:20"),
    _current_user: dict = Depends(get_current_user),
):
    from app.services.morning_momentum import run_cycle as mm_run

    return await mm_run(force_checkpoint=checkpoint)
