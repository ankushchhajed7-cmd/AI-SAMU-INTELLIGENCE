# STATE — AI-SAMU-INTELLIGENCE

_आख़िरी update: 16-12-2026 · v0.2.0_

## Version history
| Version | तारीख़ | क्या बदला |
|---|---|---|
| 0.2.0 | 16-12-2026 | नए plan का Phase 1: account निगरानी (balance/equity/positions, आज-हफ़्ता-महीना realized P/L), daily loss 3% + max DD 5% हिसाब (`riskcalc.py`, EA जैसा), EA bridge (`ea_link.py`: EA status पढ़ना + Python heartbeat), फ़ोन के लिए Firebase push (`publisher.py`, `personalfx/aigold/<last4>`), SQLite `002_account.sql` (account_snapshots, account_days, system_settings), acceptance में 3 नए check (9–11), BACKUP_KEEP 7→2 और installer की disk सीमा 3→1.5 GB (VPS पर 2.6 GB खाली), **AI GOLD INTELLIGENCE EA v1.00** (local guard + Gold Luxe dashboard), 29 tests |
| 0.1.1 | 06-12-2026 | Ticks 90 की जगह 30 दिन रखे जाएँगे (VPS पर C: में सिर्फ़ 2.6 GB खाली, RAM 2.5 GB, 7 MT5 चालू) |
| 0.1.0 | 06-12-2026 | Phase 1: read-only data collector, SQLite/PostgreSQL schema (10 tables + data_gaps), VPS installer, auto-start, auto-update, health report, acceptance test, 13 tests |

