"""Entry Score & Exit Watch engine (session VWAP, RVOL pace, 3-check entry formula).

ENTER = Location (at a floor / breaking neckline)
      + Crowd    (RVOL pace >= 1.5x)
      + Winner   (price above VWAP and latest 5m candle green)
      + R:R gate (>= 2.0x)

Rules baked in:
  * Before 9:45 AM ET the verdict is always "Opening window - wait".
  * When the market is closed, Crowd/Winner are not scored (no stale data shown as live).
"""

from __future__ import annotations

from datetime import datetime, time as dtime
from typing import Any, Iterable

try:
    from zoneinfo import ZoneInfo

    _ET = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover - zoneinfo always present on py>=3.9
    _ET = None

_OPEN = dtime(9, 30)
_CONFIRM = dtime(9, 45)
_CLOSE = dtime(16, 0)

# Typical U-shaped cumulative share of a full day's volume by minutes since 9:30 ET.
_VOLUME_CURVE: tuple[tuple[int, float], ...] = (
    (0, 0.0),
    (15, 0.08),
    (30, 0.13),
    (60, 0.22),
    (90, 0.30),
    (150, 0.42),
    (210, 0.52),
    (270, 0.62),
    (330, 0.75),
    (360, 0.85),
    (390, 1.0),
)

LOCATION_BAND = 0.035  # within 3.5% above a floor counts as "at the floor"
CROWD_SURGE = 1.5
CROWD_NORMAL = 0.8
RR_MIN = 2.0


