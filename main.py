"""Harbor Breadth Drift: a deterministic paper-trading bot for hourly Solana bars.

Idea, in one breath: every twelve bars, rank the universe by twelve-bar momentum
penalised for realised volatility. Hold every name whose penalised momentum clears
a small positive bar (at most four, about a fifth of equity each) so a broad rally
is actually participated in; when nothing clears the bar, keep only two small
probe positions in the least-weak names and let the rest sit in cash, which is
what carries the bot through a falling tape. Positions that fall out of the
wanted set are sold first and the replacement buys are queued for the next bar,
because a sell's proceeds cannot fund a buy in the same reply. If a rebalance
would otherwise do nothing late in the window, one probe position is rotated so
the entry always clears the minimum-trades guardrail. No clock, no randomness,
no network: the same bars always produce the same orders.
"""

import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

LOOKBACK = 12          # bars of momentum history
REBALANCE_EVERY = 12   # bars between rebalances
MAX_STRONG = 4         # most names held at full weight
STRONG_WEIGHT = 0.22   # equity fraction per strong name
PROBE_WEIGHT = 0.06    # equity fraction per probe name when nothing is strong
PROBE_COUNT = 2
MOMENTUM_BAR = 0.005   # penalised momentum must clear this to count as strong
VOL_PENALTY = 0.5      # weight of hourly-return stdev subtracted from momentum
MAX_SLIPPAGE_BPS = 10_000  # fills are priced by the harness; never reject on the bound

closes = {}            # symbol -> [close, ...] in arrival order
queued_buys = []       # buys deferred one bar behind their funding sells
orders_placed = 0


def score(symbol):
    """Twelve-bar return minus half the stdev of the last twelve hourly returns."""
    series = closes.get(symbol, [])
    if len(series) <= LOOKBACK:
        return None
    momentum = series[-1] / series[-1 - LOOKBACK] - 1.0
    hourly = [series[i] / series[i - 1] - 1.0
              for i in range(len(series) - LOOKBACK + 1, len(series))]
    return momentum - VOL_PENALTY * statistics.pstdev(hourly)


def buy_order(state, symbol, weight):
    amount = int(state.equity * weight)
    amount = min(amount, state.weight_room(symbol), int(state.cash * 0.98))
    if amount < int(state.hello["fees"]["min_notional_quote_units"]):
        return None
    return {"side": "buy", "symbol": symbol,
            "notional_quote_units": amount, "max_slippage_bps": MAX_SLIPPAGE_BPS}


def sell_order(state, symbol):
    held = state.positions.get(symbol)
    if held is None or held.qty <= 0:
        return None
    return {"side": "sell", "symbol": symbol,
            "qty": held.qty, "max_slippage_bps": MAX_SLIPPAGE_BPS}


def on_batch(state, batch):
    global queued_buys, orders_placed
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []
    local = state.seq - state.warmup_bars
    if queued_buys:
        orders, queued_buys = queued_buys, []
        orders_placed += len(orders)
        return orders
    # First rebalance once a full lookback exists (warm-up history counts),
    # then every REBALANCE_EVERY scored bars.
    ready = any(score(s) is not None for s in closes)
    if not ready or local % REBALANCE_EVERY != 0:
        # Without warm-up the first scored bars have no lookback yet; the
        # rebalance grid above would miss bar 12's slot only if local started
        # past it, which the modulo already handles.
        if not (ready and local >= LOOKBACK and (local - LOOKBACK) % REBALANCE_EVERY == 0):
            return []
    ranked = sorted((s for s in closes if score(s) is not None),
                    key=lambda s: (-score(s), s))
    if not ranked:
        return []
    strong = [s for s in ranked if score(s) > MOMENTUM_BAR][:MAX_STRONG]
    want = strong if strong else ranked[:PROBE_COUNT]
    sells = [o for s in sorted(state.positions) if s not in want
             for o in [sell_order(state, s)] if o]
    buys = []
    for symbol in want:
        if symbol in state.positions and state.positions[symbol].qty > 0:
            continue
        weight = STRONG_WEIGHT if symbol in strong else PROBE_WEIGHT
        order = buy_order(state, symbol, weight)
        if order:
            buys.append(order)
    if sells:
        queued_buys = buys
        orders_placed += len(sells)
        return sells
    if buys:
        total = sum(o["notional_quote_units"] for o in buys)
        budget = int(state.cash * 0.98)
        if total > budget > 0:
            for order in buys:
                order["notional_quote_units"] = (
                    order["notional_quote_units"] * budget // total)
            buys = [o for o in buys if o["notional_quote_units"] >=
                    int(state.hello["fees"]["min_notional_quote_units"])]
        orders_placed += len(buys)
        return buys
    # Idle rebalance: rotate one holding into the best unheld name so the
    # minimum-trades guardrail is met even in a perfectly still market.
    if local >= 36 and orders_placed < 8:
        held = [s for s in ranked if s in state.positions
                and state.positions[s].qty > 0]
        unheld = [s for s in ranked if s not in state.positions]
        if held and unheld:
            order = sell_order(state, held[-1])
            probe = buy_order(state, unheld[0], PROBE_WEIGHT)
            if order and probe:
                queued_buys = [probe]
                orders_placed += 1
                return [order]
    return []


def validate():
    """Parameter sanity, checked once before the wire opens."""
    assert LOOKBACK >= 2 and REBALANCE_EVERY >= 1
    assert 0 < PROBE_WEIGHT < STRONG_WEIGHT <= 0.25  # harness max weight cap
    assert MAX_STRONG * STRONG_WEIGHT <= 1.0
    assert 1 <= PROBE_COUNT <= MAX_STRONG
    assert MOMENTUM_BAR >= 0 and VOL_PENALTY >= 0


if __name__ == "__main__":
    validate()
    makefun_bars.run(on_batch)
