# Phase 1 · Foundation — Technical Specification (v0.2.0)

> v0.1.0 = नीचे का data collector (वैसा ही)। v0.2.0 में जो जुड़ा, वह सबसे नीचे **v0.2.0 जोड़** में है।

## लक्ष्य
Exness MT5 (demo account …8433) से Gold का live और historical data पढ़कर database में भरोसेमंद तरीके से रखना।
**सिर्फ़ पढ़ना:** इस phase में एक भी order नहीं भेजा जाएगा।

## Architecture
```
MT5 terminal (…8433 demo, पहले से चालू)
      │  MetaTrader5 Python library (attach, login नहीं)
      ▼
collector.main  ──►  Database (SQLite या PostgreSQL)  ──►  data\status.json, reports\*.txt
   ├─ mt5_link      account/demo check, symbol auto, specs, server→UTC
   ├─ history       M1/M5/M15/H1 candles (सिर्फ़ बंद candles)
   ├─ ticks         हर सेकंड bid/ask/spread
   ├─ validator     missing/duplicate candles, tick gaps, spread stats
   ├─ health        heartbeat + status.json
   ├─ backup        रोज़ backup (7 रखे)
   └─ readonly_guard  order_send / order_check बंद
```

## Safety rules (code में लागू)
| नियम | कहाँ |
|---|---|
| कोई order नहीं — `order_send`/`order_check` replace होकर error देते हैं | `readonly_guard.py` |
| Source में कोई order call नहीं — test + acceptance check | `tests/`, `acceptance.py` |
| Account का आख़िरी हिस्सा `ACCOUNT_SUFFIX` (8433) से न मिले → रुक जाता है | `mt5_link.check_account` |
| `REQUIRE_DEMO=true` → real/contest account पर नहीं चलेगा | `mt5_link.check_account` |
| Terminal में login/password कभी नहीं दिया जाता, account नहीं बदलता | `mt5_link.connect` |
| Password सिर्फ़ VPS की `config\.env` में (GitHub पर नहीं, सिर्फ़ उसी user को पढ़ने की अनुमति) | installer |

## Data rules
- **Symbol:** `SYMBOL=auto` → XAUUSDc, XAUUSDm, XAUUSD, GOLD में से जो broker पर हो। Specs हमेशा MT5 से पढ़ी जाती हैं, कुछ भी hardcode नहीं।
- **समय:** सब UTC में। Broker server का offset live tick से पता किया जाता है (15 मिनट पर round), या `.env` में fix किया जा सकता है।
- **Candles:** सिर्फ़ बंद हो चुके candles save होते हैं। Primary key (symbol, timeframe, bar_time) होने से duplicate संभव ही नहीं। OHLC की जाँच (high ≥ open/close ≥ low) होती है।
- **Ticks:** cursor = आख़िरी saved `time_msc`, और cursor तभी आगे बढ़ता है जब data save हो जाए। Restart पर MT5 से बीच के ticks माँगकर भरे जाते हैं (1-1 घंटे के हिस्सों में)।
- **Missing candles:** हर 15 मिनट, पिछले 7 दिन जाँचे जाते हैं:
  - `weekend` या `daily_break` → सामान्य, market बंद था
  - बाकी gap → MT5 से दोबारा माँगा जाता है → `recovered`
  - MT5 के पास भी नहीं → `no_broker_data`
  - हमारे पास ticks थे पर candle नहीं → `missing` (असली गड़बड़)
- **Spread:** हर tick पर spread (points) save होता है। Alert तब, जब spread पिछले 24 घंटे के median के 3 गुने से ऊपर जाए (या `SPREAD_ALERT_POINTS`)।
- **Retention:** ticks 30 दिन रखे जाते हैं, candles हमेशा। Backup रोज़, आख़िरी 7 रखे जाते हैं।

## Recovery
| क्या हुआ | collector क्या करता है |
|---|---|
| MT5 broker से disconnect | WARN लिखता है, इंतज़ार करता है; जुड़ते ही छूटे ticks/candles भरकर `recovery` event लिखता है |
| MT5 terminal बंद / Python error | 5→10→30→60→120 सेकंड backoff से फिर जुड़ता है |
| Database error | connection बंद करके फिर जोड़ता है; cursor पीछे रहने से data खोता नहीं |
| VPS restart / collector crash | Task Scheduler login पर और हर 5 मिनट चालू करता है; single-instance lock से दो copy नहीं चलतीं |

## Database (Phase 1 में बनीं)
`raw_ticks, candles, symbol_specs, market_features, ai_signals, trades, risk_logs, news_events, collector_health, model_versions` (master prompt की 10 tables) + `data_gaps` + `schema_version`।
Phase 1 सिर्फ़ इनमें लिखता है: raw_ticks, candles, symbol_specs, collector_health, data_gaps। बाकी tables अगले phases के लिए खाली रहेंगी।
दोनों databases के लिए schema: `sql/postgres/001_schema.sql`, `sql/sqlite/001_schema.sql`।

