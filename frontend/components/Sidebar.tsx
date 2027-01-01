"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import ThemeToggle from "./ThemeToggle";
import { useEffect, useState } from "react";

const GROUPS: { label: string; links: { href: string; label: string; icon: React.ReactNode; child?: boolean }[] }[] = [
  {
    label: "Trading",
    links: [
      {
        // First of the five desks pinned to the top of the sidebar (2026-10-10, as asked).
        // Cash equities, not options — a candlestick-and-clock icon so it does not read as
        // one of the NIFTY option desks.
        href: "/intraday-stocks",
        label: "Intraday Stocks",
        icon: (
          <>
            <path d="M6 4v3M6 15v5M6 7h0a1 1 0 011 1v6a1 1 0 01-1 1H6a1 1 0 01-1-1V8a1 1 0 011-1z" />
            <path d="M13 10h6M13 14h6M13 18h4" />
            <circle cx="16.5" cy="6" r="2.5" />
          </>
        ),
      },
      {
        // Pinned second. MCX futures, not equities or index options — a bullion-bar mark
        // rather than a trend arrow, so it does not read as a momentum screen.
        href: "/commodity",
        label: "Commodity Trading",
        icon: (
          <>
            <path d="M3 17.5h8l2-4H5l-2 4z" />
            <path d="M11 13.5h8l2-4h-8l-2 4z" />
            <path d="M8 21h9" />
          </>
        ),
      },
      {
        // Pinned third, directly above Commodity Positions, as asked. The only desk in the
        // app that trades ONE metal across TWO venues and two currencies — so a coin mark
        // with a second coin behind it, rather than a bullion bar that would read as
        // another MCX desk.
        href: "/gold-desk",
        label: "Gold Desk",
        icon: (
          <>
            <circle cx="10" cy="14" r="6" />
            <path d="M14.5 4.2a6 6 0 013 9.3" />
            <path d="M10 11.5v5M8.4 12.8h2.6a1.4 1.4 0 010 2.8H9a1.4 1.4 0 000 2.8h2.6" />
          </>
        ),
      },
      {
        // Directly below Gold Desk, as asked (2026-12-25). The gold studies' backtests: every strategy, every version, every
        // trade. Research only, nothing on it trades. A coin wound back like a clock: gold, played again.
        href: "/gold-backtesting",
        label: "Gold BACKTESTING",
        icon: (
          <>
            <path d="M3.6 9.2a9 9 0 11-.5 4.6" />
            <path d="M3 4.2v5.2h5.2" />
            <circle cx="12" cy="12" r="4" />
            <path d="M12 10.4v1.7l1.1.9" />
          </>
        ),
      },
      {
        // Child of Gold BACKTESTING (2026-12-25): the 20 best strategies with their 20 best versions. Drawn indented under its
        // parent and never prefetched, as Premium's child: its data load only when this link is clicked. A podium: the best ones.
        href: "/gold-backtesting/top20",
        label: "Top 20 Strategies",
        child: true,
        icon: (
          <>
            <path d="M9 20V7h6v13" />
            <path d="M3 20v-8h6M15 10h6v10" />
            <path d="M3 20h18" />
          </>
        ),
      },
      {
        // Directly below Gold BACKTESTING (and its child), as asked (2026-12-26). Paper trading only: the ten best accounts of the bitcoin
        // futures search, at normal size and at 10x. A medal with bitcoin's two bars: the top grades.
        href: "/btc-top-grades",
        label: "BTC Top Grades Strategies",
        icon: (
          <>
            <path d="M8.2 3l2.3 5M15.8 3l-2.3 5" />
            <circle cx="12" cy="14.5" r="6.5" />
            <path d="M10.4 11.6v5.8h2.1a1.5 1.5 0 000-3h-2.1 1.8a1.4 1.4 0 000-2.8z" />
          </>
        ),
      },
      {
        // Directly below Gold Desk and its backtests, as asked (2026-11-06). The VWAP study - the original two setups and the
        // upgrades U1-U4 - with exact rules and research results; nothing on it trades. A crown mark, so it
        // does not read as another desk.
        href: "/premium-strategies",
        label: "Premium Strategies",
        icon: (
          <>
            <path d="M3 8l4.5 4L12 5l4.5 7L21 8l-2 10H5L3 8z" />
            <path d="M5 21h14" />
          </>
        ),
      },
      {
        // Child of Premium Strategies (2026-11-22): Premium Strategies -> Premium Intraday Strategies, an independent
        // paper desk for NSE cash equities with its own container and switch. Drawn indented under its parent, and
        // never prefetched: its page and research data load only when this link is clicked.
        href: "/premium-strategies/intraday",
        label: "Premium Intraday Strategies",
        child: true,
        icon: (
          <>
            <path d="M4 19h16" />
            <path d="M6 15l3.5-4 3 2.5L18 7" />
            <path d="M15 7h3v3" />
          </>
        ),
      },
      {
        // Directly below Premium Strategies, as asked (2026-11-14). REAL money on Delta Exchange India for the bitcoin
        // Premium strategies the owner picked (premium_live's crypto desk). A bolt in a ring: live, not paper.
        href: "/delta-live",
        label: "Delta Exchange Live Trading",
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M13 6.5l-4.5 6.5h4l-1.5 4.5 4.5-6.5h-4l1.5-4.5z" />
          </>
        ),
      },
      {
        // Child of Delta Exchange Live Trading (2026-11-28): World Market Info, a BTC research and knowledge platform
        // (cited claims, videos, web sources, Delta India market data and descriptive analyses). Research only. Its
        // route is /world-market-info, not under /delta-live, so its page never shows the real-money desk's switch.
        // Never prefetched.
        href: "/world-market-info",
        label: "World Market Info",
        child: true,
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M3 12h18" />
            <path d="M12 3a14 14 0 0 1 0 18" />
            <path d="M12 3a14 14 0 0 0 0 18" />
          </>
        ),
      },
      {
        // Child of Delta Exchange Live Trading (2026-12-13, the owner's ask): Delta Options Trading - REAL money on Delta
        // India's BTC and XAUT options, two desks (crypto, gold) on the Main Desk's account, copying Premium Strategies'
        // Delta-options paper books leg by leg. Its own route; its header shows the Delta module's Main Control switch.
        // The ring of the Delta desk with an option's payoff (flat, then rising) in place of the bolt.
        href: "/delta-options",
        label: "Delta Options Trading",
        child: true,
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M6.5 14.5h5l5-5.5" />
          </>
        ),
      },
      {
        // Below Delta Exchange Live Trading (and its World Market Info child), as asked (2026-12-12). REAL money on
        // Angel One: Premium Strategies' Nifty and Bank Nifty books copied into NFO option orders. The Delta desk's bolt,
        // in a square instead of a ring: live, and Indian options rather than crypto.
        href: "/option-live-trading",
        label: "Indian Market Option Live Trading",
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" />
            <path d="M13 6.5l-4.5 6.5h4l-1.5 4.5 4.5-6.5h-4l1.5-4.5z" />
          </>
        ),
      },
      {
        // Child of Indian Market Option Live Trading (2026-12-16, the owner's ask): Paper Trades - PAPER money, every
        // strategy of that desk that buys options, on its own Rs 50,000 paper account, 1 lot a trade. Its own address, not under
        // /option-live-trading, so the real-money desk's switch never shows on it. The live desk's square, dashed: the
        // same desk on paper.
        href: "/option-paper-trading",
        label: "Paper Trades",
        child: true,
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" strokeDasharray="3 2.4" />
            <path d="M8 15.5l3-4 2.5 2 3-4.5" />
          </>
        ),
      },
      {
        // Child of Indian Market Option Live Trading (2026-12-20, the owner's ask): Best Backtested Strategies - PAPER money,
        // the 63 option-buying strategies of the 19 Dec backtest tables, each on its own Rs 50,000 paper account, 1 lot a
        // trade. Its own address, so the real-money desk's switch never shows on it. The paper square with rising bars: the
        // best of the backtests, on paper.
        href: "/best-backtested",
        label: "Best Backtested Strategies",
        child: true,
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" strokeDasharray="3 2.4" />
            <path d="M8.5 16v-3M12 16v-5.5M15.5 16V8" />
          </>
        ),
      },
      {
        // Child of Indian Market Option Live Trading (2026-12-26, the owner's ask): Top Grade NIFTY Options Strategies - PAPER money, 21
        // option buyers with Rs 10 lakh each on the Premium Strategies page's own board. The paper square with a medal.
        href: "/top-grade-nifty",
        label: "Top Grade NIFTY Options Strategies",
        child: true,
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" strokeDasharray="3 2.4" />
            <circle cx="12" cy="10.2" r="3.2" />
            <path d="M10 12.8L9 17l3-1.6L15 17l-1-4.2" />
          </>
        ),
      },
      {
        // Child of Indian Market Option Live Trading (2026-12-29, the owner's ask): Steady NIFTY Strategies - PAPER money, five option
        // strategies of one lot with Rs 3,00,000 each, on the Premium Strategies page's own board. The paper square with a steady climb.
        href: "/steady-nifty",
        label: "Steady NIFTY Strategies",
        child: true,
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" strokeDasharray="3 2.4" />
            <path d="M7.5 15.5l3-2 3 .5 3-4.5" />
          </>
        ),
      },
      {
        // Child of Indian Market Option Live Trading (2026-12-26, the owner's ask): Top 10 NIFTY Strategies - PAPER money, the ten
        // highest-return strategies of the 2,000-round NIFTY option search, each on its own Rs 50,000 paper account, with their
        // backtest results. Its own address, so the real-money desk's switch never shows on it. The paper square with a "10".
        href: "/nifty-top10",
        label: "Top 10 NIFTY Strategies",
        child: true,
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" strokeDasharray="3 2.4" />
            <path d="M7.5 9.5L9.2 8v8" />
            <rect x="12" y="8" width="4.8" height="8" rx="2.4" />
          </>
        ),
      },
      {
        // Below Indian Market Option Live Trading and its sub-pages (2026-12-27, the owner's ask): Premium stock trade calls - PAPER money, the
        // app's own calls for NSE shares with buy range, targets and stop loss, made every evening by the server. A rising line that passes a target.
        href: "/premium-stock-calls",
        label: "Premium stock trade calls",
        icon: (
          <>
            <path d="M3.5 17.5l5-5 3.5 3 5-6" />
            <circle cx="18.2" cy="7.2" r="3.1" />
            <path d="M18.2 7.2h.01" />
          </>
        ),
      },
      {
        // Directly below Premium stock trade calls (2026-12-27, the owner's ask): the trading calls of public Telegram channels in three tabs, Indian market,
        // Gold and Crypto. Shown only, never traded. A paper plane.
        href: "/telegram-signals",
        label: "Telegram signals",
        icon: (
          <>
            <path d="M20.5 4L3.5 11l6 2.5L12 20l8.5-16z" />
            <path d="M9.5 13.5L20.5 4" />
          </>
        ),
      },
      {
        // Directly below Telegram signals (2027-01-01, the owner's ask): Telegram Live Trading Indian Option - REAL money on Angel One. The option
        // calls of the channels switched on there become real orders. The live desks' square around the paper plane.
        href: "/telegram-live-trading",
        label: "Telegram Live Trading Indian Option",
        icon: (
          <>
            <rect x="3.5" y="3.5" width="17" height="17" rx="4" />
            <path d="M16.5 7.5L7 11.4l3.4 1.4 1.4 3.7 4.7-9z" />
            <path d="M10.4 12.8l6.1-5.3" />
          </>
        ),
      },
      {
        // Below the two Telegram modules (2027-01-01, the owner's ask): Delta Live Telegram Trading - REAL money on Delta Exchange India. The
        // gold and crypto signals of the channels added in Telegram signals become real positions. Delta Live's ring around the paper plane.
        href: "/delta-telegram",
        label: "Delta Live Telegram Trading",
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M16.6 7.8L7 11.5l3.4 1.4 1.3 3.5 4.9-8.6z" />
            <path d="M10.4 12.9l6.2-5.1" />
          </>
        ),
      },
      {
        // Directly below Gold Desk, as asked (2026-10-12). Cash-market intraday on the indexes
        // themselves — no options or futures — so an index line between the session's open and
        // close bars, not another option or bullion mark.
        href: "/index-intraday",
        label: "Indian Index Intraday Trading",
        icon: (
          <>
            <path d="M4 5v14M20 5v14" />
            <path d="M7.5 15l3-4 3 2 3.5-5.5" />
          </>
        ),
      },
      {
        // Sits below Gold Desk and Index Intraday, and is to Commodity Trading what F&O Positions is to the
        // index desks: you place the trades, it does not. A ledger/scales mark rather than
        // another bullion bar, so the manual book does not read as a second strategy desk.
        href: "/commodity-positions",
        label: "Commodity Positions",
        icon: (
          <>
            <path d="M12 4v16" />
            <path d="M6 8h12" />
            <path d="M3 13l3-5 3 5a3 3 0 01-6 0z" />
            <path d="M15 13l3-5 3 5a3 3 0 01-6 0z" />
          </>
        ),
      },
      {
        // Directly below Commodity Positions, as asked: the same MCX option chains, traded by rule
        // rather than by hand - 220 accounts selling a call + put pair every evening. A clock face,
        // because the trades run on a schedule.
        href: "/commodity-auto-positions",
        label: "Commodity Auto Positions",
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7v5l3 2" />
          </>
        ),
      },
      {
        // Directly below Commodity Auto Positions, as asked: the same rule set on Indian index options.
        // A clock inside a repeat arrow - the same daily cycle, on another market.
        href: "/index-option-auto-selling",
        label: "Indian Market Option Auto Selling",
        icon: (
          <>
            <path d="M21 12a9 9 0 11-3-6.7" />
            <path d="M21 4v5h-5" />
            <path d="M12 8v4l3 2" />
          </>
        ),
      },
      {
        href: "/fno-positions",
        label: "F&O Positions",
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M8 10.5c0-1.4 1.2-2.5 4-2.5s4 1.1 4 2.5-1.4 2-4 2.5-4 1.1-4 2.5 1.2 2.5 4 2.5 4-1.1 4-2.5" />
          </>
        ),
      },
      {
        // Directly under F&O Positions, as asked: the owner's crypto app (ICC, the Institutional Command
        // Center) with every module it has. It runs on its own login and engines and cannot be framed,
        // so its page here opens each module in that app. A coin with a B: the crypto side of the house.
        href: "/crypto-application",
        label: "Crypto Application",
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M9.5 8h3.5a2 2 0 010 4H9.5h4a2 2 0 010 4H9.5V8z" />
            <path d="M11 6.5V8M11 16v1.5" />
          </>
        ),
      },
      {
        // Directly below Crypto Application, as asked: the top ten cryptocurrencies paper traded by the
        // Strategy Factory's and the Strategies module's strategies, one $10,000 account per strategy and
        // coin. A coin beside a rising line: crypto, traded.
        href: "/crypto-trading",
        label: "Crypto Trading",
        icon: (
          <>
            <circle cx="8" cy="15" r="5" />
            <path d="M6.5 13h2a1 1 0 010 2h-2h2.4a1 1 0 010 2H6.5v-4z" />
            <path d="M13 11l3-3 2 2 4-5" />
            <path d="M18 5h4v4" />
          </>
        ),
      },
      {
        // Directly under F&O Positions, as asked: the owner's REAL Angel One account, MCX side,
        // read-only - every trade, Angel's own P&L, and ROI on the capital in use each day. A
        // receipt mark, not a chart: it is a ledger of what actually happened.
        href: "/angel-commodity",
        label: "Angel One Commodity Live Trading Data",
        icon: (
          <>
            <path d="M6 3h12v18l-3-2-3 2-3-2-3 2z" />
            <path d="M9 8h6M9 12h6M9 16h3" />
          </>
        ),
      },
      {
        href: "/dashboard",
        label: "Market Data",
        icon: <path d="M3 17l6-6 4 4 8-8M15 6h6v6" />,
      },
      {
        // Directly under Market Data, as asked. A trophy/peak mark rather than a chart one:
        // this desk acts on a single event — a stock printing a price it has never printed
        // before — not on a trend or a screen.
        href: "/all-time-high-trading",
        label: "All Time High Trading",
        icon: (
          <>
            <path d="M3 19h18" />
            <path d="M5 19V13l4-4 4 4 6-7" />
            <path d="M15 6h4v4" />
          </>
        ),
      },
      {
        // Sits directly under Market Data because it is the same kind of thing: a read of
        // the market rather than a desk that trades one. A magnifier over a rising bar —
        // it SCREENS the universe (momentum, sector rotation, chart patterns), where
        // Bullish Stocks answers one yes/no question and Momentum runs a paper book.
        href: "/stock-screener",
        label: "Stock Screener",
        icon: (
          <>
            <path d="M4 20V13M9 20V9M14 20v-5" />
            <circle cx="17.5" cy="8.5" r="4" />
            <path d="M20.5 11.5L23 14" />
          </>
        ),
      },
      {
        // Between Stock Screener and Stock Momentum Trading, as asked (Dec 2026): exchange news confirmed by the
        // chart, traded on paper only. A folded newspaper beside a candlestick.
        href: "/news-intraday",
        label: "News-Based Intraday Trading",
        icon: (
          <>
            <rect x="3" y="4" width="12" height="16" rx="1.5" />
            <path d="M6 8h6M6 11.5h6M6 15h4" />
            <path d="M19.5 4v3M19.5 16v4" />
            <rect x="18" y="7" width="3" height="9" rx="0.5" />
          </>
        ),
      },
      {
        // Directly below Stock Screener, as asked (21 Nov 2026): it was the Screener's "Stock Momentum Trading"
        // tab. Three rising bars under an up-and-right arrow - the morning's strongest movers, ranked at 09:30 and
        // traded on paper.
        href: "/stock-momentum",
        label: "Stock Momentum Trading",
        icon: (
          <>
            <path d="M4 20v-4M9 20v-7M14 20v-10" />
            <path d="M15 9l5-5M16 4h4v4" />
          </>
        ),
      },
      {
        // Sits beside the Screener: both read the market rather than trade it. The
        // Screener narrows a universe down to candidates; this one takes names you
        // already have and judges the business behind each.
        href: "/fundamentals",
        label: "Fundamental Rating",
        icon: (
          <>
            <path d="M4 19h16" />
            <path d="M7 19V9l5-5 5 5v10" />
            <path d="M10 19v-4h4v4" />
          </>
        ),
      },
      {
        // Child of Fundamental Rating (Dec 2026): Fundamentally Strong Bull-Run Stocks. Its route is
        // /bull-run-stocks, not under /fundamentals, so its page shows its own Main Control switch ("bull_run").
        // A rising arrow off a base. Never prefetched.
        href: "/bull-run-stocks",
        label: "Fundamentally Strong Bull-Run Stocks",
        child: true,
        icon: (
          <>
            <path d="M4 19h16" />
            <path d="M6 15l4-4 3 3 5-6" />
            <path d="M15 8h3v3" />
          </>
        ),
      },
      {
        // Directly under Market Data: this is the one desk driven by prices the USER
        // names rather than by a strategy, so it belongs with the data tools.
        href: "/swing-trading",
        label: "Swing Trading",
        icon: (
          <>
            <path d="M3 15l4-4 4 4 6-8" />
            <circle cx="7" cy="11" r="1.6" />
            <circle cx="11" cy="15" r="1.6" />
          </>
        ),
      },
      {
        // REAL-MONEY desk. Lightning-bolt mark to read as "live/hot" at a glance and to
        // separate it from the paper Live Intraday view inside Intraday Stocks.
        href: "/live-trading",
        label: "Live Trading",
        icon: <path d="M13 2L4.5 13H11l-1 9 8.5-11H12l1-9z" />,
      },
      {
        // Directly under Live Trading and deliberately adjacent to it: same terminal shape,
        // same Angel One prices, fake money. A banknote mark rather than the real desk's
        // lightning bolt, so the two are never confused at a glance — that confusion is the
        // only genuinely dangerous mistake on this sidebar.
        href: "/stock-paper-trading",
        label: "Stock Paper Trading",
        icon: (
          <>
            <rect x="2.5" y="6" width="19" height="12" rx="2" />
            <circle cx="12" cy="12" r="2.6" />
            <path d="M6 12h.01M18 12h.01" />
          </>
        ),
      },
      {
        // Nested under Stock Paper Trading: the same paper broker, F&O segment.
        href: "/stock-paper-trading/fno",
        label: "F&O Paper Trading",
        icon: (
          <>
            <rect x="2.5" y="6" width="19" height="12" rx="2" />
            <path d="M7 15V9h4" />
            <path d="M7 12h3" />
            <path d="M14 9l4 6M18 9l-4 6" />
          </>
        ),
      },
      {
        href: "/chart",
        label: "Chart",
        icon: (
          <>
            <rect x="4" y="10" width="3" height="10" />
            <rect x="10.5" y="5" width="3" height="15" />
            <rect x="17" y="13" width="3" height="7" />
          </>
        ),
      },
      {
        // Sits directly under Chart. A rocket-trail arrow accelerating off a base — this
        // is the "strength attracts strength" desk, distinct from Bullish Stocks' staircase
        // (a screener) because this one actually trades a ₹10k paper account per strategy.
        href: "/momentum",
        label: "Momentum",
        icon: (
          <>
            <path d="M13.5 3.5c3.5 0 7 3.5 7 7 0 4.5-5 9.5-8.5 9.5S3.5 15 3.5 10.5" />
            <path d="M4 20l4-4" />
            <circle cx="14" cy="9" r="1.8" />
          </>
        ),
      },
      {
        // Sits directly under Momentum Trading, and is the only desk in the app whose
        // universe the USER writes: it trades a named basket, long only, and refuses a
        // setup unless seven research pillars agree. A flame over candles rather than a
        // fourth trend arrow — the three above it are already arrows.
        href: "/trending-stocks",
        label: "Trending Stocks",
        icon: (
          <>
            <path d="M12 3c.6 3 3.5 4.2 3.5 7.5A3.5 3.5 0 0112 14a3.5 3.5 0 01-3.5-3.5C8.5 8.4 10 7.2 12 3z" />
            <path d="M5 21v-4M9.5 21v-6M14.5 21v-5M19 21v-7" />
          </>
        ),
      },
      {
        // Sits under Momentum Trading: the same signal-then-act shape, but expressed
        // through NIFTY options rather than shares, and run across every candle size at
        // once to find which HORIZON an edge actually lives on.
        href: "/nifty-scalp",
        label: "NIFTY 50 Option Scalping",
        icon: (
          <>
            <path d="M4 18V9" />
            <path d="M9 18V5" />
            <path d="M14 18v-7" />
            <path d="M19 18v-4" />
          </>
        ),
      },
      {
        // Directly below NIFTY 50 Option Scalping, as asked (2026-11-27). Who streams crypto, gold and forex trading
        // live on YouTube: schedule (IST), audience, brokers, who shows a real account. Static research data; nothing
        // on it trades. A play button on a screen: a live video stream, not another desk.
        href: "/youtube-live",
        label: "YouTube Live Streaming",
        icon: (
          <>
            <rect x="2.5" y="5" width="19" height="14" rx="3.5" />
            <path d="M10 9.3v5.4l4.6-2.7L10 9.3z" />
          </>
        ),
      },
      {
        // Commodity Trading's next step, not a rival to it (Commodity Trading itself is pinned
        // to the top): the same patterns, but only the ones that already cleared the gate,
        // in whole MCX lots on Rs 1 lakh per contract. A rocket-on-a-pad mark — staged and
        // switched off until you arm it — rather than a third bullion bar.
        href: "/commodity-prelive",
        label: "Pre-Live Commodity Trading",
        icon: (
          <>
            <path d="M12 3c2.5 2.2 4 5.3 4 8.7V15H8v-3.3C8 8.3 9.5 5.2 12 3z" />
            <path d="M8 15l-2.5 3.5h13L16 15" />
            <path d="M12 19v2" />
          </>
        ),
      },
      {
        href: "/portfolio",
        label: "Portfolio",
        icon: (
          <>
            <rect x="3" y="3" width="7" height="9" rx="1" />
            <rect x="14" y="3" width="7" height="5" rx="1" />
            <rect x="14" y="12" width="7" height="9" rx="1" />
            <rect x="3" y="16" width="7" height="5" rx="1" />
          </>
        ),
      },
      {
        href: "/orders",
        label: "Orders",
        icon: <path d="M4 19h16M7 15l3-4 3 2 4-6" />,
      },
      {
        href: "/positions",
        label: "Positions",
        icon: (
          <>
            <path d="M4 19V10M10 19V5M16 19v-7M20 19H4" />
          </>
        ),
      },
      {
        href: "/stocks-range",
        label: "Stocks Range",
        icon: (
          <>
            <path d="M4 18h16M4 6h16M7 6v12M17 6v12" />
            <circle cx="12" cy="12" r="2" />
          </>
        ),
      },
      {
        // Sits directly under Stocks Range and shares its table: same universe, but
        // filtered to stocks already trending up. A rising staircase to read as
        // "higher highs" at a glance, against Stocks Range's bracketed-range mark.
        href: "/bullish-stocks",
        label: "Bullish Stocks",
        icon: (
          <>
            <path d="M3 20l4-4 3 3 4-6 3 3 4-8" />
            <path d="M17 5h5v5" />
          </>
        ),
      },
      {
        href: "/watchlist",
        label: "Watchlist",
        icon: (
          <>
            <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z" />
            <circle cx="12" cy="12" r="3" />
          </>
        ),
      },
    ],
  },
  {
    label: "Strategy Lab",
    links: [
      {
        // The Strategy Factory library: 546 composed strategies with their own backtests
        // and grades. A factory/gear-stack mark rather than another chart icon, because
        // this page is about the strategies themselves, not about any one market.
        href: "/strategy-factory",
        label: "Strategy Factory",
        icon: (
          <>
            <path d="M3 20h18" />
            <path d="M4 20V9l5 3V9l5 3V9l5 3v8" />
            <path d="M9 20v-4h3v4" />
          </>
        ),
      },
      {
        href: "/strategies",
        label: "Strategies",
        icon: (
          <>
            <path d="M12 3l8 4-8 4-8-4 8-4z" />
            <path d="M4 11l8 4 8-4" />
            <path d="M4 15l8 4 8-4" />
          </>
        ),
      },
      {
        // Expiry-day deep-OTM index lottery tickets. Sits right under Strategies because it
        // is a strategy library first and a desk second. Ticket/star mark to read as
        // "long shot" rather than another routine desk.
        href: "/zero-hero",
        label: "Zero Hero Trades",
        icon: (
          <>
            <path d="M12 3l2.2 5.2 5.6.5-4.2 3.7 1.2 5.5L12 15l-4.8 2.9 1.2-5.5L4.2 8.7l5.6-.5L12 3z" />
          </>
        ),
      },
      {
        href: "/backtesting",
        label: "Backtesting",
        icon: (
          <>
            <path d="M3 3v18h18" />
            <path d="M7 14l3-4 3 2 5-7" />
          </>
        ),
      },
      {
        href: "/stock-research",
        label: "Stock Research",
        icon: (
          <>
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.3-4.3" />
            <path d="M8 11h6M11 8v6" />
          </>
        ),
      },
      {
        href: "/live",
        label: "Live Engine",
        icon: (
          <>
            <circle cx="12" cy="12" r="3" />
            <path d="M12 2v4M12 18v4M4.9 4.9l2.8 2.8M16.3 16.3l2.8 2.8M2 12h4M18 12h4M4.9 19.1l2.8-2.8M16.3 7.7l2.8-2.8" />
          </>
        ),
      },
      {
        href: "/prelive",
        label: "Index Option Buying",
        icon: (
          <>
            <path d="M4 4h16v12H4z" />
            <path d="M4 20h16M8 16v4M16 16v4" />
            <path d="M7 11l3-3 2 2 4-5" />
          </>
        ),
      },
      {
        // Named and iconed to be unmistakable against the buying desk above: the two
        // have opposite risk profiles (bounded loss vs capped gain and a large tail)
        // and must never be confused for one another at a glance.
        href: "/prelive-selling",
        label: "Index Option Selling",
        icon: (
          <>
            <path d="M4 4h16v12H4z" />
            <path d="M4 20h16M8 16v4M16 16v4" />
            <path d="M7 7l3 3 2-2 4 5" />
          </>
        ),
      },
      {
        // Stock-option twins of the two NIFTY desks above. Placed directly beneath them so
        // the four option desks read as one family: index buying/selling, then stock
        // buying/selling.
        href: "/stock-prelive-buying",
        label: "Stock Pre-Live · Buying",
        icon: (
          <>
            <path d="M3 5h18v11H3z" />
            <path d="M3 20h18M8 16v4M16 16v4" />
            <path d="M8 12l3-3 2 2 3-4" />
          </>
        ),
      },
      {
        href: "/stock-prelive-selling",
        label: "Stock Pre-Live · Selling",
        icon: (
          <>
            <path d="M3 5h18v11H3z" />
            <path d="M3 20h18M8 16v4M16 16v4" />
            <path d="M8 8l3 3 2-2 3 4" />
          </>
        ),
      },
      {
        // The stock-selection layer for the intraday desks: which names to watch today and
        // what the evidence says about each list. A clipboard-checklist icon: a plan, not a desk.
        href: "/todays-playbook",
        label: "Today's Playbook",
        icon: (
          <>
            <rect x="5" y="4" width="14" height="17" rx="2" />
            <path d="M9 4V3h6v1" />
            <path d="M8.5 10l1.5 1.5 3-3M8.5 15.5l1.5 1.5 3-3M15 11h1M15 16.5h1" />
          </>
        ),
      },
      {
        // Months-long basket holds, not single ticks — a calendar-page icon rather than
        // Intraday Stocks' clock-candlestick mark, to read as "slow" at a glance.
        href: "/long-horizon",
        label: "Long-Horizon Desk",
        icon: (
          <>
            <rect x="3" y="4" width="18" height="17" rx="2" />
            <path d="M3 9h18M8 2v4M16 2v4" />
            <path d="M8 13h2M14 13h2M8 17h2M14 17h2" />
          </>
        ),
      },
    ],
  },
  {
    label: "Analytics",
    links: [
      {
        href: "/options",
        label: "Options",
        icon: (
          <>
            <circle cx="12" cy="12" r="9" />
            <path d="M9 9c0-1.5 1-2.5 3-2.5s3 1 3 2.5-1 2-3 3v1" />
            <path d="M12 16h.01" />
          </>
        ),
      },
      {
        href: "/risk",
        label: "Risk",
        icon: (
          <>
            <path d="M12 2l9 4v6c0 5-3.8 9-9 10-5.2-1-9-5-9-10V6l9-4z" />
            <path d="M12 8v5M12 16h.01" />
          </>
        ),
      },
      {
        href: "/ai",
        label: "AI Research",
        icon: (
          <>
            <path d="M12 2a5 5 0 015 5c0 1.6-.8 2.7-1.6 3.6-.6.7-1.1 1.2-1.1 2.1v.3H9.7v-.3c0-.9-.5-1.4-1.1-2.1C7.8 9.7 7 8.6 7 7a5 5 0 015-5z" />
            <path d="M9.5 16h5M10 19h4" />
          </>
        ),
      },
    ],
  },
  {
    label: "System",
    links: [
      {
        // The master switches. Sits in System rather than beside the desks because it
        // governs ALL of them — a power-rail mark, not another desk. One entry, not two:
        // /modules redirects here, so there is a single place a switch can be changed.
        href: "/main-control",
        label: "Main Control",
        icon: (
          <>
            <rect x="3" y="4" width="18" height="6" rx="2" />
            <rect x="3" y="14" width="18" height="6" rx="2" />
            <path d="M8 7h.01M16 17h.01" />
          </>
        ),
      },
      {
        // Who uses the app, the code for a new device, the password, signing out (owner, 30 Dec 2026).
        href: "/security",
        label: "Security",
        icon: (
          <>
            <path d="M12 3l7 3v5c0 4.6-2.9 8.3-7 10-4.1-1.7-7-5.4-7-10V6z" />
            <path d="M9 12l2.2 2.2L15.2 10" />
          </>
        ),
      },
      {
        href: "/settings/broker",
        label: "Broker Settings",
        icon: (
          <>
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.7 1.7 0 00.34 1.87l.06.06a2 2 0 11-2.83 2.83l-.06-.06a1.7 1.7 0 00-1.87-.34 1.7 1.7 0 00-1.04 1.56V21a2 2 0 11-4 0v-.09A1.7 1.7 0 008.5 19.4a1.7 1.7 0 00-1.87.34l-.06.06a2 2 0 11-2.83-2.83l.06-.06A1.7 1.7 0 004.6 15a1.7 1.7 0 00-1.56-1.04H3a2 2 0 110-4h.09A1.7 1.7 0 004.6 8.5a1.7 1.7 0 00-.34-1.87l-.06-.06a2 2 0 112.83-2.83l.06.06A1.7 1.7 0 008.5 4.6a1.7 1.7 0 001.04-1.56V3a2 2 0 114 0v.09a1.7 1.7 0 001.04 1.56 1.7 1.7 0 001.87-.34l.06-.06a2 2 0 112.83 2.83l-.06.06A1.7 1.7 0 0019.4 8.5a1.7 1.7 0 001.56 1.04H21a2 2 0 110 4h-.09a1.7 1.7 0 00-1.51 1.46z" />
          </>
        ),
      },
    ],
  },
];

