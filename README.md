# Swing Trading Assistant

Personal swing trading assistant for Indian equities (NSE). Scans ~50 stocks daily, applies deterministic rules, uses Gemini LLM for sanity checks, sends 0-3 trade suggestions via Telegram.

**The system never places orders.** You execute manually in your broker app.

---

## Architecture

```
stockanalyser/
├── src/
│   ├── data/          # Angel One API, CSV storage
│   ├── indicators/    # EMA, RSI, MACD, Bollinger, ADX, etc.
│   ├── strategy/      # Screening gates, trade planning
│   ├── analysis/      # LLM, news, sector, scoring
│   └── utils/         # Telegram notifications
├── config/            # watchlist.txt, rules.yaml
├── data/              # CSV files (runtime)
├── run_daily.py       # Main daily script
└── run_weekly.py      # Weekly performance digest
```

---

## Daily Flow

```
16:15 IST - GitHub Actions triggers run_daily.py
│
├─ 1. AUTH - Angel One SmartAPI (TOTP, retry x3)
│
├─ 2. HOLIDAY CHECK - No bar for today? Exit silently
│
├─ 3. FETCH DATA - 50 stocks x 400 days history
│   └─ Quarantine any stock that moved >20% (split/bonus)
│
├─ 4. MARKET DATA - NIFTY 50 + sector indices
│
├─ 5. GATE 1 - NIFTY above 200 EMA?
│   └─ NO = "Bearish, no trades" → Telegram → Exit
│
├─ 6. GATES 2-4 - For each stock:
│   ├─ Gate 2: Price > 50, Turnover > 10Cr, 200 bars
│   ├─ Gate 3: Uptrend, RSI 40-65, pullback 1-8%, ADX > 20
│   └─ Gate 4: Risk/reward >= 2.0, position size valid
│
├─ 7. EARNINGS CHECK - Skip if results in <10 days
│
├─ 8. NEWS ANALYSIS - Gemini reads NSE announcements + web
│   └─ Negative news = SKIP
│
├─ 9. LLM ANALYSIS - Gemini reviews each survivor
│   ├─ Can only VETO (never promote)
│   └─ Returns: thesis, invalidation point, flags
│
├─ 10. LOG - Write ALL candidates to suggestions.csv
│
├─ 11. SCORE - Grade suggestions from 10/20 days ago
│
├─ 12. TELEGRAM - Send trade suggestions
│
└─ 13. GIT COMMIT - Push updated CSVs
```

---

## Screening Gates

### Gate 1: Market Regime
- NIFTY 50 must be above its 200 EMA
- If not, entire system shuts down for the day

### Gate 2: Eligibility
- Price > 50
- 20-day avg turnover > 10 crore
- At least 200 days of history
- Not in quarantine

### Gate 3: Setup Quality
- Close > EMA50 > EMA200 (uptrend)
- 3-month relative strength vs NIFTY > 1.0
- RSI(14) between 40-65
- Price 1-8% below 20-day high (pullback, not spike)
- ADX > 20 (trend has strength)
- MACD histogram positive or turning positive
- Bollinger %B between 0.05-0.95
- Volume > 50% of 20-day average
- Price structure shows higher highs or higher lows

### Gate 4: Trade Viability
- Risk-reward ratio >= 2.0
- Position size >= 1 share

### Gate 5: Advanced Quality (scoring)
- Squeeze detection (volatility contraction)
- Stochastic RSI position
- Williams %R position
- CCI position
- ATR contraction
- Sector strength check

### Gate 6: LLM Sanity Check
- Gemini reviews each survivor
- Can only downgrade TAKE to SKIP
- Checks: earnings, distribution, data inconsistencies

---

## Indicators

| Indicator | Purpose | Match |
|-----------|---------|-------|
| EMA 20/50/200 | Trend | TradingView |
| RSI 14 | Momentum | Wilder's smoothing |
| MACD | Momentum | TradingView default |
| ADX | Trend strength | TradingView |
| Bollinger Bands | Volatility | TradingView |
| Stochastic RSI | Timing | TradingView |
| ATR 14 | Stop placement | Wilder's smoothing |
| OBV | Volume trend | Standard |
| Williams %R | Overbought/oversold | Standard |
| CCI | Cycle | Standard |

---

## Configuration

All thresholds in `config/rules.yaml`:

```yaml
version: v2

account:
  size: 100000          # Starting capital
  risk_per_trade_pct: 0.01  # 1% risk per trade

gate3_setup:
  rsi_min: 40
  rsi_max: 65
  pullback_min_pct: 1
  pullback_max_pct: 8
  min_adx: 20

gate4_viability:
  min_rr: 2.0
  atr_multiple: 1.5
```

Bump `version` whenever thresholds change to keep cohorts comparable.

---

## Telegram Output Format

```
TATAMOTORS  Rs 982.35

Buy between 975 and 990
Sell if it falls to 940
Sell if it reaches 1080

Risking Rs 42/share to make Rs 98. About 1 risked per 2.3 earned.
Buy 23 shares. Worst case loss Rs 1,000 (1% of capital).

Why: it climbed for two months, then went quiet for eight days
without giving up ground. Volume dried up during the pause.

Wrong if: it closes below 940 on heavy volume.

---
Scanned 50 symbols. 3 quarantined.
```

---

## Data Files

| File | Purpose |
|------|---------|
| `data/prices.csv` | Daily OHLCV, append-only |
| `data/suggestions.csv` | All candidates (TAKE + SKIP) |
| `data/outcomes.csv` | Graded results |
| `data/quarantine.csv` | Excluded symbols |
| `data/instruments.csv` | Symbol to Angel One token mapping |