## Acceptance Criteria (`ACCEPTANCE.bat`)
1. Account …8433 और demo है
2. Symbol और broker specs save हैं
3. History: M1 ≥ 20,000 · M5 ≥ 5,000 · M15 ≥ 2,000 · H1 ≥ 1,000 candles
4. Duplicate candles = 0, duplicate ticks = 0
5. कम से कम 5 trading दिन ticks (हर दिन 5,000 से ज़्यादा), और market खुले में बिना वजह tick gaps कुल 30 मिनट से कम
6. पिछले 7 दिन में `missing` candle gaps = 0
7. कम से कम 1 `recovery` event (restart test)
8. 0 order: source में कोई order call नहीं, और blocked attempts = 0

सारे ✅ हों तभी Phase 2 शुरू होगा।

## Known limitations
- Tick history की recovery उतनी ही हो सकती है जितना MT5 terminal/broker देता है। बहुत लंबे बंद (कई दिन) के बाद पुराने ticks शायद न मिलें; candles हमेशा भर जाते हैं।
- M1 history की गहराई terminal की "Max bars in chart" setting पर निर्भर है (Tools → Options → Charts)। 60 दिन के लिए 100000 या "Unlimited" रखें।
- Python MT5 library उसी Windows user session में चलती है जिसमें terminal है। VPS पर उस user का login रहना चाहिए (Remote Desktop बंद करने से कुछ नहीं होता; Sign out करने से collector रुक जाता है)।
- Weekend/daily-break की पहचान UTC घंटों के अंदाज़े पर है; holiday के दिन `no_broker_data` दिख सकता है, जो सामान्य है।
- Collector से पहले MT5 terminal चालू होना चाहिए; terminal को अपने-आप खोलना इस phase में नहीं है।


---

## v0.2.0 जोड़ (16-12-2026) — account / risk / EA guard / फ़ोन

```
MT5 terminal (…8433 demo)
  ├─ AI GOLD INTELLIGENCE EA v1.00 (chart पर)
  │     local guard: daily loss 3%, max DD 5%, EMERGENCY, PAUSE   ← Python बंद हो तब भी
  │     लिखता है  Common\Files\AISamu\ea_status_8433.json   (हर 5 s)
  │     पढ़ता है  Common\Files\AISamu\py_heartbeat_8433.json
  └─ MetaTrader5 Python library (सिर्फ़ पढ़ना)
        ▼
collector (हर 15 s) ── account.py ── riskcalc.py ── SQLite: account_snapshots, account_days, risk_logs
        │                  └─ ea_link.py (EA status पढ़ना, heartbeat लिखना)
        └─ publisher.py (हर 30 s) ──► Firebase /personalfx/aigold/8433 ──► फ़ोन: SAMUSIGNAL AI → 🏛 AI Gold
```

### Risk नियम (Python `riskcalc.py` = EA, एक जैसे)
| | हिसाब | सीमा | क्या होता है |
|---|---|---|---|
| Daily loss | (दिन शुरू equity − equity) ÷ दिन शुरू equity | 3% | आज (server दिन) नए trades बंद, खुले अपने SL/TP पर; अगले server दिन अपने-आप चालू |
| Max DD | (start balance − equity) ÷ start balance | 5% (10,000 → 9,500) | EA अपने magic (26121600–699) के सब trades बंद करता है (हर 2 s दोबारा, हर नतीजा check), रुकता है, RESET (2 बार) तक |
| WARN | किसी सीमा का 80% | | सिर्फ़ चेतावनी |
| EMERGENCY | EA पर बटन (2 बार) | | अपने trades बंद + रुकना |
- Float की गड़बड़ी (3 × 0.8 = 2.4000000000000004) से बचने को दोनों तरफ़ EPS 1e-6
- EA की गिनती पर भरोसा पहले (status file ≤ 120 s पुरानी हो तो); EA बंद हो तो Python खुद गिनता है और फ़ोन पर "EA बंद — सिर्फ़ गिन रहा है" दिखता है
- EA की दिन शुरू equity, start balance, daily stop, halt, pause — MT5 GlobalVariables में (restart के बाद याद)
- गलत account / demo नहीं / symbol नहीं → EA कुछ नहीं करता (state NOT_DEMO / WRONG_ACCOUNT / NO_SYMBOL)

### Realized P/L
`history_deals_get` से, सिर्फ़ BUY/SELL deals (profit + swap + commission + fee) — जमा/निकासी नहीं। आज / हफ़्ता (सोमवार) / महीना, server time से।

### फ़ोन payload (`schema: 1`)
`at` (ms), `v`, `vps`, `mt5 {ok, acct(last4), type, symbol}`, `acct {cur, cent, bal, eq, fl, ml, pos, own}`, `pl {day, week, month, …}`, `risk {state, allow_new, src, day_eq, start, floor, dl, dl_lim, dd, dd_lim}`, `ea {ok, age, v, spread, halt}`, `eq24` (48 points)।
MT5 बंद हो तो भी हर 30 s `mt5: {ok: false}` जाता है (फ़ोन पहचान सके कि VPS ज़िंदा है)। पूरा account number कभी नहीं।