// Modules moved behind "View all modules" at the end of the menu (owner, 12 Nov 2026): out of the main list,
// one click away. Listed by link rather than flagged inside GROUPS, so the module list itself never changes;
// a module added to GROUPS later shows in the main list unless it is added here.
const MORE: ReadonlySet<string> = new Set([
  "/index-intraday", "/commodity-positions", "/commodity-auto-positions", "/index-option-auto-selling",
  "/fno-positions", "/crypto-application", "/crypto-trading",
  "/stock-paper-trading", "/stock-paper-trading/fno", "/chart", "/momentum", "/trending-stocks",
  "/commodity-prelive", "/portfolio", "/orders", "/positions", "/stocks-range", "/bullish-stocks", "/watchlist",
  "/strategy-factory", "/strategies", "/zero-hero", "/backtesting", "/stock-research",
  "/todays-playbook", "/long-horizon",
]);

export default function Sidebar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  // The hidden modules' panel: closed by default, opened by the button, and opened by itself when the page on
  // screen is one of them, so the current page is never invisible in the menu.
  const [moreOpen, setMoreOpen] = useState(() => MORE.has(pathname));
  const shown = GROUPS.map((g) => ({ label: g.label, links: g.links.filter((l) => !MORE.has(l.href)) })).filter((g) => g.links.length);
  const hidden = GROUPS.map((g) => ({ label: g.label, links: g.links.filter((l) => MORE.has(l.href)) })).filter((g) => g.links.length);
  const hiddenCount = hidden.reduce((n, g) => n + g.links.length, 0);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (MORE.has(pathname)) setMoreOpen(true);
  }, [pathname]);

  return (
    <>
      <button className="menu-btn" aria-label="Open menu" onClick={() => setOpen(true)}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round">
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
      </button>
      {open && <div className="scrim" onClick={() => setOpen(false)} />}
      <aside className={`sidebar${open ? " open" : ""}`}>
        <div className="brand">
          <div className="brand-mark">
            <svg viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 17l6-6 4 4 8-8" />
              <path d="M15 6h6v6" />
            </svg>
          </div>
          <div className="brand-name">TradingAI</div>
          <button className="close-btn" aria-label="Close menu" onClick={() => setOpen(false)}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"><path d="M18 6L6 18M6 6l12 12" /></svg>
          </button>
        </div>

        <nav>
          {shown.map((group) => (
            <div className="nav-group" key={group.label}>
              <div className="group-label">{group.label}</div>
              {group.links.map((link) => {
                const active = pathname === link.href;
                return (
                  <Link key={link.href} href={link.href} className={`nav-item${active ? " active" : ""}`}
                    prefetch={link.child ? false : undefined}
                    style={link.child ? { paddingLeft: 30, fontSize: 12.5 } : undefined}>
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
                      {link.icon}
                    </svg>
                    {link.label}
                  </Link>
                );
              })}
            </div>
          ))}
          {hiddenCount > 0 && (
            <div className="nav-group more-group">
              <button
                type="button"
                className="nav-item more-btn"
                aria-expanded={moreOpen}
                aria-controls="sidebar-more"
                onClick={() => setMoreOpen((v) => !v)}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
                  <rect x="4" y="4" width="6" height="6" rx="1.5" />
                  <rect x="14" y="4" width="6" height="6" rx="1.5" />
                  <rect x="4" y="14" width="6" height="6" rx="1.5" />
                  <rect x="14" y="14" width="6" height="6" rx="1.5" />
                </svg>
                {moreOpen ? "Hide modules" : "View all modules"}
                <span className="more-count">{hiddenCount}</span>
              </button>
              {moreOpen && (
                <div id="sidebar-more" className="more-list">
                  {hidden.map((group) => (
                    <div className="nav-group" key={group.label}>
                      <div className="group-label">{group.label}</div>
                      {group.links.map((link) => {
                        const active = pathname === link.href;
                        return (
                          <Link key={link.href} href={link.href} className={`nav-item${active ? " active" : ""}`}>
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
                              {link.icon}
                            </svg>
                            {link.label}
                          </Link>
                        );
                      })}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </nav>

        <div className="sidebar-foot">
          <ThemeToggle />
          <Link href="/settings/broker" className="connect-cta">
            Connect Broker
          </Link>
          <Link href="/security" className="account-link">Password and sign out</Link>
        </div>
      </aside>
    </>
  );
}
