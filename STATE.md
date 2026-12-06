# STATE — AI-SAMU-INTELLIGENCE

_आख़िरी update: 06-12-2026 · v0.1.1_

## Version history
| Version | तारीख़ | क्या बदला |
|---|---|---|
| 0.1.1 | 06-12-2026 | Ticks 90 की जगह 30 दिन रखे जाएँगे (VPS पर C: में सिर्फ़ 2.6 GB खाली, RAM 2.5 GB, 7 MT5 चालू) |
| 0.1.0 | 06-12-2026 | Phase 1: read-only data collector, SQLite/PostgreSQL schema (10 tables + data_gaps), VPS installer, auto-start, auto-update, health report, acceptance test, 13 tests |

## तय फ़ैसले
- Plan final: 06-12-2026 ([Whiteboard](https://claude.ai/artifact/9qDakG63cLGu1Npo1mptnm))
- Instrument: Gold, symbol auto (XAUUSDc / XAUUSDm / XAUUSD / GOLD); specs हमेशा MT5 से पढ़ी जाती हैं
- Testing सिर्फ़ VPS पर, Exness **demo** account …8433 पर। Live cent account पर कोई test नहीं होगा। Live सिर्फ़ Phase 8 में, मंज़ूरी के बाद।
- Database: installer RAM देखकर चुनेगा (≥4 GB RAM और ≥15 GB disk हो तो PostgreSQL, वरना SQLite)
- फ़ोन app: नया AI GOLD page SAMUSIGNAL-AI repo में बनेगा (Phase 6), इस repo में नहीं
- हर strategy का backtest SAMU-BACKTEST-LAB में होगा
- EA (Phase 4) में full-screen Gold Luxe dashboard होगा, और demo-only guard रहेगा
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
| BACKUP_KEEP | 7 | |

## VPS पर
- `C:\AISamu\app` (code) · `config` · `data` · `logs` · `reports` · `venv`
- Task Scheduler: **AISamu-Collector** (login पर और हर 5 मिनट), **AISamu-Updater** (हर 30 मिनट GitHub main से)
- Desktop\AI-SAMU: STATUS, REPORT, ACCEPTANCE, START, STOP, UPDATE

## बाकी काम (Pending)
- [ ] VPS पर C: में कम से कम 5 GB खाली करना (पहली बार install C: की कमी से रुका था)
- [ ] VPS पर INSTALL.bat चलाना (Ankush)
- [ ] 7008 copy account हटाना (Ankush, manual)
- [ ] Restart test
- [ ] 5 trading दिन data → ACCEPTANCE.bat → सारे ✅
- [ ] फिर Phase 2: Market Intelligence

## Phase 1 acceptance status
अभी pending है (VPS पर install नहीं हुआ)।