def _to_et(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or _ET is None:
        return dt
    return dt.astimezone(_ET)


def expected_volume_fraction(minutes_since_open: float) -> float:
    """Share of a normal day's volume expected to have traded by this point of the session."""
    m = max(0.0, min(390.0, float(minutes_since_open)))
    for (m0, f0), (m1, f1) in zip(_VOLUME_CURVE, _VOLUME_CURVE[1:]):
        if m <= m1:
            return f0 + (f1 - f0) * ((m - m0) / max(m1 - m0, 1))
    return 1.0


def compute_session_vwap(bars: Iterable[Any]) -> list[dict[str, Any]]:
    """Per-day session VWAP (resets each trading day). Returns [{t, vwap, date}] aligned to regular-hours bars."""
    out: list[dict[str, Any]] = []
    cur_date = None
    cum_pv = 0.0
    cum_v = 0.0
    for b in bars:
        et = _to_et(getattr(b, "timestamp", ""))
        if et is None:
            continue
        if not (_OPEN <= et.time() < _CLOSE):
            continue
        d = et.date()
        if d != cur_date:
            cur_date, cum_pv, cum_v = d, 0.0, 0.0
        vol = max(float(b.volume), 0.0)
        typical = (float(b.high) + float(b.low) + float(b.close)) / 3.0
        cum_pv += typical * vol
        cum_v += vol
        if cum_v <= 0:
            continue
        out.append({"t": str(b.timestamp)[:16], "vwap": round(cum_pv / cum_v, 4), "date": d.isoformat()})
    return out


def _check(cid: str, name: str, icon: str, status: str, label: str, tip: str) -> dict[str, Any]:
    mark = {"PASS": "✅", "WAIT": "⏳", "FAIL": "❌"}.get(status, "⏳")
    return {"id": cid, "name": name, "icon": icon, "status": status, "mark": mark, "label": label, "tip": tip}


class EntryExitSignalEngine:
    """Computes VWAP, RVOL pace, the 3-check Entry Score, and Exit Watch signals."""

    def evaluate(
        self,
        *,
        live_price: float,
        intraday_bars: tuple[Any, ...] | list[Any],
        rvol_info: dict[str, Any] | None,
        support_levels: tuple[Any, ...] | list[Any],
        active_neckline: dict[str, Any] | None,
        risk_reward_box: dict[str, Any] | None,
        now_et: datetime | None = None,
    ) -> dict[str, Any]:
        price = float(live_price or 0.0)
        rvol_info = rvol_info or {}
        if now_et is None:
            now_et = datetime.now(_ET) if _ET else datetime.now()
        elif now_et.tzinfo is not None and _ET is not None:
            now_et = now_et.astimezone(_ET)

        vwap_points = compute_session_vwap(intraday_bars)
        today_iso = now_et.date().isoformat()
        today_session = [p for p in vwap_points if p["date"] == today_iso]

        # Session state
        is_weekday = now_et.weekday() < 5
        t_now = now_et.time()
        if not is_weekday or not (_OPEN <= t_now < _CLOSE) or not today_session:
            session = "CLOSED"
        elif t_now < _CONFIRM:
            session = "OPENING"
        else:
            session = "OPEN"

        # Today's regular-session bars
        today_bars = []
        for b in intraday_bars:
            et = _to_et(getattr(b, "timestamp", ""))
            if et and et.date().isoformat() == today_iso and _OPEN <= et.time() < _CLOSE:
                today_bars.append(b)

        vwap_now = today_session[-1]["vwap"] if today_session else None
        last_vwap_any = vwap_points[-1]["vwap"] if vwap_points else None

        # RVOL pace (prefer consolidated today volume when fundamentals match today_iso, since 5m feeds can be a venue subset)
        avg_vol = float(rvol_info.get("avg_vol_30d") or rvol_info.get("avg_vol_20d") or 0.0)
        rvol_pace = None
        vol_so_far = sum(max(float(b.volume), 0.0) for b in today_bars)
        if str(rvol_info.get("market_date", ""))[:10] == today_iso:
            vol_so_far = max(vol_so_far, float(rvol_info.get("fund_today_vol") or 0.0))
        if session in ("OPEN", "OPENING") and avg_vol > 0:
            mins = (now_et.hour * 60 + now_et.minute) - (9 * 60 + 30)
            frac = expected_volume_fraction(mins)
            if frac > 0:
                rvol_pace = round(vol_so_far / (avg_vol * frac), 2)

        last_bar = today_bars[-1] if today_bars else None
        last_green = bool(last_bar and float(last_bar.close) >= float(last_bar.open))

        # 1. Location
        floors = sorted(
            [s for s in support_levels if 0 < float(getattr(s, "price", 0.0)) <= price],
            key=lambda s: -float(s.price),
        )
        nk_price = float((active_neckline or {}).get("price", 0.0) or 0.0)
        loc_check = None
        for s in floors:
            gap = (price - float(s.price)) / float(s.price)
            if gap <= LOCATION_BAND:
                loc_check = _check(
                    "location", "Location", "📍", "PASS",
                    f"At {s.tier} ${float(s.price):.2f} (+{gap * 100:.1f}%)",
                    f"Price is within {LOCATION_BAND * 100:.1f}% above the {s.tier} floor - the right place to look for buyers.",
                )
                break
        if loc_check is None and nk_price > 0 and nk_price <= price <= nk_price * (1 + LOCATION_BAND):
            loc_check = _check(
                "location", "Location", "📍", "PASS",
                f"Breaking neckline ${nk_price:.2f}",
                "Price just crossed above the Gold Neckline - breakout location.",
            )
        if loc_check is None:
            if floors:
                s = floors[0]
                gap = (price - float(s.price)) / float(s.price)
                lbl = f"Mid-air: +{gap * 100:.1f}% above {s.tier} ${float(s.price):.2f}"
            else:
                lbl = "Below all floors"
            loc_check = _check(
                "location", "Location", "📍", "FAIL", lbl,
                "Not at a floor and not breaking the neckline - buying here is 'mid-air' with a wide stop.",
            )

        # 2. Crowd (RVOL pace)
        if session == "CLOSED":
            crowd = _check("crowd", "Crowd", "👥", "WAIT", "Market closed",
                           "RVOL pace is only measured during regular hours (9:30 AM - 4:00 PM ET).")
        elif session == "OPENING":
            pace_txt = f"pace {rvol_pace:.2f}x" if rvol_pace is not None else "pace n/a"
            crowd = _check("crowd", "Crowd", "👥", "WAIT", f"Opening ({pace_txt})",
                           "First 15 minutes are too noisy to judge the crowd - wait for 9:45 AM ET.")
        elif rvol_pace is None:
            crowd = _check("crowd", "Crowd", "👥", "WAIT", "Pace n/a", "Average volume unavailable.")
        elif rvol_pace >= CROWD_SURGE:
            crowd = _check("crowd", "Crowd", "👥", "PASS", f"RVOL pace {rvol_pace:.2f}x",
                           "On pace for 1.5x+ normal volume - big money is active today.")
        elif rvol_pace >= CROWD_NORMAL:
            crowd = _check("crowd", "Crowd", "👥", "WAIT", f"RVOL pace {rvol_pace:.2f}x",
                           "Normal crowd - not yet the 1.5x surge that confirms big money.")
        else:
            crowd = _check("crowd", "Crowd", "👥", "FAIL", f"RVOL pace {rvol_pace:.2f}x (quiet)",
                           "Quiet day - big money is not defending or chasing here yet.")

        # 3. Winner (VWAP + candle)
        if session == "CLOSED":
            winner = _check("winner", "Winner", "🏆", "WAIT", "Market closed",
                            "VWAP resets every morning - checked live after 9:45 AM ET.")
        elif vwap_now is None:
            winner = _check("winner", "Winner", "🏆", "WAIT", "VWAP n/a", "No regular-session bars yet.")
        else:
            above = price > vwap_now
            side = "above" if above else "below"
            candle = "green" if last_green else "red"
            lbl = f"{side} VWAP ${vwap_now:.2f} · {candle} candle"
            if session == "OPENING":
                winner = _check("winner", "Winner", "🏆", "WAIT", lbl,
                                "Opening 15 minutes - VWAP side can flip quickly; wait for 9:45 AM ET.")
            elif above and last_green:
                winner = _check("winner", "Winner", "🏆", "PASS", lbl,
                                "Price above today's average cost with a green candle - buyers are winning.")
            elif not above:
                winner = _check("winner", "Winner", "🏆", "FAIL", lbl,
                                "Price below today's average cost - most of today's buyers are losing; sellers in control.")
            else:
                winner = _check("winner", "Winner", "🏆", "WAIT", lbl,
                                "Above VWAP but the latest candle is red - wait for buyers to reassert.")

        # R:R gate (respects full R:R eligibility gate as well as >= 2.0x ratio)
        rr_box = risk_reward_box or {}
        rr = float(rr_box.get("rr_ratio", 0.0) or 0.0)
        rr_eligible = bool(rr_box.get("eligible", True))
        rr_reasons = list(rr_box.get("ineligible_reasons") or ())
        rr_ok = rr_eligible and rr >= RR_MIN
        if not rr_eligible:
            rr_tip = "Not eligible for Risk/Reward (box hidden): " + ("; ".join(rr_reasons) if rr_reasons else "fails eligibility gate.")
            rr_check = _check("rr", "R:R", "🚫", "FAIL", f"Not Eligible ({rr:.2f}x)", rr_tip)
        else:
            rr_check = _check(
                "rr", "R:R", "🎯", "PASS" if rr_ok else "FAIL", f"{rr:.2f}x",
                f"Reward / Risk must be at least {RR_MIN:.1f}x (make $2 for every $1 risked).",
            )

        checks = [loc_check, crowd, winner]
        score = sum(1 for c in checks if c["status"] == "PASS")

        if not rr_eligible:
            verdict, vstatus = "🚫 NOT ELIGIBLE FOR R:R · SKIP", "FAIL"
        elif session == "CLOSED":
            verdict, vstatus = f"⏳ MARKET CLOSED · {score}/3 scored", "WAIT"
        elif session == "OPENING":
            verdict, vstatus = "⏳ OPENING WINDOW · WAIT FOR 9:45", "WAIT"
        elif score == 3 and rr_ok:
            verdict, vstatus = "✅ 3/3 ENTER", "PASS"
        elif score == 3:
            verdict, vstatus = "🟡 3/3 BUT R:R < 2 · WAIT", "WAIT"
        elif score == 2:
            verdict, vstatus = "🟡 2/3 WAIT", "WAIT"
        else:
            verdict, vstatus = f"🛑 {score}/3 NO TRADE", "FAIL"

        # Exit Watch
        exits: list[dict[str, Any]] = []
        target = float((risk_reward_box or {}).get("target", 0.0) or 0.0)
        stop = float((risk_reward_box or {}).get("stop", 0.0) or 0.0)
        if target > 0 and price > 0:
            if price >= target:
                exits.append({"id": "target", "icon": "🎯", "status": "ALERT",
                              "label": f"Target ${target:.2f} hit · take profit",
                              "tip": "Price reached the target - sell some or all to lock in gains."})
            else:
                exits.append({"id": "target", "icon": "🎯", "status": "OK",
                              "label": f"Target ${target:.2f} ({(target - price) / price * 100:.1f}% away)",
                              "tip": "Take-profit level (Gold Neckline / nearest resistance)."})
        daily_sell_surge = rvol_info.get("direction") == "SELL" and float(rvol_info.get("rvol", 0.0)) >= CROWD_SURGE
        heavy_now = rvol_pace is not None and rvol_pace >= CROWD_SURGE
        if stop > 0 and price > 0:
            if price < stop:
                if (heavy_now and not last_green) or daily_sell_surge:
                    exits.append({"id": "stop", "icon": "🛑", "status": "ALERT",
                                  "label": f"Floor ${stop:.2f} broken on heavy selling · exit",
                                  "tip": "Below the stop with 1.5x+ red volume - real breakdown, not a shakeout."})
                else:
                    exits.append({"id": "stop", "icon": "🛑", "status": "WARN",
                                  "label": f"Below stop ${stop:.2f} on light volume",
                                  "tip": "Light-volume dip below the floor can be a shakeout - watch for a close back above."})
            else:
                exits.append({"id": "stop", "icon": "🛑", "status": "OK",
                              "label": f"Stop ${stop:.2f} OK ({(price - stop) / price * 100:.1f}% below)",
                              "tip": "Exit if the day closes below this level on heavy red volume."})
        if session in ("OPEN", "OPENING") and vwap_now is not None and price < vwap_now and not last_green and heavy_now:
            exits.append({"id": "sellers", "icon": "⚠️", "status": "ALERT",
                          "label": "Sellers in control (below VWAP · heavy red)",
                          "tip": "Red candle + 1.5x+ pace + below VWAP - trim or tighten the stop."})
        elif session == "CLOSED" and daily_sell_surge:
            exits.append({"id": "sellers", "icon": "⚠️", "status": "WARN",
                          "label": "Last session: SELL SURGE",
                          "tip": "Previous session closed red on 1.5x+ volume - watch the open carefully."})
        else:
            exits.append({"id": "sellers", "icon": "⚠️", "status": "OK", "label": "Sellers: none",
                          "tip": "No heavy-volume selling below VWAP right now."})

        return {
            "session_state": session,
            "as_of_et": now_et.strftime("%Y-%m-%d %H:%M ET"),
            "vwap": vwap_now,
            "last_session_vwap": last_vwap_any,
            "vwap_points": [{"t": p["t"], "vwap": p["vwap"]} for p in vwap_points],
            "rvol_pace": rvol_pace,
            "volume_so_far": vol_so_far,
            "checks": checks,
            "rr_check": rr_check,
            "score": score,
            "verdict": verdict,
            "verdict_status": vstatus,
            "exit_watch": exits,
        }


def rvol_direction_fields(rvol: float, last_open: float, last_close: float) -> dict[str, str]:
    """Direction-aware RVOL labels: BUY SURGE / SELL SURGE / NORMAL / QUIET."""
    direction = "BUY" if last_close >= last_open else "SELL"
    if rvol >= CROWD_SURGE:
        if direction == "BUY":
            return {"direction": direction, "status": "BUY SURGE", "emoji": "🟢", "label": "BUY SURGE (Big Money Buying)"}
        return {"direction": direction, "status": "SELL SURGE", "emoji": "🔴", "label": "SELL SURGE (Big Money Selling)"}
    if rvol >= CROWD_NORMAL:
        return {"direction": direction, "status": "NORMAL", "emoji": "⚪", "label": "NORMAL"}
    return {"direction": direction, "status": "QUIET", "emoji": "🟡", "label": "QUIET (Thin Vol)"}