---

## Deployment Steps

### 1. Prerequisites

- Angel One demat account (keep zero balance - data pipe only)
- Gemini API key (free tier)
- Telegram bot (via @BotFather)
- GitHub account

### 2. Get API Keys

**Angel One SmartAPI:**
1. Login to angelone.in
2. Go to SmartAPI section
3. Generate API key
4. Note: Client code, MPIN, TOTP secret

**Gemini:**
1. Go to ai.google.dev
2. Get free API key

**Telegram:**
1. Message @BotFather on Telegram
2. Create bot, get token
3. Message your bot, get chat ID via api.telegram.org/bot<TOKEN>/getUpdates

### 3. Setup Repository

```bash
# Clone or create private repo
git clone <your-repo-url>
cd stockanalyser

# Install dependencies
pip install -r requirements.txt
```

### 4. Configure Secrets

Go to GitHub repo → Settings → Secrets → Actions → New repository secret:

```
ANGEL_API_KEY=your_api_key
ANGEL_CLIENT_CODE=your_client_code
ANGEL_MPIN=your_mpin
ANGEL_TOTP_SECRET=your_totp_secret
GEMINI_API_KEY=your_gemini_key
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

### 5. Initial Data Load

```bash
# Test locally first
export ANGEL_API_KEY=xxx
export ANGEL_CLIENT_CODE=xxx
export ANGEL_MPIN=xxx
export ANGEL_TOTP_SECRET=xxx

# Run backfill via GitHub Actions
# Go to Actions → Backfill History → Run workflow
# Set start_date: 2024-01-01
# Set end_date: today
```

### 6. Verify

```bash
# Test the pipeline locally
python run_daily.py

# Check Telegram message arrives
# Check data/*.csv files created
```

### 7. Enable Automation

The workflows run automatically:
- `daily.yml`: Weekdays at 16:15 IST
- `weekly.yml`: Sundays at 09:00 IST

Push to main branch to activate.

---

## Error Handling

| Condition | Behavior |
|-----------|----------|
| Auth fails after 3 retries | Fail loudly, exit non-zero |
| Single symbol fetch fails | Log, skip, continue |
| No new bar for today | Exit 0 silently (holiday) |
| Symbol moved >20% | Quarantine, exclude |
| NIFTY below 200 EMA | Notify one line, exit 0 |
| LLM malformed JSON | Retry once, then SKIP |
| Zero candidates | Send "scanned N, nothing today" |

**Never fall back to stale data.** A missing run is obvious. A wrong run costs money.

---

## Expected Funnel

Typical day:
```
50 stocks scanned
  → 40 pass gate 2 (eligibility)
    → 8 pass gate 3 (setup)
      → 4 pass gate 4 (viability)
        → 2 survive LLM
          → 1 suggestion sent
```

Zero suggestions is a normal, correct outcome.

---

## Weekly Digest

Sundays at 09:00 IST, receive:

```
Weekly Performance Report

Last 30 days
Suggested: 11
Wins: 5  avg +8.2%
Losses: 4  avg -3.9%
Drifted: 2
Net: +Rs 2,540 on Rs 1,00,000
Hit rate: 55%   Realised RR: 2.1

Gate Stats
LLM vetoed: 3
Rejected at gate 4: 47

Stop Distance Check
avg max_adverse: -1.8%
avg stop distance: -4.3%
-> stops may be wider than necessary
```

---

## Cost

| Service | Free Tier | Usage |
|---------|-----------|-------|
| GitHub Actions | 2,000 min/month | ~35 min/month |
| Angel One SmartAPI | Unlimited | Read-only |
| Gemini API | 3 calls/day | 1-5 calls/day |
| Telegram Bot | Unlimited | 1-2 messages/day |
| **Total** | **$0** | |

---

## Next Steps

### Phase 1: Deploy (Week 1)
- [ ] Get Angel One API credentials
- [ ] Get Gemini API key
- [ ] Create Telegram bot
- [ ] Create private GitHub repo
- [ ] Add secrets
- [ ] Run backfill for 2 years history
- [ ] Test locally

### Phase 2: Validate (Weeks 2-3)
- [ ] Run daily, check Telegram messages
- [ ] Compare indicators with TradingView
- [ ] Verify RSI matches exactly (within 0.1)
- [ ] Check stop/target calculations manually
- [ ] Paper trade the suggestions

### Phase 3: Tune (Month 2)
- [ ] Review `data/suggestions.csv`
- [ ] Check `data/outcomes.csv` for graded results
- [ ] Adjust thresholds in `rules.yaml`
- [ ] Bump version when changing thresholds

### Phase 4: Optimize (Month 3+)
- [ ] Analyze win rate vs avg win/loss
- [ ] Check max_adverse vs stop distance
- [ ] Add more sectors to watchlist
- [ ] Consider adding NSE 500 stocks

---

## Do Not Build

- Order placement or broker execution
- Intraday or tick data
- Web dashboard or UI
- Backtesting (journal is the measurement)
- Sentiment scoring across news feeds
- Any code where LLM can promote candidates

---

## Key Rules

1. Every number computed in Python, LLM never does arithmetic
2. LLM can only reject, never promote
3. Log rejected candidates, not just accepted
4. Zero suggestions is correct, not a bug
5. Match TradingView indicators exactly
6. Never fall back to stale data
7. No order placement, anywhere
