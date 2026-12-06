# AI-SAMU-INTELLIGENCE

Gold (XAUUSD) के लिए AI trading system। इसे phase-by-phase बनाया जा रहा है, और हर phase का test pass होने पर ही अगला शुरू होगा।
Testing सिर्फ़ VPS पर, Exness **demo** account …8433 पर होगी।

| Phase | क्या | Status |
|---|---|---|
| **1** | Market Data Collection (read-only) | ✅ बना, VPS test बाकी |
| 2 | Market Intelligence (trend, liquidity, structure, momentum, volatility, news) | — |
| 3 | 6 Strategies + selection | — |
| 4 | EA + Risk Guard (Gold Luxe dashboard) | — |
| 5 | Backend API (FastAPI) | — |
| 6 | AI GOLD page (SAMUSIGNAL-AI app में) | — |
| 7 | Testing (Backtest Lab, paper, demo) | — |
| 8 | Live (मंज़ूरी के बाद) | — |

## VPS पर install (Phase 1)
1. …8433 वाला MT5 खुला और login रखें।
2. VPS के browser में यह repo खोलें → **INSTALL.bat** → *Download raw file* → double-click करें।
3. Installer अपने-आप ये काम करेगा:
   - RAM देखकर database चुनेगा (4 GB+ हो तो PostgreSQL, वरना SQLite)
   - Python install करेगा
   - …8433 वाला terminal ढूँढेगा
   - Collector को 24×7 auto-start पर लगाएगा
4. Desktop → **AI-SAMU** folder में ये buttons मिलेंगे: `STATUS` · `REPORT` · `ACCEPTANCE` · `START` · `STOP` · `UPDATE`

GitHub के `main` पर नया code आते ही VPS 30 मिनट के अंदर खुद update हो जाता है।

📄 [Technical spec](docs/PHASE1_SPEC.md) · ✅ [Test checklist](docs/TEST_CHECKLIST.md) · 🗂 [STATE.md](STATE.md)

## Developer
```
python -m pytest -q tests        # नकली MT5 से पूरा flow test (Linux/Windows)
python -m collector.main         # collector
python -m collector.report       # Data Health Report
python -m collector.acceptance   # Phase 1 acceptance
```
