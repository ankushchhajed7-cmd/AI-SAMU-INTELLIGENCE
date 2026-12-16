# Phase 1 · Test Checklist (VPS पर) — v0.2.0

## दिन 0 — Install (10–20 मिनट)
- [ ] VPS पर …8433 वाला MT5 खुला और login है (नीचे कोने में connection bars हरे)
- [ ] MT5 → Tools → Options → Charts → **Max bars in chart = Unlimited** (या 100000)
- [ ] Browser में repo खोलें → `INSTALL.bat` → Download raw file → double-click
- [ ] Installer के सारे steps में **OK** दिखे, Step 7 में `← यही` वाला terminal मिला
- [ ] Step 8 में `Account …8433 (demo)` और symbol (XAUUSDm / XAUUSDc) दिखे
- [ ] आख़िर में "INSTALL POORA" दिखे
- [ ] Desktop पर **AI-SAMU** folder बना

## दिन 0 — पहली जाँच (install के 10 मिनट बाद)
- [ ] `STATUS.bat` → `mt5_connected: true`, `broker_connected: true`, `ticks_saved_since_start` बढ़ रहा है
- [ ] `last_candles` में M1 का समय 2–3 मिनट से पुराना न हो (UTC; IST = UTC + 5:30)
- [ ] `orders_blocked: 0`
- [ ] `REPORT.bat` → Candles M1/M5/M15/H1 सब में संख्या हो, `Duplicate candles: 0`

## दिन 0 — EA लगाना (5 मिनट)
- [ ] MetaEditor में `AI GOLD INTELLIGENCE EA v1.00.mq5` खोलें → **F7** → 0 errors (VPS Helper ने compile किया हो तो SamuSignal COPY tab में देखें)
- [ ] …8433 वाले MT5 में **XAUUSDc** chart खोलें → EA drag करें → Common tab: *Allow Algo Trading* ✅ → OK
- [ ] पूरा chart काला Gold Luxe dashboard बने, ऊपर `AI GOLD INTELLIGENCE · XAUUSDc`, दाएँ IST + SERVER समय
- [ ] Banner हरा: **SAB THEEK - GUARD CHALU**; पंक्ति में `...8433 DEMO · CENT (USC)`
- [ ] START = आपका balance (जैसे 10,000.00), floor = 9,500.00; DAILY LOSS / MAX DRAWDOWN bars 0%
- [ ] Tile **PYTHON LINK = OK** (collector चल रहा हो तो, 2 मिनट में)
- [ ] **CHART** बटन → candles दिखें, ऊपर-दाएँ **DASHBOARD** बटन → वापस dashboard
- [ ] **PAUSE** → banner "PAUSE - NAYE TRADE BAND", tile NAYE TRADE = BAND → **RESUME**
- [ ] **EMERGENCY STOP** एक बार → "PAKKA? PHIR DABAO" (5 s में दोबारा न दबाएँ तो कुछ नहीं होता)
- [ ] Experts tab में `[AGI] v1.00 chalu: account ...8433 DEMO, symbol XAUUSDc, currency USC (cent)`

## दिन 0 — फ़ोन (2 मिनट)
- [ ] SAMUSIGNAL AI → ऊपर **v1.50.0** → दूसरी पंक्ति में **🏛 AI Gold** बटन
- [ ] AI Gold page पर chips: `VPS ON · xx सेकंड पहले`, `MT5 ON · …8433 DEMO`, `EA GUARD ON v1.00`
- [ ] Equity / Balance MT5 जैसे ही; `cent: 10,000.00 USC = $100.00`
- [ ] Daily loss / Max drawdown bars EA dashboard जैसे
- [ ] `STATUS.bat` → `phone_push.ok: true`, `risk.source: "ea"`

## Restart test (एक बार, market खुला हो तब)
- [ ] `STOP.bat` दबाएँ → 10 मिनट रुकें
- [ ] `START.bat` दबाएँ → 2 मिनट बाद `STATUS.bat` → `recoveries` 1 या ज़्यादा
- [ ] `REPORT.bat` → Health में `recovery 1`, और ticks के gaps भर गए हों

## VPS restart test (वैकल्पिक)
- [ ] VPS restart → Remote Desktop से login → MT5 खोलें → 5 मिनट में collector खुद चालू (`STATUS.bat`)

## रोज़ (1 मिनट)
- [ ] `REPORT.bat` → `MISSING 0`, `ERROR` कम, spread सामान्य

## 5 trading दिन बाद
- [ ] `ACCEPTANCE.bat` → सारे 11 ✅ → मुझे screenshot भेजें → Phase 2 शुरू

## गड़बड़ हो तो
| दिखे | करें |
|---|---|
| `Account …xxxx … ACCOUNT_SUFFIX=8433` | सही terminal खुला रखें, `INSTALL.bat` दोबारा चलाएँ |
| `REQUIRE_DEMO=true होने से रुक गया` | 8433 demo नहीं है — मुझे बताएँ |
| `Gold symbol नहीं मिला` | MT5 Market Watch में XAUUSD दिखाएँ, या `C:\AISamu\config\.env` में `SYMBOL=` सही नाम |
| `broker से disconnected` | MT5 का internet/login देखें; जुड़ते ही data अपने-आप भर जाएगा |
| EA banner `DEMO ACCOUNT NAHI` / `GALAT ACCOUNT` | EA गलत terminal पर लगा है — …8433 वाले पर लगाएँ |
| PYTHON LINK = NAHI MILA | collector बंद है → `START.bat`; या MT5 और collector अलग Windows user में हैं |
| फ़ोन पर `Firebase HTTP 401/403` / STATUS में push error | Firebase rules में `personalfx` पर `.write: true` नहीं — मुझे बताएँ |
| फ़ोन पर "Data … मिनट पहले" पीली पट्टी | VPS पर collector / MT5 देखें (`STATUS.bat`) |
| कुछ और | `C:\AISamu\logs\collector.log` का आख़िरी हिस्सा मुझे भेजें |
