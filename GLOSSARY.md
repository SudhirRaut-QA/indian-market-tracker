# 📖 Glossary — Every Term Explained Simply

> **Goal:** After reading this page, even a 10-year-old should understand what each term in your Telegram messages means.
> No jargon. No assumptions. Just plain English with examples.

---

## 📋 Table of Contents

1. [Market Participants](#1--market-participants)
2. [Key Indices](#2--key-indices)
3. [Global Market Intelligence](#3--global-market-intelligence)
4. [Market Health Signals](#4--market-health-signals)
5. [Trading Terms](#5--trading-terms)
6. [Pivot & Support/Resistance Levels](#6--pivot--supportresistance-levels)
7. [Options Terms](#7--options-terms)
8. [Message Labels Explained](#8--message-labels-decoded)
9. [Frequently Asked Questions](#9--faq)

---

## 1. 🏦 Market Participants

### FII — Foreign Institutional Investors
**What it is:** Big foreign money — banks, hedge funds, pension funds from USA, Europe, etc.

**Simple analogy:** Imagine a very rich uncle from America who sometimes puts money into Indian companies. When he buys a lot, prices go up. When he sells, prices can fall.

**Why it matters:**
- FII **Buying** → Market often goes up 📈
- FII **Selling** → Market often comes under pressure 📉

```
💰 FII: BUYING ₹9,977 Cr  ✅  ← Foreign money flowing IN (bullish)
💰 FII: SELLING ₹5,200 Cr ⚠️  ← Foreign money flowing OUT (bearish)
```

> ⚠️ **Note:** FII data on NSE is reported with 1-day delay (T+1). Today's message shows yesterday's numbers.

---

### DII — Domestic Institutional Investors
**What it is:** Indian institutions — mutual funds, LIC, EPFO, insurance companies.

**Simple analogy:** These are big Indian companies that manage millions of people's savings (like your PF, insurance, SIP). They often buy when FII sells — they're like the "defenders" of the market.

**Key insight:** When FII sells and DII buys at the same time, the market stays stable. When both sell — that's trouble.

```
🏛️ DII: BUYING ₹8,200 Cr  ✅  ← Indian institutions supporting market
🏛️ DII: SELLING ₹2,100 Cr ⚠️  ← Unusual — means they are cautious too
```

---

## 2. 📈 Key Indices

### NIFTY 50
The top 50 biggest companies in India, combined into one number. Think of it as the "temperature of the big companies."

- **NIFTY goes up** → Most large companies are growing
- **NIFTY goes down** → Most large companies are falling

### BANK NIFTY
Top 12 banking stocks. Banks are very important — their health reflects the whole economy.

### INDIA VIX — The Fear Meter 😨
**Full name:** Volatility Index

**What it is:** Measures how **nervous** the market is. Higher VIX = more uncertainty = more danger.

| VIX Range | Mood | What It Means |
|-----------|------|--------------|
| **Below 13** | 😌 Calm | Market is relaxed, low risk |
| **13–18** | 😐 Normal | Typical day, no unusual fear |
| **18–24** | 😬 Elevated | Some nervousness, trade cautiously |
| **Above 24** | 😱 High Fear | Panic mode — high risk, expect big swings |

**Simple example:** Imagine VIX is like the weather forecast:
- VIX 10 = Sunny day ☀️ — go outside freely
- VIX 20 = Cloudy ⛅ — take a jacket
- VIX 30 = Thunderstorm ⛈️ — maybe stay home

---

### Other Indices You'll See

| Index | Tracks |
|-------|-------|
| NIFTY IT | Software companies (Infosys, TCS, Wipro) |
| NIFTY PHARMA | Medicine/healthcare companies |
| NIFTY AUTO | Car, bike manufacturers (Maruti, Tata Motors) |
| NIFTY METAL | Steel, aluminium companies (Tata Steel, SAIL) |
| NIFTY REALTY | Real estate companies |
| NIFTY PSU BANK | Government-owned banks (SBI, PNB) |
| NIFTY DEFENCE | Defence sector (HAL, BEL, Bharat Dynamics) |
| NIFTY FMCG | Daily use goods (HUL, Nestle, Britannia) |
| NIFTY MIDCAP 50 | Medium-sized companies (more growth potential, more risk) |
| NIFTY SMALLCAP 50 | Small companies (highest risk, highest reward potential) |
| NIFTY MOMENTUM 30 | Stocks moving the fastest upward recently |
| NIFTY HIGH BETA 50 | Stocks that move more than the market (amplified moves) |

---

## 4. 🌐 Global Market Intelligence

### Why Global Indices Matter for Indian Markets
India's markets don't exist in isolation. When the US market crashes overnight, Indian markets often open weak. When global sentiment is positive, FII money flows into India.

> 💡 The bot collects global data at every 18:00 and 21:00 IST slot (US market opens 19:30 IST), and every Sunday for the Weekend Global Report.

### Global Indices You'll See

| Index | Country | What It Tracks |
|-------|---------|---------------|
| **S&P 500** | 🇺🇸 USA | 500 largest US companies — the global benchmark |
| **NASDAQ** | 🇺🇸 USA | US tech stocks (Apple, Google, Microsoft, Nvidia) |
| **Dow Jones (DJIA)** | 🇺🇸 USA | 30 iconic US companies — oldest major index |
| **Nikkei 225** | 🇯🇵 Japan | Japan's top 225 companies — key Asia signal |
| **Hang Seng** | 🇭🇰 Hong Kong | Hong Kong blue chips — China proxy |
| **FTSE 100** | 🇬🇧 UK | UK's 100 largest companies — European signal |

```
🌐 Global Cues (21:00 IST snapshot):
S&P 500:  +0.8%  📈    NASDAQ: +1.2%  📈    Nikkei:  -0.3%  📉
Hang Seng: -0.6% 📉   FTSE:   +0.4%  📈

🌎 Global Avg: +0.3% → Mildly positive Monday open expected
```

---

### DXY — US Dollar Index
**What it is:** Measures the US Dollar against a basket of 6 major currencies (Euro, Yen, Pound, etc.).

**Why it matters for India:**
- **DXY Rising** → Dollar strengthening → Rupee weakens → FII outflows from India (they get less USD when they sell INR assets)
- **DXY Falling** → Dollar weakening → Rupee strengthens → FII inflows often increase

| DXY Move | INR Impact | Indian Market Impact |
|----------|-----------|---------------------|
| DXY +1%+ | INR falls | IT stocks benefit (export earnings), FII may reduce |
| DXY -1%+ | INR rises | Import-heavy sectors benefit, FII inflows |

---

### Fear & Greed Index — The US Mood Meter
**Source:** CNN Business  
**Range:** 0 (Extreme Fear) to 100 (Extreme Greed)

**Simple analogy:** It's a thermometer measuring how nervous or confident US investors feel right now.

| Score | Label | What It Means for India |
|-------|-------|--------------------------|
| 0–24 | 🟥 Extreme Fear | Global risk-off — FII sells everything including India |
| 25–44 | 🔴 Fear | Caution globally, India may face outflows |
| 45–54 | ⚪ Neutral | Mixed signals, watch domestic cues |
| 55–74 | 🟢 Greed | Risk appetite up — FII likely buying EM assets |
| 75–100 | 🟢 Extreme Greed | Euphoria — contrarian caution, markets may be extended |

```
😱 Fear & Greed: 68 (Greed) 🟢
█████████████░░░░░░░  68/100
→ Positive global sentiment — FII flows supportive
```

---

### MCX — Multi Commodity Exchange
**What it is:** India's commodity futures exchange. Gold, Silver, Crude Oil, Natural Gas are traded here.

**Why it matters:**
- **Gold rising** → Safe-haven demand → Risk-off sentiment globally
- **Crude rising** → Inflation pressure → RBI may hold rates; import bill increases for India
- **Natural Gas** → Power sector cost signal

The bot tracks global commodity futures (via Yahoo Finance) as drivers for MCX and related Indian stocks:

| Commodity | Symbol | Indian Stocks Affected |
|-----------|--------|------------------------|
| Gold | GC=F | TATAGOLD, GOLDBEES, Titan, Kalyan |
| Silver | SI=F | TATSILV, Hindustan Zinc |
| Crude Oil | CL=F | ONGC, Reliance, BPCL, IOC |
| Natural Gas | NG=F | GAIL, IGL, MGL |
| Brent Crude | BZ=F | Same as Crude + refining margin |

---

### Phase 4 — Signal Intelligence
**What it is:** The bot's most advanced layer. It combines FII flows (Phase 1), corporate events (Phase 2), and global cues (Phase 3) to **predict which sectors are likely to outperform tomorrow** and picks the top 3 stocks.

```
🎯 Phase 4 Signal Intelligence:
Top Sectors:  IT (score 78)  •  PHARMA (score 65)  •  FMCG (score 61)
Top Picks:    INFY | Entry ₹1,820 | Score 82 | 5d proj: +2.1%
              SUNPHARMA | Entry ₹1,240 | Score 74 | 5d proj: +1.6%

Accuracy (last 5 sessions): 🟩🟩⬜🟩⬜  60% hit rate (3H / 2M)
```

**Accuracy bar explained:**
- 🟩 = Hit (stock gained ≥0.5% from entry within the window)
- ⬜ = Miss (stock fell ≤0.5%) or Neutral (excluded from rate)

---

### Bulk Deals & Block Deals
**Bulk Deal:** A single trade of >0.5% of a company's total shares in one day. Reported to NSE end-of-day.

**Block Deal:** A large pre-negotiated trade (minimum ₹10 Cr) executed in a special 15-minute window at market open (8:45–9:00 AM).

**Why it matters:**
- Institution buying in bulk = smart money accumulating
- Promoter selling in bulk = watch out (they may know something)

```
📦 Bulk Deal: HDFC AMC | BOUGHT 1.2% stake | ₹2,450 avg price
            Buyer: ABC Mutual Fund → Institutional accumulation signal
```

---

### Market Breadth — How Wide Is the Rally?
**What it is:** Count of stocks that went UP vs DOWN today.

**Simple analogy:** If 30 students got good marks and 20 got bad marks — that's a "broad" good result. But if only 5 star students lifted the class average, that's a "narrow" result.

```
Breadth: 35 ▲ / 15 ▼ → Broad rally — most stocks rising (healthy)
Breadth: 12 ▲ / 38 ▼ → Narrow — only a few stocks pulling the index
```

**Ratio calculation:** `30 / (30 + 20) = 0.60` → 60% stocks advancing

| Breadth Ratio | Signal |
|--------------|--------|
| > 0.70 | 🟢 Very Bullish — broad participation |
| 0.55–0.70 | 🟡 Bullish — healthy rally |
| 0.45–0.55 | ⚪ Neutral |
| < 0.45 | 🔴 Bearish — more stocks falling |

---

### Market Bias — The Overall Verdict
A score the system calculates by combining:
- FII/DII direction (what big money is doing)
- Market breadth (how many stocks are rising)
- NIFTY % change today
- India VIX level

```
🟢 BULLISH  (score > +15)  → Good conditions to look for entries
🟡 NEUTRAL  (score -15 to +15) → Mixed signals, be selective
🔴 BEARISH  (score < -15)  → Caution, defensive stance
```

---

### Delta — What Changed?
**What it is:** Comparison between the previous snapshot and the current one.

Like comparing a photo of your room in the morning vs evening — the "delta" is what moved.

```
⚡ Delta Alert: FII was SELLING, now BUYING → Reversal — bullish signal
⚡ NIFTY: was 23,100 at 11:00, now 23,450 at 15:35 → +350 pts gain
```

---

## 5. 🎯 Trading Terms

### LTP — Last Traded Price
Simply the **most recent price** at which a stock was bought or sold.

---

### R:R — Risk-to-Reward Ratio
**The most important number in any trade setup.**

**Simple analogy:** You bet ₹10. If you win, you get ₹25. If you lose, you only lose ₹10. That's a 2.5:1 reward-to-risk — a great bet!

```
Entry:  ₹500 (you buy here)
Stop:   ₹490 (if it falls here, you exit — you lose ₹10)
Target: ₹525 (if it rises here, you exit — you gain ₹25)

Risk     = 500 - 490 = ₹10
Reward   = 525 - 500 = ₹25
R:R      = 25 / 10 = 2.5  ← Great! You risk 1 to make 2.5
```

| R:R | Quality |
|-----|---------|
| Below 1.0 | ❌ Skip — not worth the risk |
| 1.0–1.5 | ⚠️ Acceptable if signal is strong |
| 1.5–2.5 | ✅ Good trade |
| Above 2.5 | 🌟 Excellent setup |

> 🔒 **Our system only shows setups with R:R ≥ 1.0 for long/short and ≥ 0.8 for momentum.**

---

### LONG vs SHORT
- **LONG:** You buy a stock hoping it will rise. You profit when price goes UP.
- **SHORT:** You sell borrowed shares hoping price falls, then buy back cheaper. You profit when price goes DOWN.

In our Telegram messages:
```
⚡ INFY  LONG | Entry 1,820 | SL 1,790 | T 1,900 | R:R 2.7
   → Buy INFY at 1,820, place stop-loss at 1,790, target 1,900

⚡ SBIN  SHORT | Entry 780 | SL 795 | T 740 | R:R 2.7
   → Short SBIN at 780, stop if it goes above 795, target 740
```

---

### SL — Stop Loss
The price at which you **automatically exit** a bad trade to limit your loss.

**Think of it as a safety net:** You won't let a ₹500 trade turn into a ₹450 disaster. You set SL at ₹490 and sleep peacefully.

---

### Entry Zone
The recommended price range to enter a trade. If the stock is already far above this zone, the setup may no longer be valid.

---

### Momentum
A stock with **momentum** is moving fast in one direction with high volume — like a train that's already moving fast. These are often the best short-term trades.

---

## 6. 📐 Pivot & Support/Resistance Levels

### What Are Pivots?
**Pivot points** are price levels calculated from yesterday's High, Low, and Close. Traders all over the world use the same formulas, making these levels act as **magnets** — price tends to bounce or break at these points.

**Simple analogy:** Imagine a rubber ball on a staircase. It bounces at each step — those steps are like pivot levels.

```
Yesterday: High = 23,600 | Low = 23,100 | Close = 23,450

Pivot Point (PP) = (H + L + C) / 3 = 23,383

R1 = 23,666   ← Resistance 1 (first ceiling)
R2 = 23,883   ← Resistance 2 (bigger ceiling)
R3 = 24,166   ← Resistance 3 (major wall)

S1 = 23,166   ← Support 1 (first floor)
S2 = 22,883   ← Support 2 (bigger floor)
S3 = 22,600   ← Support 3 (major floor)
```

### The 4 Pivot Methods We Use

| Method | Best For | Special Feature |
|--------|----------|----------------|
| **Classic** | Intraday & swing | Most widely used worldwide |
| **Fibonacci** | Wave-based moves | 38.2%, 61.8% retracement levels |
| **Camarilla** | Intraday reversals | Tighter levels near price |
| **Woodie** | Trend-following | Gives more weight to close price |

### CPR — Central Pivot Range
A **zone** (not just a point) between 3 pivot calculations. When price is inside CPR, the market is undecided. When it cleanly breaks above or below, a direction is established.

```
CPR: 23,350 – 23,420  ← "No man's land" — wait for breakout
Price above CPR → Bullish bias
Price below CPR → Bearish bias
```

---

### VWAP — Volume Weighted Average Price
**What it is:** The average price where most trading happened today, weighted by how much traded at each price.

**Simple analogy:** If 1,000 people bought milk at ₹50 and 100 people bought at ₹55, the "true" average price is closer to ₹50 — that's VWAP.

```
Price > VWAP → Buyers in control (bullish intraday)
Price < VWAP → Sellers in control (bearish intraday)
```

Institutional traders (big funds) use VWAP to judge if they're getting a "good" price.

---

### Support & Resistance (S/R)

| Term | What It Means |
|------|--------------|
| **Support** | A price floor — buyers gather here, price tends to bounce up |
| **Resistance** | A price ceiling — sellers gather here, price tends to bounce down |
| **Breakout** | Price pushes through resistance with strong volume |
| **Breakdown** | Price falls through support with strong volume |

---

## 7. 📊 Options Terms

### PCR — Put-Call Ratio
**What it is:** Number of Put options ÷ Number of Call options outstanding.

**Simple analogy:**
- **Put options** = Insurance bought by people who think the market will fall
- **Call options** = Bets bought by people who think the market will rise

```
PCR = Puts ÷ Calls

PCR < 0.7   → Too many calls → Overconfident bulls → Market may fall
PCR 0.7–1.0 → Balanced → Healthy
PCR 1.0–1.3 → Moderate fear → Often a buying opportunity
PCR > 1.3   → Extreme fear → Often a contrarian BUY signal
```

**Remember:** When everyone is scared (high PCR), markets often bottom. When everyone is greedy (low PCR), markets often top.

---

### Max Pain
The price at which the **maximum number of options contracts expire worthless** — meaning option sellers (who are usually banks and institutions) make the most money.

Price often "gravitates" toward max pain as expiry approaches.

```
Max Pain: 23,500  ← Market may drift toward this level by Thursday expiry
```

---

### OI — Open Interest
The total number of futures/options contracts that are **currently open** (not yet settled). Rising OI means new money is entering the trade.

```
Rising OI + Rising Price → Strong uptrend (new longs added)
Rising OI + Falling Price → Strong downtrend (new shorts added)
Falling OI + Rising Price → Short covering (weak, may not sustain)
```

---

## 8. 💬 Message Labels Decoded

Here is how to read your Telegram messages:

### Market Overview Label
```
📊 NIFTY 50: 23,450  ▲ +1.1%  — BULLISH ✅
             └─LTP─┘  └─day%─┘  └─bias─┘
```

### FII/DII Flow Label
```
💰 FII: BUYING ₹9,977 Cr  ✅  [Equity]
🏛️ DII: BUYING ₹8,200 Cr  ✅  [Equity]
```

### Trading Setup Label
```
⚡ INFY   LONG | Entry: 1,820 | SL: 1,790 | T: 1,900 | R:R 2.7  [IT]
   └─sym─┘ └dir┘         └buy at┘    └exit if wrong┘  └target┘
```

### Watchlist Label
```
👁️ RELIANCE  LTP: 2,845  Entry: 2,800  +1.6% 🟢
   └─symbol─┘     └─now─┘       └─your price─┘   └─P&L─┘
```

### VIX Mood Line
```
😐 VIX: 16.2 (Normal) | 📊 Breadth: 32/50 green | 🎯 Bias: BULLISH
```

### Expert Opinion
```
🧠 Expert Opinion:
Direction confirmed by breadth (broad rally 32/50 green).
Top sectors: IT +2.1%, PHARMA +1.4% | Weak: REALTY -0.8%
Advice: Momentum favours longs. Trade IT/PHARMA setups with SL discipline.
VIX 16.2 = normal risk — standard position sizes.
```

---

## 9. ❓ FAQ

**Q: What does ₹Cr mean?**
Crore Rupees. 1 Crore = 10 million = 1,00,00,000. So ₹9,977 Cr = roughly ₹100 billion — massive amounts of money.

**Q: Why does FII data sometimes show yesterday's numbers?**
NSE publishes provisional FII/DII data with a 1-day delay. The 18:00 and 21:00 slots have updated numbers. Morning slots show the previous day's final figures.

**Q: What's the difference between Sector and Index?**
An **Index** is just a number (price level). A **Sector** is the group of companies. NIFTY IT (index) tracks the IT sector (companies like TCS, Infosys).

**Q: A trade setup shows Entry: 1,820 but stocks is at 1,845 now. Should I still buy?**
No — the setup is "stale." Entry zones are calculated at the time of the message. If price has moved significantly away from entry, the risk calculation is no longer valid.

**Q: What is Delivery %?**
When stocks are bought, some buyers take "delivery" (hold overnight) and some are just intraday traders. High delivery % (>60%) means genuine long-term buyers are accumulating — a bullish signal. Low delivery % (<25%) means mostly speculative, short-term activity.

**Q: What does 52-week High/Low mean?**
The highest and lowest price a stock traded at in the past 52 weeks (1 year):
- Near 52W High = Breakout zone — strong momentum
- Near 52W Low = Value zone — potential bounce (but also dangerous)

**Q: What is a Corporate Action?**
A company decision that affects its shares:
| Action | What Happens |
|--------|-------------|
| **Dividend** | Company pays you cash for holding shares |
| **Bonus** | Company gives you extra free shares (e.g., 1:1 = double your shares) |
| **Split** | Share price halved, you get double shares (value unchanged) |
| **Rights Issue** | Company offers you new shares at a discount |

**Q: What is Insider Trading (PIT)?**
When a company promoter (founder/owner) buys or sells their **own company's shares**, they must report it publicly. This is called PIT (Prevention of Insider Trading) disclosure. Promoters buying their own stock = strong confidence signal.

**Q: Why does the bot sometimes say "Market Closed"?**
NSE is closed on weekends, Indian public holidays (Diwali, Republic Day, etc.), and sometimes for market circuit breakers. The bot detects this and notifies you.

---

---

## 🧠 Newer terms

| Term | Meaning |
|------|---------|
| **ATR** | Average True Range - how far a stock typically moves in a day. Targets/stops are set as multiples of it. |
| **Target / Stop** | Price where an idea counts as a win / a loss. |
| **Win / Loss / Expired** | Target hit first / stop hit first / neither within 10 trading days. |
| **Smoothed hit rate** | Win rate that stays near 50% until there are enough cases, so luck cannot win. |
| **FII / DII holding %** | Share of a company owned by foreign / Indian institutions at quarter end (NSE filings). |
| **Accumulating** | An institution raised its holding by 0.15+ points and keeps rising. |
| **Persistence** | In past data, how often a rise was followed by another rise. 50% = coin flip. |

*📌 Missing a term? It might be in the message. Open an issue or ask `@your_bot /help`.*

---

## 🔎 Telegram symbols & abbreviations (quick reference)

### Colours and arrows
| Symbol | Meaning |
|--------|---------|
| 🟢🟢 / 🟢 / ⚪ / 🔴 / 🔴🔴 | Day move: **+2% or more / +0.5% to +2% / flat (-0.5% to +0.5%) / -0.5% to -2% / -2% or worse** |
| ▲ / ▼ | Pick is expected to **rise** / **fall** |
| ▓▓▓ / ░░░ | Bar charts: ▓ = positive, ░ = negative; longer = bigger move |
| 🟩 / 🟥 | Nifty-50 stocks that are up / down (10 boxes = all 50) |
| ● on `calm ──●── scared` | Where today's VIX sits between calm and scared |

### Company size
| Tag | Meaning |
|-----|---------|
| 🔵L | **Large cap** - top 100 companies (Nifty 50 + Next 50) |
| 🟡M | **Mid cap** - Nifty Midcap 50 |
| 🟠S | **Small cap** - Nifty Smallcap 50 (moves faster, riskier) |

### Trade setup labels
| Label | Meaning |
|-------|---------|
| 🌟 Premium / ⚡ Good / 💡 Low / ❌ Weak | Confidence score **70+ / 50-69 / 35-49 / below 35** |
| Entry / Target / SL | Buy (or sell) price / planned exit for profit / **S**top **L**oss, the exit if wrong |
| R:R | Reward-to-risk. 2.0 = you can gain 2 for every 1 you risk |
| Full / Half / Quarter position | Suggested size so that a stop-out loses **2% / 1% / 0.5%** of capital |
| CPR | Central Pivot Range. Narrow = trending day likely; wide = sideways |
| 🔥 / 💡 on Support/Resistance | 🔥 strong level (touched often), 💡 weaker level |
| RS +x% | **Relative strength**: how much better (+) or worse (-) a stock did than its sector |
| 52W | 52-week high/low. "Near high" = possible breakout; "near low" = possible reversal |
| Δ in options | Change in open interest since the previous check |

### Self-learning messages
| Term | Meaning |
|------|---------|
| ★ / ? in the logic table | ★ = best logic so far; ? = too few tries (under 8) to trust |
| Win% / Tries | Share of finished ideas that hit target first / how many finished |
| ATR x | Target/stop distance as a multiple of ATR (see above) |
| Logic names | *Breakout with big volume*, *Buy the dip in an uptrend*, *Oversold bounce*, *Overbought (cool-off)*, *Golden cross* (50-day average above 200-day), *Death cross* (50-day below 200-day), *Plain trend* |

### Daily picks (🌅 morning, 🕐 11:00, 🏁 close)
| Term | Meaning |
|------|---------|
| 🌅 Today's Picks | Made at the **first run of the day**, from yesterday's close + 1-year history. Reference price = that close |
| Momentum / History | Where the pick came from: strong, liquid mover vs. chart-pattern idea (has target/stop) |
| 📈 Expected to do well / 📉 Expected to be weak | Calls "up" and calls "down" - both are scored |
| ✅ / ❌ | **Right** = moved the expected way **and** beat the Nifty. Otherwise wrong |
| edge | Pick's move minus the Nifty's move, in the expected direction. Positive = we added value over just holding the index |
| 🎯 / 🛑 | The idea's target / stop was touched during the day |
| Why a pick missed | *market moved against it* (Nifty fell/rose hard), *gapped then faded* (opened strong, gave it back - chasing), *lagged the Nifty*, *stock-specific* |
| 📒 Report card | Success rate of daily picks, the 1/3/5-day watchlist check, intraday setups and swing ideas, with "what we noticed" |
| Fix applied | When the report card finds a clear pattern (e.g. picks already up 5%+ do worse), the picker ranks them lower next time |

### Freshness labels
| Label | Meaning |
|-------|---------|
| (10 Dec - latest published) | FII/DII figures are from an earlier day because NSE has not published today's yet |
| (closing data) | Run after midnight: data belongs to the previous trading day |
| "Since last check" | Only shown when the previous snapshot is from the **same** trading day |

---

## 📚 Key terms: what they are and why they matter

### Risk & price-range terms
| Term | What it is | Why it matters |
|------|-----------|----------------|
| **ATR** (Average True Range) | The average distance a stock moves in one day, over the last ~14 days (includes gaps). A stock with ATR ₹20 usually swings about ₹20 a day. | Sets **realistic targets and stops**. A stop closer than 1 ATR is hit by normal noise; a target 5 ATR away rarely arrives. The tracker tests 1.0x/1.5x/2.0x/3.0x ATR and keeps whichever has worked best. |
| **VIX** (India VIX) | The market's "fear gauge": expected Nifty swing over the next 30 days, in %. Under ~14 calm, 14-18 normal, 18-24 nervous, above 24 scared. | High VIX = bigger swings both ways, so use smaller positions and wider stops. A rising VIX on a falling market often signals more trouble. |
| **Stop-loss (SL)** | The price at which you exit a losing trade. | Caps the loss on any single idea; position size is chosen so a stop-out costs only 0.5-2% of capital. |
| **R:R** (reward-to-risk) | (Target - Entry) / (Entry - Stop). | Below 1.0 you risk more than you can gain. With R:R of 2 you can be right only 40% of the time and still profit. |
| **Edge** (daily picks) | A pick's move minus the Nifty's move, in the expected direction. | Tells whether the pick added value or just rode the market. |

### Options terms
| Term | What it is | Why it matters |
|------|-----------|----------------|
| **OI** (Open Interest) | Number of option/futures contracts still open (not yet closed). | Shows where traders have placed their bets. Rising OI with rising price = fresh buying; rising OI with falling price = fresh selling. |
| **Δ OI** | Change in OI since the previous day/check. | Shows where *new* money is going. Big Δ OI at a strike marks a level traders are defending. |
| **Call OI (resistance) / Put OI (support)** | Strikes with the most open Call / Put contracts. | Call writers defend a ceiling (resistance); put writers defend a floor (support). Price often stalls at these strikes. |
| **PCR** (Put-Call Ratio) | Total Put OI / total Call OI. Above ~1.2 = bullish (more puts written = floor beneath), below ~0.7 = bearish, between = undecided. | A quick read of crowd positioning. Extreme values can also mean the move is overdone and may reverse. |
| **Max Pain** | The strike where option buyers lose the most money at expiry. | Prices tend to drift toward it near expiry, so it is a rough magnet for expiry day. |

### Price levels
| Term | What it is | Why it matters |
|------|-----------|----------------|
| **Pivot / S1, R1** | Support and resistance levels computed from yesterday's high, low and close. | Many traders watch the same numbers, which makes them self-fulfilling reference points. |
| **CPR** (Central Pivot Range) | The band between the pivot and its two neighbouring levels. Narrow (under ~0.3%) = a trending day is likely; wide = sideways. | Helps choose between trend-following and range trading for the day. |
| **52W High / Low** | Highest / lowest price in the last 52 weeks. | Near the high = possible breakout; near the low = possible bounce **or** a falling knife. Picks near the low are penalised. |
| **RS** (Relative Strength) | A stock's % move minus its sector's % move. | A stock rising while its sector falls shows real demand; leaders often keep leading. |
| **LTP** | Last Traded Price. | The current price used for every calculation. |
| **Breadth** (e.g. 36 up / 14 down) | How many stocks in an index rose vs fell. | A rally with strong breadth is healthier than one carried by 3-4 heavyweights. |

### Money-flow terms
| Term | What it is | Why it matters |
|------|-----------|----------------|
| **FII / DII net** | Foreign / Indian institutions' buy minus sell, in ₹ Crore (Cr = 10 million). | FIIs moving the market while DIIs absorb the selling is typical; both buying = strong support. Published after the close, so morning messages show the previous day. |
| **Δ%, Cr, M, K** | % change; Crore (10,000,000); Million; Thousand (volumes). | Reading volume at a glance: 8.9Cr = 89 million shares. |
| **DXY** | The US dollar index. | A stronger dollar usually pulls money out of emerging markets and pressures gold/commodities. |
| **Brent** | Global crude oil benchmark ($/barrel). | India imports most of its oil, so high crude hurts the rupee, inflation and oil-marketing companies. |
| **MCX proxies** | Global gold/silver/crude/natural-gas futures shown as drivers of MCX (Indian commodity exchange) prices. | They lead the Indian commodity move. |

### Dividend terms (📄 Upcoming Dividends table)
| Term | What it is | Why it matters |
|------|-----------|----------------|
| **Ex-date** | The first day the share trades **without** the right to the dividend. Buy **before** it to receive the payout. | The date the table is sorted by. The price usually drops by about the dividend on this day. |
| **Record date** | The day the company checks who owns shares. Since T+1 settlement it is normally the same day as the ex-date. | Confirms the ex-date. |
| **Dividend yield** | Dividend per share / current price. A ₹4 dividend on a ₹100 stock = 4%. | Compares payouts across companies. Above **3%** for a single payout is unusually high and is highlighted on top. |
| **Interim / Final / Special** | Interim = declared during the year; Final = after the annual results, approved at the AGM; Special = one-off. | Interim and final can both occur in one year, so one payout is not the yearly yield. |
| **Amount pending** | The exchange has published the ex-date but the company has not declared the amount yet (often decided at a board meeting). | Shows as *pending* with the board-meeting date; the amount appears automatically once declared. |
| **~ est.** | The company's last paid dividend of the same kind, shown as an **estimate** for pending rows. | A guide only - the board can pay more, less or nothing. |
| **Main board** | Normal NSE/BSE listings. NSE Emerge (SME) companies are excluded using NSE's SME list. | SME stocks are illiquid and much riskier. |

### Flow check (🕐 mid-day / 🏁 close messages, built from free 5-minute candles)
| Term | What it is | Why it matters |
|------|-----------|----------------|
| **VWAP** | Volume-Weighted Average Price: the average price paid today, weighted by how much traded at each price. | Institutions benchmark against it. Price above VWAP = buyers in control today; below = sellers. "VWAP +0.8%" means price is 0.8% above it. |
| **Δ (delta proxy)** | Estimated buying minus selling volume, as a % of volume, judged by where each candle closes inside its range (near the high = buying). | Shows whether volume is backing the move. It is an **estimate** - true footprint/volume-delta needs paid tick data with bid/ask tagging. |
| **Volume profile** | How much volume traded at each price level over the last ~5 sessions. | Reveals the prices the market accepts as "fair" and where it gets stuck. |
| **POC** (Point of Control) | The single price level with the most volume. | Acts like a magnet and a support/resistance level. |
| **Value area (VAL-VAH)** | The price band holding 70% of the volume (VAL = low edge, VAH = high edge). | Price above it = breakout / strong; inside = balanced; below = weak. |
| **✓ / ✗ / ·** (Flow check) | ✓ the flow supports the pick (price on the right side of VWAP **and** delta agrees); ✗ it opposes the pick; · mixed/unclear. | The report card measures whether ✓ picks really finish right more often. It only influences anything once that is proven. |
