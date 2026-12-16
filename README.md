# AI-SAMU-INTELLIGENCE

Gold (XAUUSD) के लिए AI trading system। इसे phase-by-phase बनाया जा रहा है, और हर phase का test pass होने पर ही अगला शुरू होगा।
Testing सिर्फ़ VPS पर, Exness **demo** account …8433 पर होगी।

| Phase | क्या | Status |
|---|---|---|
| **1** | Foundation: data collector + account/risk निगरानी + **EA guard** (daily loss 3%, max DD 5%) + फ़ोन का AI GOLD page (सिर्फ़ देखना) | ✅ v0.2.0 बना, VPS test बाकी |
| 2 | Fixed Strategy + Risk साथ में (EA से trade, Hedge Ladder शुरू में बंद) | — |
| 3 | AI Signals (6 agents) — paper mode | — |
| 4 | Demo …8433 पर forward test | — |
| 5 | Live — सिर्फ़ आपके OK के बाद | — |

Plan: [Whiteboard](https://claude.ai/artifact/TNLmuH87u3eVi6MFD1A4Tt) (16-12-2026 को final)

## तीन हिस्से
| हिस्सा | कहाँ | काम |
|---|---|---|
| Python collector | VPS `C:\AISamu` (यह repo) | MT5 से data + account पढ़ना, SQLite, risk गिनना, फ़ोन को Firebase push |
| **AI GOLD INTELLIGENCE EA v1.00** | `ea/` (और samusignal `vps-ea/` से VPS Helper) | local सुरक्षा (Python बंद हो तब भी), Gold Luxe dashboard, status file |
| AI GOLD page | SAMUSIGNAL-AI app → 🏛 AI Gold | balance / equity / P&L / risk — सिर्फ़ देखना |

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
python -m pytest -q tests        # नकली MT5 से पूरा flow test (Linux/Windows) — 29 tests
python -m collector.main         # collector
python -m collector.report       # Data Health Report
python -m collector.acceptance   # Phase 1 acceptance
```