## तय फ़ैसले
- Plan final: 16-12-2026 ([Whiteboard](https://claude.ai/artifact/TNLmuH87u3eVi6MFD1A4Tt)); पुराना 06-12 plan ([Whiteboard](https://claude.ai/artifact/9qDakG63cLGu1Npo1mptnm)) अब नहीं चलता
- Phases (नया): 1 Foundation (data + account/risk + EA guard + फ़ोन page सिर्फ़ देखना) → 2 Fixed Strategy + Risk → 3 AI signals paper → 4 demo forward → 5 live (मंज़ूरी के बाद)
- "पुराना काम नए सिरे से आगे": v0.1.1 का collector (tested) रखा, उसी पर नया Phase 1 बना
- Instrument: Gold, symbol auto (XAUUSDc / XAUUSDm / XAUUSD / GOLD); specs हमेशा MT5 से
- Testing सिर्फ़ VPS पर, Exness **demo** …8433 पर। Live cent account पर कोई test नहीं।
- Risk (10,000 USC खाते पर): **daily loss 3%** = दिन (server) शुरू की equity का 3% → आज नए trade बंद, खुले अपने SL/TP पर · **max DD 5%** = start balance (10,000) से → equity 9,500 पर EA अपने सब trades बंद करके रुकता है, फ़ोन पर alert
- Hedge Ladder (PERSONAL FX v10.97) शुरू में बंद — 7 नियम लिखित में तय होने के बाद ही
- Database: SQLite (VPS: RAM 2.5 GB, C: 2.6 GB खाली, 7 MT5)। Postgres/Redis/FastAPI अभी नहीं
- फ़ोन: AI GOLD page SAMUSIGNAL-AI app में (Flutter नहीं)। Firebase forexdiagnosis, node `personalfx/aigold`
- EA ↔ Python: MT5 `Common\Files\AISamu` की files (कोई DLL / WebRequest नहीं)। Phase 1 में कोई trade command नहीं जाता
- AI GOLD के अपने trades: magic 26121600–26121699। EA दूसरे EA / हाथ के trades कभी बंद नहीं करता
- हर strategy का backtest SAMU-BACKTEST-LAB में
- 7008 वाला copy-trading slave account VPS से हटेगा (manual)

## Settings (`C:\AISamu\config\.env`)
| Key | Default | मतलब |
|---|---|---|
| DB_BACKEND | auto→sqlite/postgres | database |
| ACCOUNT_SUFFIX | 8433 | सिर्फ़ इस account पर चलेगा |
| REQUIRE_DEMO | true | सिर्फ़ demo account |
| SYMBOL | auto | gold symbol |
| TIMEFRAMES | M1,M5,M15,H1 | |
| HISTORY_DAYS_M1 / OTHER | 60 / 365 | पहली बार कितना इतिहास |
| TICK_POLL_SEC | 1 | |
| VALIDATE_EVERY_MIN | 15 | gaps की जाँच |
| TICK_GAP_ALERT_SEC | 180 | market खुले में tick न आए तो WARN |
| SPREAD_ALERT_POINTS | 0 (auto = median × 3) | |
| SERVER_UTC_OFFSET_MIN | auto | |
| TICK_RETENTION_DAYS | 30 (VPS disk छोटी है) | |
| BACKUP_KEEP | 2 | हर backup पूरे DB जितना |
| DAILY_LOSS_PCT / MAX_DD_PCT | 3 / 5 | EA के inputs भी यही |
| START_BALANCE | 0 = auto | EA की start balance; EA बंद हो तो पहली बार का balance |
| WARN_AT_PCT_OF_LIMIT | 80 | |
| MAGIC_BASE | 26121600 | अपने trades: +0 … +99 |
| ACCOUNT_SEC / SNAPSHOT_SAVE_SEC | 15 / 60 | |
| EA_STATUS_DIR / EA_STALE_SEC | auto / 120 | |
| PUSH_ENABLED / FB_NODE / PUSH_SEC | true / personalfx/aigold / 30 | |

## EA inputs (AI GOLD INTELLIGENCE EA v1.00)
| Input | Default |
|---|---|
| Require_Demo / Account_Suffix | true / 8433 |
| Daily_Loss_Pct / Max_DD_Pct / Warn_At_Pct | 3 / 5 / 80 |
| Start_Balance | 0 (auto, GlobalVariable में याद; RESET पर नया) |
| Magic_Base / Close_Own_On_MaxDD / Close_Slippage_Pts | 26121600 / true / 300 |
| Status_Every_Sec / Python_Stale_Sec | 5 / 120 |
| ShowPanel / HideChart / TextScale / MinFontSize | true / true / 1.0 / 9 |

## VPS पर
- `C:\AISamu\app` (code) · `config` · `data` · `logs` · `reports` · `venv`
- Task Scheduler: **AISamu-Collector** (login पर और हर 5 मिनट), **AISamu-Updater** (हर 30 मिनट GitHub main से)
- Desktop\AI-SAMU: STATUS, REPORT, ACCEPTANCE, START, STOP, UPDATE

## बाकी काम (Pending)
- [ ] VPS पर C: में कम से कम 1.5 GB खाली (अभी 2.6 GB — चलेगा; 4 GB+ बेहतर)
- [ ] VPS पर INSTALL.bat चलाना (Ankush) — v0.2.0
- [ ] …8433 वाले MT5 में XAUUSDc chart पर **AI GOLD INTELLIGENCE EA v1.00** लगाना (Algo Trading ON)
- [ ] फ़ोन: SAMUSIGNAL AI → 🏛 AI Gold में data आए (अगर "HTTP 401/403" दिखे तो Firebase rules में `personalfx` पर write)
- [ ] 7008 copy account हटाना (Ankush, manual)
- [ ] Restart test
- [ ] 5 trading दिन data → ACCEPTANCE.bat → सारे ✅
- [ ] ACCEPTANCE.bat → 11 ✅ → फिर Phase 2: Fixed Strategy + Risk

## Phase 1 acceptance status
अभी pending है (VPS पर install नहीं हुआ)। Checks: 1–8 पुराने (data) + 9 account निगरानी, 10 EA guard ↔ Python, 11 फ़ोन push।

## पता सीमाएँ (v0.2.0)
- EA यहाँ compile नहीं हो सका (Linux) — MetaEditor में F7; error आए तो मुझे भेजें
- Firebase rules: `personalfx` पर write पहले से खुला माना है (app वहीं orders लिखता है)। न हो तो push 401/403 दिखाएगा
- Firebase data कोई भी पढ़ सकता है जिसके पास URL है (rules खुले हैं) — इसमें सिर्फ़ balance/equity और account के आख़िरी 4 अंक हैं, कोई password नहीं
- balance जमा/निकासी पर: daily loss पर असर नहीं, पर DD की start balance पुरानी रहती है → EA पर RESET (2 बार) से नई
- Python सिर्फ़ गिनता है; trade बंद करने का काम सिर्फ़ EA करता है। EA बंद = सुरक्षा सिर्फ़ निगरानी
