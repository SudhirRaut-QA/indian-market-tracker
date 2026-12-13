"""
Indian Market Tracker - CLI Entry Point
=========================================

Usage:
  python -m tracker --now              # Run once with defaults
  python -m tracker --now --full       # Run with ALL data
  python -m tracker --now --preopen    # Pre-open only
  python -m tracker --schedule         # Start scheduler (8 daily slots)
  python -m tracker --now --no-telegram --no-excel  # Data only (print)
  python -m tracker --setup            # Verify setup
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

from . import config
from .nse_scraper import MarketScraper
from .delta_engine import DeltaEngine
from .telegram_bot import (
    TelegramBot, format_fii_dii_msg, format_sector_msg,
    format_options_msg, format_commodities_msg, format_corporate_msg,
    format_preopen_msg, format_delta_alert, format_bulk_deals_msg,
    identify_watchlist, format_watchlist_msg, format_expert_opinion,
    format_weekly_toppers, format_categorized_signals_msg,
    format_corporate_dividends_table_msg, format_phase2_predictive_msg,
    format_phase3_global_msg, format_phase4_ml_msg,
    format_weekend_global_msg,
)
from .signal_detector import SignalDetector
from .excel_manager import ExcelManager
from .trading_engine import generate_intraday_setups, format_trading_msg
from .trade_tracker import (
    save_recommendations, review_day, update_algo_params,
    format_review_msg, format_trend_report, format_algo_insight_msg,
)
from .google_drive_uploader import GoogleDriveUploader
from .resilience import apply_fallbacks, build_run_info
from .analytics import run_analysis, format_targets_msg


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
from .security import install_log_redaction
install_log_redaction()          # mask bot tokens / keys in any log line or traceback
logger = logging.getLogger("tracker")


def _first_today(kind: str) -> bool:
    """True the first time `kind` is requested on this trading date (state in data/sent_once.json).

    Used for messages whose content does not change intraday (history targets, report card) so
    Telegram gets them once per day instead of in every session.
    """
    try:
        from .scheduler import _now_ist, _trading_date
        path = config.DATA_DIR / "sent_once.json"
        today = _trading_date(_now_ist()).isoformat()
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            state = {}
        if kind in state.get(today, []):
            return False
        state = {today: state.get(today, [])}          # keep only today
        state[today].append(kind)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:
        return True


def run_once(
    include_sectors: bool = True,
    include_options: bool = True,
    include_preopen: bool = False,
    include_corporate: bool = False,
    include_insider: bool = False,
    include_bulk_deals: bool = False,
    send_telegram: bool = True,
    save_excel: bool = True,
    save_json: bool = True,
    label: str = "Manual Run",
    use_cache: bool = False,
    slot_time: str = None,
    include_core: bool = True,
):
    """Run a single data collection + notification cycle.
    
    Args:
        use_cache: If True, use cached market data (indices, sectors, FII/DII) from last 
                   snapshot and only scrape fresh forex/corporate data. Useful for evening 
                   slots when NSE API is unavailable.
    """
    # Start timing and get IST timestamp
    start_time = time.time()
    ist = ZoneInfo('Asia/Kolkata')
    start_ist = datetime.now(ist).strftime("%Y-%m-%d %H:%M:%S IST")
    
    logger.info("=" * 70)
    logger.info(f"START: {label}")
    logger.info(f"Time: {start_ist}")
    if use_cache:
        logger.info("🗂 Mode: CACHE (using saved market data + fresh forex/corporate)")
    logger.info("=" * 70)

    scraper = MarketScraper()
    delta_engine = DeltaEngine()
    bot = TelegramBot()
    excel = ExcelManager()

    # 1. Collect snapshot (with cache mode support)
    if use_cache:
        # Load cached market data
        cached = delta_engine.load_previous()
        if cached:
            logger.info(f"✓ Loaded cached snapshot from {cached.get('timestamp', 'unknown')}")
            snapshot = cached.copy()
            
            # Scrape only fresh data (forex, corporate, insider, bulk deals)
            logger.info("Collecting fresh forex and corporate data...")
            fresh = scraper.get_snapshot(
                include_sectors=False,
                include_options=False,
                include_preopen=False,
                include_corporate=include_corporate,
                include_insider=include_insider,
                include_bulk_deals=include_bulk_deals,
                include_core=include_core,
            )
            
            # Merge fresh data into cached snapshot.
            # Core market fields are refreshed when include_core=True so that
            # 18:00/21:00 slots show:
            #   • Updated FII/DII (NSE publishes final numbers ~16:00)
            #   • Live global indices (US market open by 21:00 IST)
            #   • Fresh global sentiment / Fear & Greed
            #   • Current India indices / VIX (post-close adjustments)
            _ALWAYS_REFRESH = (
                "fii_dii", "indices", "market_status",
                "global_indices", "global_sentiment",
                "mcx_drivers", "commodities",
            )
            for key in _ALWAYS_REFRESH:
                if fresh.get(key):
                    snapshot[key] = fresh[key]

            # Corporate / deal data (only present when explicitly requested)
            _CONDITIONAL = ("forex", "corporate_actions", "insider_trading", "bulk_deals", "block_deals")
            for key in _CONDITIONAL:
                if fresh.get(key):
                    snapshot[key] = fresh[key]
            
            # Update timestamp
            snapshot["timestamp"] = start_ist
            logger.info("✓ Merged fresh data with cached snapshot")
        else:
            logger.warning("⚠ No cached data available, falling back to live scraping")
            use_cache = False  # Fall back to normal mode
    
    if not use_cache:
        # Normal mode: scrape everything fresh
        logger.info("Collecting market snapshot...")
        snapshot = scraper.get_snapshot(
            include_sectors=include_sectors,
            include_options=include_options,
            include_preopen=include_preopen,
            include_corporate=include_corporate,
            include_insider=include_insider,
            include_bulk_deals=include_bulk_deals,
            include_core=include_core,
        )

    # 1b. Fallbacks: never publish a silently half-empty snapshot
    try:
        previous = delta_engine.load_previous()
    except Exception:
        previous = None
    _expected = set()
    if include_core:
        _expected |= {"fii_dii", "indices", "forex", "commodities"}
    if include_sectors:
        _expected.add("sectors")
    quality_notes = apply_fallbacks(snapshot, previous, expected=_expected)
    if quality_notes:
        logger.warning(f"Data quality: {quality_notes}")

    if snapshot.get("errors"):
        logger.warning(f"Errors: {snapshot['errors']}")

    # 2. Compute delta
    delta, is_first = delta_engine.process(snapshot)
    if is_first:
        logger.info("First run — no delta comparison available yet")
    # Never present "since last check" moves that actually span overnight (previous session's
    # last snapshot vs today's open looks like a crash/rally but is just the gap).
    if delta:
        try:
            from .scheduler import _now_ist, _trading_date
            _prev = datetime.fromisoformat(str(delta.get("prev_time") or "")[:19])
            if _prev.date() != _trading_date(_now_ist()):
                for _k in ("indices", "sectors", "commodities", "forex"):
                    delta[_k] = None
                logger.info("Delta spans a previous day - price comparisons suppressed")
        except Exception:
            pass

    # 3. Save JSON snapshot
    if save_json:
        os.makedirs(config.SNAPSHOT_DIR, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_path = os.path.join(config.SNAPSHOT_DIR, f"snapshot_{ts}.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"JSON saved: {json_path}")

    # 3b. Generate trading setups (used by both Telegram and Excel)
    trading_setups = None
    trading_review = None
    if include_sectors and snapshot.get("sectors"):
        trading_setups = generate_intraday_setups(snapshot)
        logger.info(f"Trading setups: {len(trading_setups.get('index_setups', []))} index, "
                     f"{len(trading_setups.get('stock_setups', []))} stock, "
                     f"{len(trading_setups.get('etf_setups', []))} ETF")

        # Save intraday recs for EOD review (skip post-market slots)
        _intraday_slots = ("09:00", "09:08", "09:15", "09:30", "11:00")
        _is_weekend = datetime.now(ist).weekday() >= 5
        if (slot_time in _intraday_slots or slot_time is None) and not _is_weekend:
            today_str = datetime.now(ist).strftime("%Y-%m-%d")
            try:
                save_recommendations(trading_setups, slot_time or "manual", today_str)
            except Exception as _e:
                logger.warning(f"save_recommendations failed: {_e}")

        # EOD review at 15:35 (market closed, full-day H/L available)
        if slot_time == "15:35":
            try:
                trading_review = review_day(snapshot)
                if trading_review:
                    update_algo_params()
                    logger.info(
                        f"EOD review complete: "
                        f"{trading_review['overall']['win']}W / "
                        f"{trading_review['overall']['loss']}L / "
                        f"{trading_review['overall']['win_rate']:.1f}% win rate"
                    )
            except Exception as _e:
                logger.warning(f"review_day failed: {_e}")

    # 3c. History-pattern analytics + target prices (never blocks the run)
    analytics = None
    if snapshot.get("sectors") or snapshot.get("indices"):
        try:
            _src = snapshot if snapshot.get("sectors") else (previous if previous and previous.get("sectors") else snapshot)
            analytics = run_analysis(_src, trading_setups)
        except Exception as _e:
            logger.warning(f"Analytics skipped: {_e}")
    # 3d. FII/DII quarterly holdings of the Nifty 50 (cached; fetches only new filings)
    if analytics is not None and include_sectors:
        try:
            from . import institutions
            analytics["institutions"] = institutions.run(scraper)
        except Exception as _e:
            logger.warning(f"Institutions skipped: {_e}")

    # 4. Send Telegram messages
    # Last-line duplicate guard: if another trigger already completed this scheduled slot
    # today, do not message again (Excel is value-deduplicated separately).
    if send_telegram and slot_time:
        try:
            from .scheduler import slot_done
            if slot_done(slot_time):
                logger.warning(f"Slot {slot_time} already completed today - Telegram skipped (duplicate guard)")
                send_telegram = False
        except Exception:
            pass
    if send_telegram:
        messages = []
        if quality_notes:
            _lines = "\n".join("• " + n for n in quality_notes)
            _lines = _lines.replace("&", "&amp;").replace("<", "&lt;")
            messages.append(("⚠️ Data notice",
                             "<b>⚠️ Data notice</b>\nSome live sources were unavailable this run:\n" + _lines))
        phase2_flow = None
        detector = SignalDetector()

        # Determine if market is closed (post-market, evening, or holiday)
        _post_market = slot_time in ("18:00", "21:00")
        # Closed = cache mode, post-market slots, or any run outside 08:00-17:00 IST / on weekends.
        # Late catch-up runs therefore never replay intraday-only sections with stale prices.
        _ist_chk = datetime.now(ist)
        _off_hours = _ist_chk.hour >= 17 or _ist_chk.hour < 8 or _ist_chk.weekday() >= 5
        _market_closed = use_cache or _post_market or _off_hours

        # Delta alert (if significant changes)
        if delta and not _market_closed:
            alert = format_delta_alert(delta)
            if alert:
                messages.append(("⚡ Alert", alert))

        # Pre-open (only before 9:20 AM IST — stale after market opens)
        ist_now = datetime.now(ist)
        preopen_cutoff = ist_now.replace(hour=9, minute=20, second=0, microsecond=0)
        if include_preopen and snapshot.get("preopen") and ist_now < preopen_cutoff:
            messages.append(("🌅 Pre-Open", format_preopen_msg(snapshot)))

        # Main message: FII/DII + Indices (slot-aware)
        # Post-market: send compact summary, not full repeat
        if snapshot.get("fii_dii") or snapshot.get("indices"):
            messages.append(("📊 Market Pulse", format_fii_dii_msg(snapshot, delta, slot_time=slot_time)))

        # Sectors — SKIP in post-market (stale data, already sent at 15:35)
        if include_sectors and snapshot.get("sectors") and not _market_closed:
            messages.append(("🏭 Sectors", format_sector_msg(snapshot, delta)))

        # Daily picks: created at the FIRST run of the trading day, validated at 11:00 and after close
        try:
            from . import picks as picks_mod
            from .scheduler import _now_ist, _trading_date
            _tdate = _trading_date(_now_ist()).isoformat()
            _ideas = (analytics or {}).get("ideas") or []
            day_picks, created = picks_mod.ensure_today(_tdate, snapshot, previous, _ideas)
            if created:
                try:
                    from . import flow as flow_mod
                    flow_mod.attach_levels(day_picks, _tdate)
                    picks_mod.save(_tdate, day_picks)
                except Exception as _fe:
                    logger.warning(f"Volume-profile levels skipped: {_fe}")
                _src, _kind = picks_mod.pick_source(snapshot, previous, _tdate)
                pm = picks_mod.format_morning_msg(day_picks, _kind)
                if pm:
                    messages.append(("🌅 Picks", pm))
            _stage = picks_mod.stage_for(slot_time, ist_now)
            if day_picks and _stage and snapshot.get("sectors") and not created:
                summ = picks_mod.check(day_picks, snapshot, _stage)
                try:
                    from . import flow as flow_mod
                    if summ.get("total"):
                        flow_mod.attach(day_picks, _stage, _tdate)
                except Exception as _fe:
                    logger.warning(f"Flow check skipped: {_fe}")
                picks_mod.save(_tdate, day_picks)
                cm = picks_mod.format_check_msg(day_picks, _stage, summ)
                if cm:
                    messages.append(("🏁 Picks check" if _stage == "close" else "🕐 Picks check", cm))
        except Exception as _e:
            logger.warning(f"Daily picks step failed: {_e}", exc_info=True)

        # Options — SKIP in post-market (stale)
        if include_options and snapshot.get("option_chain") and not _market_closed:
            messages.append(("📊 Options", format_options_msg(snapshot)))

        # Commodities + Forex (slot-aware — always send, forex data may be fresh)
        if snapshot.get("commodities") or snapshot.get("forex"):
            messages.append(("🏆 Commodities", format_commodities_msg(snapshot, delta, slot_time=slot_time)))

        # Corporate + Insider — only in evening slots when data is fresh
        if (include_corporate or include_insider) and (snapshot.get("corporate_actions") or snapshot.get("insider_trading")):
            messages.append(("📋 Corporate", format_corporate_msg(snapshot, data_dir=str(config.DATA_DIR))))
            div_table_msg = format_corporate_dividends_table_msg(snapshot)
            if div_table_msg:
                messages.append(("📄 All Dividends", div_table_msg))

        # Bulk & Block Deals
        if include_bulk_deals and (snapshot.get("bulk_deals") or snapshot.get("block_deals")):
            messages.append(("💼 Deals", format_bulk_deals_msg(snapshot)))

        # Expert Opinion — SKIP in post-market (same stale analysis)
        if include_sectors and snapshot.get("sectors") and not _market_closed:
            expert_msg = format_expert_opinion(snapshot, delta)
            if expert_msg:
                messages.append(("🧠 Expert", expert_msg))

        # Intraday Trading Setups — ONLY during market hours (useless after close)
        if trading_setups and not _market_closed:
            trading_msg = format_trading_msg(trading_setups)
            if trading_msg:
                messages.append(("📐 Trading", trading_msg))

        # Text-mode charts
        if not _market_closed:
            try:
                from .visuals import format_visual_msg
                vmsg = format_visual_msg(snapshot)
                if vmsg:
                    messages.append(("📊 Pictures", vmsg))
            except Exception as _e:
                logger.warning(f"format_visual_msg failed: {_e}")

        # History-based targets (plain-English, back-tested)
        if analytics and not _market_closed:
            try:
                tmsg = format_targets_msg(analytics) if _first_today("targets") else None
                if tmsg:
                    messages.append(("🎯 Targets", tmsg))
                inst = analytics.get("institutions") or {}
                _new_q = (inst.get("meta") or {}).get("new_quarters", 0)
                if inst.get("rows") and (_new_q or ist_now.weekday() == 0):      # new filings, or Monday recap
                    from .institutions import format_institutions_msg
                    imsg = format_institutions_msg(inst)
                    if imsg:
                        messages.append(("🏛 Institutions", imsg))
                from .learning import format_learning_msg
                lmsg = None
                if ist_now.hour >= 15 or slot_time is None:          # report card once, after the close
                    lmsg = format_learning_msg(analytics.get("learning")) if _first_today("learning") else None
                if ist_now.hour >= 15 or slot_time is None:
                    from .performance import format_report_card
                    card = format_report_card(analytics.get("performance"), analytics.get("learning"))
                    if card and _first_today("report_card"):
                        lmsg = (lmsg or "<b>🧠 What the tracker has learned</b>") + card
                if lmsg:
                    messages.append(("🧠 Learning", lmsg))
            except Exception as _e:
                logger.warning(f"format_targets_msg failed: {_e}")

        # EOD Performance Review + Algo Insight (15:35 slot only)
        if trading_review:
            rev_msg = format_review_msg(trading_review)
            if rev_msg:
                messages.append(("📊 EOD Review", rev_msg))
            # Send algo self-learning report after EOD review
            try:
                algo_msg = format_algo_insight_msg()
                if algo_msg:
                    messages.append(("🤖 Algo Insight", algo_msg))
            except Exception as _e:
                logger.warning(f"format_algo_insight_msg failed: {_e}")

        # Phase 1 Intelligence Report — EOD (15:35) and evening (18:00, 21:00)
        if slot_time in ("15:35", "18:00", "21:00") and snapshot.get("sectors"):
            try:
                cat_signals = detector.analyze_with_categories(
                    snapshot,
                    delta=delta,
                    data_dir=str(config.DATA_DIR),
                )
                sig_msg = format_categorized_signals_msg(cat_signals)
                if sig_msg:
                    messages.append(("📊 Signals", sig_msg))

                # Phase 2 Predictive Intelligence (historical snapshot analytics)
                phase2 = detector.analyze_predictive(
                    snapshot,
                    data_dir=str(config.DATA_DIR),
                )
                p2_msg = format_phase2_predictive_msg(phase2)
                if p2_msg:
                    messages.append(("🔮 Phase2", p2_msg))
                phase2_flow = (phase2 or {}).get("fii_dii_trend") or None
            except Exception as _e:
                logger.warning(f"Signals/Phase2 generation failed: {_e}")

        # Phase 3 Global Sentiment & Indices
        if slot_time in (None, "09:00", "09:08", "15:35", "18:00", "21:00"):
            try:
                if not phase2_flow:
                    if snapshot.get("sectors"):
                        # Reuse predictive engine to expose 5-day FII/DII rolling bias in Phase 3.
                        _p2 = detector.analyze_predictive(snapshot, data_dir=str(config.DATA_DIR))
                        phase2_flow = (_p2 or {}).get("fii_dii_trend") or None
                    else:
                        # Pre-open slots run without sectors; still compute rolling FII/DII from history.
                        phase2_flow = detector.analyze_fii_dii_trend(data_dir=str(config.DATA_DIR))
                p3_msg = format_phase3_global_msg(snapshot, phase2_flow)
                if p3_msg:
                    messages.append(("🌍 Phase3", p3_msg))
            except Exception as _e:
                logger.warning(f"Phase3 generation failed: {_e}")

        # Phase 4 ML Prediction — EOD/evening next-session outlook
        if slot_time in ("15:35", "18:00", "21:00") and snapshot.get("sectors"):
            try:
                phase4 = detector.analyze_ml_prediction(snapshot, data_dir=str(config.DATA_DIR))

                # Accuracy: compare yesterday's picks against today's prices
                try:
                    accuracy = SignalDetector.compute_phase4_accuracy(
                        snapshot, data_dir=str(config.DATA_DIR)
                    )
                    if accuracy:
                        phase4["accuracy"] = accuracy
                except Exception as _ae:
                    logger.warning(f"Phase4 accuracy compute failed: {_ae}")

                p4_msg = format_phase4_ml_msg(phase4)
                if p4_msg:
                    messages.append(("🤖 Phase4", p4_msg))

                # Log today's picks for next session's accuracy scoring
                if slot_time == "15:35":
                    try:
                        SignalDetector.log_phase4_picks(
                            phase4.get("top_stocks") or [],
                            data_dir=str(config.DATA_DIR),
                        )
                    except Exception as _le:
                        logger.warning(f"Phase4 picks log failed: {_le}")

            except Exception as _e:
                logger.warning(f"Phase4 generation failed: {_e}")

        # Weekly Watchlist Toppers — Friday 21:00 slot (end of week summary)
        if slot_time == "21:00" and ist_now.weekday() == 4:  # Friday
            try:
                weekly_msg = format_weekly_toppers(snapshot, str(config.DATA_DIR))
                if weekly_msg:
                    messages.append(("📊 Weekly Toppers", weekly_msg))
                    logger.info("Weekly watchlist toppers generated")
            except Exception as _e:
                logger.warning(f"Weekly toppers failed: {_e}")

        for name, msg in messages:
            logger.info(f"Sending: {name}")
            bot.send(msg)

    # 5. Log to Excel
    if save_excel:
        run_info = build_run_info(snapshot, label, slot_time, use_cache, start_ist,
                                  time.time() - start_time)
        excel.log_snapshot(snapshot, delta, trading_setups=trading_setups,
                           trading_review=trading_review, run_info=run_info,
                           analytics=analytics)

    # 6. Upload to Google Drive (best-effort, never blocks tracker)
    try:
        drive = GoogleDriveUploader()
        if drive.enabled:
            excel_dir = str(config.EXCEL_DIR)
            uploaded = drive.upload_excel_files(excel_dir, drive_name=config.DRIVE_EXCEL_NAME)
            if uploaded:
                logger.info(f"Google Drive: updated {config.DRIVE_EXCEL_NAME}")
    except KeyboardInterrupt:
        logger.warning("Google Drive upload interrupted")
    except Exception as e:
        logger.warning(f"Google Drive upload skipped: {e}")

    # 7. Housekeeping: delete temp/stale files (full sweep at most once a day)
    from .cleanup import maybe_cleanup
    maybe_cleanup()

    # Summary
    parts = []
    if snapshot.get("fii_dii"):
        parts.append("FII/DII")
    if snapshot.get("indices"):
        parts.append(f"{len(snapshot['indices'])} indices")
    if snapshot.get("sectors"):
        total_stocks = sum(s.get("count", 0) for s in snapshot["sectors"].values())
        parts.append(f"{len(snapshot['sectors'])} sectors ({total_stocks} stocks)")
    if snapshot.get("option_chain"):
        parts.append("Options")
    if snapshot.get("commodities"):
        parts.append("Commodities")
    if snapshot.get("forex"):
        parts.append("Forex")
    if snapshot.get("global_indices"):
        parts.append("Global")
    if snapshot.get("corporate_actions"):
        parts.append(f"{len(snapshot['corporate_actions'])} corp actions")
    if snapshot.get("insider_trading"):
        parts.append(f"{len(snapshot['insider_trading'])} insider trades")
    if snapshot.get("bulk_deals"):
        parts.append(f"{len(snapshot['bulk_deals'])} bulk deals")
    if snapshot.get("block_deals"):
        parts.append(f"{len(snapshot['block_deals'])} block deals")

    # End timing and calculate duration
    end_time = time.time()
    elapsed = end_time - start_time
    end_ist = datetime.now(ist).strftime("%Y-%m-%d %H:%M:%S IST")
    
    # Format elapsed time
    if elapsed < 60:
        elapsed_str = f"{elapsed:.1f}s"
    else:
        mins = int(elapsed // 60)
        secs = int(elapsed % 60)
        elapsed_str = f"{mins}m {secs}s"
    
    logger.info("=" * 70)
    logger.info(f"COMPLETE: {', '.join(parts)}")
    logger.info(f"End Time: {end_ist}")
    logger.info(f"Duration: {elapsed_str}")
    logger.info("=" * 70)
    
    return snapshot


def run_weekend_global_report(send_telegram: bool = True) -> None:
    """Fetch global indices + sentiment only (no NSE) and send a Monday preview.

    Designed for the Sunday 21:00 IST slot when Indian markets are closed.
    Makes zero NSE API calls — uses Yahoo Finance and CNN Fear & Greed only.
    """
    ist = ZoneInfo("Asia/Kolkata")
    ist_now = datetime.now(ist)
    logger.info(f"Weekend global report — {ist_now.strftime('%Y-%m-%d %H:%M IST')}")

    scraper = MarketScraper()
    bot     = TelegramBot()

    snapshot: dict = {
        "timestamp":        ist_now.isoformat(),
        "global_indices":   {},
        "global_sentiment": {},
    }

    try:
        snapshot["global_indices"]   = scraper.get_global_indices()
    except Exception as e:
        logger.warning(f"Weekend report — global indices failed: {e}")

    try:
        snapshot["global_sentiment"] = scraper.get_global_sentiment()
    except Exception as e:
        logger.warning(f"Weekend report — global sentiment failed: {e}")

    gidx = snapshot.get("global_indices") or {}
    gs   = snapshot.get("global_sentiment") or {}
    logger.info(
        f"Weekend report: {len(gidx)} global indices, "
        f"F&G={( (gs.get('fear_greed') or {}).get('score') )}"
    )

    msg = format_weekend_global_msg(snapshot)
    if msg and send_telegram:
        bot.send(msg)
        logger.info("Weekend global report sent")
    elif not msg:
        logger.warning("Weekend global report: no data to format")


def verify_setup():
    """Check that all dependencies and credentials are working."""
    print("\n=== Indian Market Tracker - Setup Verification ===\n")

    # Check env vars
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    print(f"Telegram Bot Token: {'✅ Set' if token else '❌ Not set'}")
    print(f"Telegram Chat ID:   {'✅ Set' if chat_id else '❌ Not set'}")

    # Check dependencies
    deps = ["requests", "openpyxl", "schedule", "dotenv"]
    for dep in deps:
        try:
            __import__(dep)
            print(f"Package {dep}: ✅")
        except ImportError:
            print(f"Package {dep}: ❌ Not installed")

    # Test NSE connection
    print("\nTesting NSE connection...")
    scraper = MarketScraper()
    status = scraper.get_market_status()
    if status:
        print("NSE Connection: ✅")
        for mkt, info in status.items():
            print(f"  {mkt}: {info.get('status', 'Unknown')}")
    else:
        print("NSE Connection: ❌")

    # Test Forex API
    print("\nTesting Forex API...")
    forex = scraper.get_usdinr()
    if forex:
        print(f"USD/INR: ✅ ₹{forex['usdinr']}")
    else:
        print("USD/INR: ❌")

    print("\n=== Setup complete ===")


def main():
    parser = argparse.ArgumentParser(
        description="Indian Market Tracker - Comprehensive NSE Intelligence",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m tracker --now                    Quick check (FII/DII + indices)
  python -m tracker --now --full             Everything (sectors, options, corporate, insider)
  python -m tracker --now --preopen          Pre-open market analysis
  python -m tracker --now --corporate        Include corporate actions + insider trading
  python -m tracker --schedule               Start 8-slot daily scheduler
  python -m tracker --now --no-telegram      Data only, no Telegram
  python -m tracker --setup                  Verify configuration
        """,
    )

    parser.add_argument("--now", action="store_true", help="Run once immediately")
    parser.add_argument("--schedule", action="store_true", help="Start scheduler (8 daily slots)")
    parser.add_argument("--run-for-minutes", type=int, default=0,
                        help="Auto-exit scheduler after N minutes (0 = forever)")
    parser.add_argument("--slots", type=str, default="",
                        help="Comma-separated slot times to schedule (e.g. '09:00,09:15,11:00')")
    parser.add_argument("--catch-up", action="store_true",
                        help="Run one snapshot immediately on late start")
    parser.add_argument("--max-catchup-hours", type=float, default=0,
                        help="With --catch-up: skip missed slots older than N hours (0 = no limit)")
    parser.add_argument("--cleanup", action="store_true", help="Delete temp/stale files now and exit")
    parser.add_argument("--dry-run", action="store_true", help="With --cleanup: only list what would be deleted")
    parser.add_argument("--until", type=str, default="",
                        help="IST wall-clock cutoff HH:MM for --schedule (never runs past it)")
    parser.add_argument("--setup", action="store_true", help="Verify setup and connections")

    # Data flags
    parser.add_argument("--full", action="store_true", help="Include ALL data sources")
    parser.add_argument("--sectors", action="store_true", help="Include sector analysis")
    parser.add_argument("--options", action="store_true", help="Include options PCR")
    parser.add_argument("--preopen", action="store_true", help="Include pre-open data")
    parser.add_argument("--corporate", action="store_true", help="Include corporate actions")
    parser.add_argument("--insider", action="store_true", help="Include insider trading")
    parser.add_argument("--bulk-deals", action="store_true", help="Include bulk & block deals")

    # Output flags
    parser.add_argument("--no-telegram", action="store_true", help="Skip Telegram messages")
    parser.add_argument("--no-excel", action="store_true", help="Skip Excel logging")
    parser.add_argument("--no-json", action="store_true", help="Skip JSON snapshot")

    args = parser.parse_args()

    if args.cleanup:
        from .cleanup import run_cleanup
        rep = run_cleanup(dry_run=args.dry_run)
        print(f"{'Would remove' if args.dry_run else 'Removed'} {len(rep['removed'])} file(s), "
              f"{rep['freed_bytes'] / 1024:.0f} KB")
        return

    if args.setup:
        verify_setup()
        return

    if args.schedule:
        from .scheduler import run_loop
        slots = [s.strip() for s in args.slots.split(",") if s.strip()] or None
        run_loop(
            run_for_minutes=args.run_for_minutes,
            run_immediately=args.catch_up,
            run_fn=run_once,
            slots=slots,
            weekend_fn=run_weekend_global_report,
            max_catchup_hours=args.max_catchup_hours,
            until=args.until or None,
            notify_fn=lambda m: TelegramBot().send(m),
        )
        return

    if args.now:
        corporate_only = (
            args.corporate
            and not args.full
            and not args.sectors
            and not args.options
            and not args.preopen
            and not args.bulk_deals
        )
        inc_sectors = args.full or args.sectors
        inc_options = args.full or args.options
        inc_preopen = args.preopen
        inc_corporate = args.full or args.corporate
        inc_insider = args.full or args.insider or args.corporate
        inc_bulk_deals = args.full or args.bulk_deals
        inc_core = not corporate_only

        run_once(
            include_sectors=inc_sectors,
            include_options=inc_options,
            include_preopen=inc_preopen,
            include_corporate=inc_corporate,
            include_insider=inc_insider,
            include_bulk_deals=inc_bulk_deals,
            send_telegram=not args.no_telegram,
            save_excel=not args.no_excel,
            save_json=not args.no_json,
            include_core=inc_core,
        )
        return

    # Default: show help
    parser.print_help()


if __name__ == "__main__":
    main()
