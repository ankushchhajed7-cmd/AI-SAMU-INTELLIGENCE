# Phase 1 · Test Checklist (VPS पर)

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

## Restart test (एक बार, market खुला हो तब)
- [ ] `STOP.bat` दबाएँ → 10 मिनट रुकें
- [ ] `START.bat` दबाएँ → 2 मिनट बाद `STATUS.bat` → `recoveries` 1 या ज़्यादा
- [ ] `REPORT.bat` → Health में `recovery 1`, और ticks के gaps भर गए हों

## VPS restart test (वैकल्पिक)
- [ ] VPS restart → Remote Desktop से login → MT5 खोलें → 5 मिनट में collector खुद चालू (`STATUS.bat`)

## रोज़ (1 मिनट)
- [ ] `REPORT.bat` → `MISSING 0`, `ERROR` कम, spread सामान्य

## 5 trading दिन बाद
- [ ] `ACCEPTANCE.bat` → सारे 8 ✅ → मुझे screenshot भेजें → Phase 2 शुरू

## गड़बड़ हो तो
| दिखे | करें |
|---|---|
| `Account …xxxx … ACCOUNT_SUFFIX=8433` | सही terminal खुला रखें, `INSTALL.bat` दोबारा चलाएँ |
| `REQUIRE_DEMO=true होने से रुक गया` | 8433 demo नहीं है — मुझे बताएँ |
| `Gold symbol नहीं मिला` | MT5 Market Watch में XAUUSD दिखाएँ, या `C:\AISamu\config\.env` में `SYMBOL=` सही नाम |
| `broker से disconnected` | MT5 का internet/login देखें; जुड़ते ही data अपने-आप भर जाएगा |
| कुछ और | `C:\AISamu\logs\collector.log` का आख़िरी हिस्सा मुझे भेजें |
