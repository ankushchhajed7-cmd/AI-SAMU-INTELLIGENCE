//+------------------------------------------------------------------+
//|                              AI GOLD INTELLIGENCE EA v1.00.mq5     |
//|                              Ankush New Vision                     |
//|                                                                    |
//|  PHASE 1 = GUARD + DATA. Yeh EA KOI NAYA TRADE NAHI kholta.        |
//|                                                                    |
//|  KAAM:                                                             |
//|   1) Gold symbol khud dhoondhta hai (XAUUSDc / XAUUSDm / XAUUSD /  |
//|      GOLD / koi bhi XAUUSD...) aur broker ki specs MT5 se padhta   |
//|      hai (digits, tick size/value, lot min/step, contract).        |
//|      Cent account (USC) pehchaanta hai - 10,000 USC != $10,000.    |
//|   2) LOCAL SURAKSHA (Python / VPS band ho tab bhi chalti hai):     |
//|      - Daily loss: din shuru ki equity ka Daily_Loss_Pct (3%)      |
//|        -> aaj naye trade band (khule trade apne SL/TP par).        |
//|      - Max DD: start balance se Max_DD_Pct (5%) neeche ->          |
//|        is EA ke magic wale saare trade band + EA ruk jata hai,     |
//|        RESET (2 baar dabao) tak.                                   |
//|      - EMERGENCY STOP button (2 baar dabao): apne trade band + ruk.|
//|      - PAUSE: naye trade band (Phase 2 se kaam aayega).            |
//|      "Apne trade" = magic Magic_Base ... Magic_Base+99. Doosre EA  |
//|      ya haath ke trade ko yeh EA KABHI band nahi karta.            |
//|   3) BRIDGE (Common\Files\AISamu):                                 |
//|      - ea_status_<last4>.json  har Status_Every_Sec likhta hai     |
//|        (Python + phone isi se suraksha dekhte hain)                |
//|      - py_heartbeat_<last4>.json padhta hai (Python zinda hai?)    |
//|   4) GOLD LUXE dashboard - FULL SCREEN, har window size + Windows  |
//|      scaling (DPI) par fit. CHART button = candles dekho.          |
//|                                                                    |
//|  Sirf DEMO (Require_Demo) aur sirf account ...8433                 |
//|  (Account_Suffix) par guard chalta hai. Galat account = kuch nahi. |
//|                                                                    |
//|  NIYAM (Python riskcalc.py me bhi bilkul yahi):                    |
//|   daily % = (din shuru equity - equity) / din shuru equity x 100   |
//|   DD %    = (start balance - equity) / start balance x 100         |
//|   "din" = broker server ka din (server time aadhi raat se).        |
//|                                                                    |
//|  v1.00 (16-12-2026): pehla build - Phase 1.                        |
//+------------------------------------------------------------------+
#property copyright "Ankush New Vision"
#property version   "1.00"
#property description "AI GOLD INTELLIGENCE - Phase 1: local risk guard + data bridge + Gold Luxe dashboard. Koi naya trade nahi."

#include <Trade/Trade.mqh>

#define EA_VERSION "1.00"
#define PFX        "AGI_"
#define EPS        0.000001

//--- inputs
input group "Account"
input bool   Require_Demo        = true;     // Sirf DEMO account par guard
input string Account_Suffix      = "8433";   // Account number ke aakhri ank
input group "Risk (Python me bhi yahi)"
input double Daily_Loss_Pct      = 3.0;      // Din shuru equity ka % -> aaj naye trade band
input double Max_DD_Pct          = 5.0;      // Start balance se % neeche -> apne trade band + ruk
input double Start_Balance       = 0;        // 0 = auto (pehli baar ka balance, yaad rehta hai)
input double Warn_At_Pct         = 80.0;     // Seema ka itna % = WARN
input int    Magic_Base          = 26121600; // Apne trade: Magic_Base ... Magic_Base+99
input bool   Close_Own_On_MaxDD  = true;     // Max DD par apne trade band karo
input int    Close_Slippage_Pts  = 300;      // Band karte waqt slippage (points)
input group "Bridge"
input int    Status_Every_Sec    = 5;        // Status file kitni der me
input int    Python_Stale_Sec    = 120;      // Python heartbeat isse purana = OFF
input group "Dashboard"
input bool   ShowPanel           = true;     // Gold Luxe dashboard (full screen)
input bool   HideChart           = true;     // Candles chhupao - poora chart dashboard
input double TextScale           = 1.0;      // Akshar bade/chhote (1.2 = 20% bade)
input int    MinFontSize         = 9;        // Sabse chhota akshar (pt)
input bool   Popup_Alerts        = true;     // Seema lagne par MT5 Alert

//--- state
CTrade   trade;
string   gSym        = "";
bool     gDemo       = false;
bool     gAcctOk     = false;
string   gLast4      = "";
string   gCur        = "";
bool     gCent       = false;
int      gDayKey     = 0;          // yyyymmdd (server)
double   gDayEq      = 0;
double   gStartBal   = 0;
int      gDStopDay   = 0;          // jis din daily stop laga
int      gHalt       = 0;          // 0 nahi, 1 max DD, 2 emergency
bool     gPaused     = false;
string   gState      = "OK";
bool     gAllowNew   = false;
double   gDlPct      = 0, gDdPct = 0;
int      gOwnPos     = 0, gAllPos = 0;
double   gOwnPL      = 0, gOwnLots = 0;
long     gPyAge      = -1;         // Python heartbeat kitne sec pehle (-1 = nahi mila)
string   gPyState    = "";
datetime gLastStatus = 0;
datetime gLastPyRead = 0;
datetime gLastClose  = 0;
datetime gArmEmg     = 0, gArmReset = 0;
bool     gDash       = true;       // dashboard dikh raha hai (CHART button se toggle)
string   gLastAlert  = "";
string   gFileErr    = "";

//+------------------------------------------------------------------+
//| GlobalVariables (restart ke baad bhi yaad)                        |
//+------------------------------------------------------------------+
string GV(string k) { return "AGI_" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "_" + k; }
double GVGet(string k, double d) { string n = GV(k); return GlobalVariableCheck(n) ? GlobalVariableGet(n) : d; }
void   GVSet(string k, double v) { GlobalVariableSet(GV(k), v); }

int ServerDayKey()
{
   MqlDateTime t; TimeToStruct(TimeCurrent(), t);
   return t.year * 10000 + t.mon * 100 + t.day;
}

string DayKeyStr(int k)
{
   return StringFormat("%04d-%02d-%02d", k / 10000, (k / 100) % 100, k % 100);
}

//+------------------------------------------------------------------+
//| Symbol + account                                                  |
//+------------------------------------------------------------------+
bool IsGoldName(string s)
{
   string u = s; StringToUpper(u);
   return (StringFind(u, "XAUUSD") == 0 || StringFind(u, "GOLD") == 0);
}

string FindGold()
{
   if(IsGoldName(_Symbol)) return _Symbol;
   string cands[4] = {"XAUUSDc", "XAUUSDm", "XAUUSD", "GOLD"};
   for(int i = 0; i < 4; i++)
      if(SymbolSelect(cands[i], true) && SymbolInfoDouble(cands[i], SYMBOL_POINT) > 0) return cands[i];
   int n = SymbolsTotal(false);
   for(int i = 0; i < n; i++)
   {
      string s = SymbolName(i, false);
      string u = s; StringToUpper(u);
      if(StringFind(u, "XAUUSD") == 0 && SymbolSelect(s, true)) return s;
   }
   return "";
}

bool SuffixOk(string login)
{
   int ls = StringLen(login), ss = StringLen(Account_Suffix);
   if(ss == 0) return true;
   if(ss > ls) return false;
   return (StringSubstr(login, ls - ss) == Account_Suffix);
}

bool IsCent(string cur)
{
   string c = cur; StringToUpper(c);
   return (c == "USC" || c == "EUC" || c == "GBC" || StringFind(c, "CENT") >= 0);
}

void CheckAccount()
{
   string login = IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN));
   gLast4 = StringLen(login) >= 4 ? StringSubstr(login, StringLen(login) - 4) : login;
   gDemo  = (AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO);
   gCur   = AccountInfoString(ACCOUNT_CURRENCY);
   gCent  = IsCent(gCur);
   gAcctOk = SuffixOk(login) && (!Require_Demo || gDemo) && gSym != "";
}

//+------------------------------------------------------------------+
//| Risk guard                                                        |
//+------------------------------------------------------------------+
bool IsOwnMagic(long m) { return (m >= Magic_Base && m <= Magic_Base + 99); }

void CountPositions()
{
   gOwnPos = 0; gAllPos = 0; gOwnPL = 0; gOwnLots = 0;
   int n = PositionsTotal();
   for(int i = 0; i < n; i++)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      gAllPos++;
      if(!IsOwnMagic(PositionGetInteger(POSITION_MAGIC))) continue;
      gOwnPos++;
      gOwnPL   += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
      gOwnLots += PositionGetDouble(POSITION_VOLUME);
   }
}

// apne magic wale saare trade band. har koshish ka nateeja check (fail = agli baar phir).
int CloseOwnAll(string why)
{
   if(TimeCurrent() - gLastClose < 2 && gLastClose != 0) return -1;   // har 2 sec me ek baar koshish
   gLastClose = TimeCurrent();
   int closed = 0, failed = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      if(!IsOwnMagic(PositionGetInteger(POSITION_MAGIC))) continue;
      trade.SetDeviationInPoints(Close_Slippage_Pts);
      bool ok = trade.PositionClose(t);
      uint rc = trade.ResultRetcode();
      if(ok && (rc == TRADE_RETCODE_DONE || rc == TRADE_RETCODE_DONE_PARTIAL || rc == TRADE_RETCODE_PLACED)) closed++;
      else { failed++; PrintFormat("[AGI] %s: #%I64u band nahi hua, retcode %u (%s) - agli baar phir", why, t, rc, trade.ResultRetcodeDescription()); }
   }
   if(closed > 0 || failed > 0) PrintFormat("[AGI] %s: %d band, %d fail", why, closed, failed);
   return failed;
}

void Notify(string msg)
{
   if(msg == gLastAlert) return;
   gLastAlert = msg;
   Print("[AGI] ", msg);
   if(Popup_Alerts) Alert("AI GOLD INTELLIGENCE: ", msg);
}

void UpdateDay(double eq)
{
   int k = ServerDayKey();
   if(k == gDayKey && gDayEq > 0) return;
   double savedKey = GVGet("DAYKEY", 0);
   if((int)savedKey == k && GVGet("DAYEQ", 0) > 0 && gDayKey == 0)
   {
      gDayKey = k; gDayEq = GVGet("DAYEQ", eq);            // restart: aaj ki shuru equity yaad
      return;
   }
   gDayKey = k; gDayEq = eq;                                // naya din
   GVSet("DAYKEY", k); GVSet("DAYEQ", eq);
   Print("[AGI] Naya server din ", DayKeyStr(k), " - shuru equity ", DoubleToString(eq, 2));
}

string RiskState()
{
   if(gHalt == 2) return "EMERGENCY";
   if(gHalt == 1 || gDdPct + EPS >= Max_DD_Pct) return "MAXDD_STOP";
   if(gDStopDay == gDayKey || gDlPct + EPS >= Daily_Loss_Pct) return "DAILY_STOP";
   double w = Warn_At_Pct / 100.0;
   if(gDlPct + EPS >= Daily_Loss_Pct * w || gDdPct + EPS >= Max_DD_Pct * w) return "WARN";
   return "OK";
}

void Guard()
{
   CheckAccount();
   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   CountPositions();
   if(gSym == "")          { gState = "NO_SYMBOL";     gAllowNew = false; return; }
   if(!SuffixOk(IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))))
                           { gState = "WRONG_ACCOUNT"; gAllowNew = false; return; }
   if(Require_Demo && !gDemo) { gState = "NOT_DEMO";   gAllowNew = false; return; }
   if(eq <= 0) return;      // terminal abhi account se nahi juda

   // start balance: input > yaad (GV) > abhi ka balance
   if(Start_Balance > 0) gStartBal = Start_Balance;
   else if(gStartBal <= 0)
   {
      gStartBal = GVGet("STARTBAL", 0);
      if(gStartBal <= 0) { gStartBal = bal; GVSet("STARTBAL", bal); Print("[AGI] Start balance auto: ", DoubleToString(bal, 2)); }
   }
   UpdateDay(eq);

   gDlPct = (gDayEq > 0)    ? MathMax(0.0, (gDayEq - eq) / gDayEq * 100.0) : 0.0;
   gDdPct = (gStartBal > 0) ? MathMax(0.0, (gStartBal - eq) / gStartBal * 100.0) : 0.0;

   if(gHalt == 0 && gDdPct + EPS >= Max_DD_Pct)
   {
      gHalt = 1; GVSet("HALT", 1);
      Notify(StringFormat("MAX DD %.2f%% (seema %.1f%%) - apne trade band, EA ruka. RESET 2 baar dabao.", gDdPct, Max_DD_Pct));
   }
   if(gDStopDay != gDayKey && gDlPct + EPS >= Daily_Loss_Pct)
   {
      gDStopDay = gDayKey; GVSet("DSTOPDAY", gDayKey);
      Notify(StringFormat("DAILY LOSS %.2f%% (seema %.1f%%) - aaj naye trade band.", gDlPct, Daily_Loss_Pct));
   }
   if(gHalt > 0 && gOwnPos > 0 && (gHalt == 2 || Close_Own_On_MaxDD))
      CloseOwnAll(gHalt == 2 ? "EMERGENCY" : "MAX DD");

   gState = RiskState();
   gAllowNew = (gState == "OK" || gState == "WARN") && !gPaused;
}

//+------------------------------------------------------------------+
//| Bridge files (MT5 Common\Files\AISamu)                            |
//+------------------------------------------------------------------+
string JNum(double v, int d) { return DoubleToString(v, d); }
string JStr(string s)
{
   string o = s;
   StringReplace(o, "\\", "\\\\");
   StringReplace(o, "\"", "\\\"");
   return "\"" + o + "\"";
}
string JBool(bool b) { return b ? "true" : "false"; }

void WriteStatus(bool force = false)
{
   if(!force && gLastStatus != 0 && TimeLocal() - gLastStatus < Status_Every_Sec) return;
   if(gLast4 == "") return;
   gLastStatus = TimeLocal();
   long spread = (gSym != "") ? SymbolInfoInteger(gSym, SYMBOL_SPREAD) : 0;
   string j = "{";
   j += "\"v\":" + JStr(EA_VERSION);
   j += ",\"login4\":" + JStr(gLast4);
   j += ",\"demo\":" + JBool(gDemo);
   j += ",\"sym\":" + JStr(gSym);
   j += ",\"cur\":" + JStr(gCur);
   j += ",\"cent\":" + JBool(gCent);
   j += ",\"ts_gmt\":" + IntegerToString((long)TimeGMT());
   j += ",\"ts_srv\":" + IntegerToString((long)TimeCurrent());
   j += ",\"bal\":" + JNum(AccountInfoDouble(ACCOUNT_BALANCE), 2);
   j += ",\"eq\":" + JNum(AccountInfoDouble(ACCOUNT_EQUITY), 2);
   j += ",\"ml\":" + JNum(AccountInfoDouble(ACCOUNT_MARGIN_LEVEL), 1);
   j += ",\"day\":" + JStr(DayKeyStr(gDayKey));
   j += ",\"day_eq\":" + JNum(gDayEq, 2);
   j += ",\"start_bal\":" + JNum(gStartBal, 2);
   j += ",\"floor\":" + JNum(gStartBal * (1.0 - Max_DD_Pct / 100.0), 2);
   j += ",\"dl_pct\":" + JNum(gDlPct, 3);
   j += ",\"dl_lim\":" + JNum(Daily_Loss_Pct, 2);
   j += ",\"dd_pct\":" + JNum(gDdPct, 3);
   j += ",\"dd_lim\":" + JNum(Max_DD_Pct, 2);
   j += ",\"state\":" + JStr(gState);
   j += ",\"allow_new\":" + JBool(gAllowNew);
   j += ",\"paused\":" + JBool(gPaused);
   j += ",\"halt\":" + IntegerToString(gHalt);
   j += ",\"spread\":" + IntegerToString(spread);
   j += ",\"own_pos\":" + IntegerToString(gOwnPos);
   j += ",\"all_pos\":" + IntegerToString(gAllPos);
   j += ",\"own_pl\":" + JNum(gOwnPL, 2);
   j += ",\"magic\":" + IntegerToString(Magic_Base);
   j += ",\"py_age\":" + IntegerToString(gPyAge);
   j += "}";

   FolderCreate("AISamu", FILE_COMMON);
   string fin = "AISamu\\ea_status_" + gLast4 + ".json";
   string tmp = "AISamu\\ea_status_" + gLast4 + ".tmp";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE) { gFileErr = "status file nahi likhi (" + IntegerToString(GetLastError()) + ")"; return; }
   FileWriteString(h, j);
   FileClose(h);
   if(!FileMove(tmp, FILE_COMMON, fin, FILE_COMMON | FILE_REWRITE))
      gFileErr = "status file move fail (" + IntegerToString(GetLastError()) + ")";
   else gFileErr = "";
}

void ReadPython()
{
   if(TimeLocal() - gLastPyRead < Status_Every_Sec && gLastPyRead != 0) return;
   gLastPyRead = TimeLocal();
   string fn = "AISamu\\py_heartbeat_" + gLast4 + ".json";
   if(!FileIsExist(fn, FILE_COMMON)) { gPyAge = -1; return; }
   int h = FileOpen(fn, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE);
   if(h == INVALID_HANDLE) return;              // Python usi pal likh raha hai - agli baar
   string s = "";
   while(!FileIsEnding(h)) s += FileReadString(h);
   FileClose(h);
   int p = StringFind(s, "\"ts_gmt\":");
   if(p < 0) return;
   p += 9;
   while(p < StringLen(s) && StringGetCharacter(s, p) == ' ') p++;
   int e = p;
   while(e < StringLen(s))
   {
      ushort c = StringGetCharacter(s, e);
      if(c < '0' || c > '9') break;
      e++;
   }
   if(e == p) return;
   long ts = StringToInteger(StringSubstr(s, p, e - p));
   gPyAge = (long)TimeGMT() - ts;
   if(gPyAge < 0) gPyAge = 0;
   int q = StringFind(s, "\"state\":");
   gPyState = "";
   if(q >= 0)
   {
      int a = StringFind(s, "\"", q + 8);
      int b = (a >= 0) ? StringFind(s, "\"", a + 1) : -1;
      if(a >= 0 && b > a) gPyState = StringSubstr(s, a + 1, b - a - 1);
   }
}

//+------------------------------------------------------------------+
//| GOLD LUXE DASHBOARD - FULL SCREEN                                 |
//+------------------------------------------------------------------+
#define C_BG      C'11,11,11'
#define C_PANEL   C'18,16,12'
#define C_LINE    C'70,60,44'
#define C_GOLD    C'240,196,64'
#define C_GOLD2   C'190,150,60'
#define C_SILVER  C'196,200,208'
#define C_CREAM   C'250,246,236'
#define C_MUTED   C'170,160,140'
#define C_GREEN   C'0,230,118'
#define C_RED     C'255,90,90'
#define C_AMBER   C'255,190,60'
#define C_TRACK   C'38,34,28'
#define C_GBG     C'10,52,30'
#define C_ABG     C'56,40,8'
#define C_RBG     C'64,16,16'
#define F_B       "Segoe UI Semibold"
#define F_BLK     "Segoe UI Black"
#define F_SERIF   "Georgia"
#define F_MONO    "Consolas"

int    gW = 0, gH = 0;
double gU = 10;
double gDpi = 96;

string Spaced(string s)
{
   string o = "";
   for(int i = 0; i < StringLen(s); i++)
   {
      string ch = StringSubstr(s, i, 1);
      o += (ch == " ") ? "  " : ch;
      if(i < StringLen(s) - 1) o += " ";
   }
   return o;
}

string Num(double v, int d, bool sign = false)
{
   string s = DoubleToString(MathAbs(v), d);
   int dot = StringFind(s, ".");
   string ip = (dot < 0) ? s : StringSubstr(s, 0, dot);
   string fp = (dot < 0) ? "" : StringSubstr(s, dot);
   string r = "";
   int cnt = 0;
   for(int i = StringLen(ip) - 1; i >= 0; i--)
   {
      r = StringSubstr(ip, i, 1) + r;
      cnt++;
      if(cnt % 3 == 0 && i > 0) r = "," + r;
   }
   string pre = (v < 0) ? "-" : (sign && v > 0 ? "+" : "");
   return pre + r + fp;
}

string Money(double v, bool sign = false) { return Num(v, 2, sign) + " " + gCur; }

int PX(double units) { return (int)MathRound(units * gU); }
int FS(double units) { return (int)MathMax(MinFontSize, MathRound(units * TextScale * gU * 72.0 / gDpi)); }

void Rect(string n, int x, int y, int w, int h, color bg, color border)
{
   string nm = PFX + n;
   if(ObjectFind(0, nm) < 0)
   {
      ObjectCreate(0, nm, OBJ_RECTANGLE_LABEL, 0, 0, 0);
      ObjectSetInteger(0, nm, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nm, OBJPROP_BORDER_TYPE, BORDER_FLAT);
      ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
      ObjectSetInteger(0, nm, OBJPROP_BACK, false);
   }
   ObjectSetInteger(0, nm, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nm, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, nm, OBJPROP_XSIZE, MathMax(w, 1));
   ObjectSetInteger(0, nm, OBJPROP_YSIZE, MathMax(h, 1));
   ObjectSetInteger(0, nm, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, nm, OBJPROP_COLOR, border);
}

void Lbl(string n, int x, int y, string txt, string font, int size, color clr, int align = 0)   // 0 left, 1 right, 2 center
{
   string nm = PFX + n;
   if(ObjectFind(0, nm) < 0)
   {
      ObjectCreate(0, nm, OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, nm, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
      ObjectSetInteger(0, nm, OBJPROP_BACK, false);
   }
   ObjectSetInteger(0, nm, OBJPROP_ANCHOR, align == 1 ? ANCHOR_RIGHT_UPPER : (align == 2 ? ANCHOR_UPPER : ANCHOR_LEFT_UPPER));
   ObjectSetInteger(0, nm, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nm, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, nm, OBJPROP_TEXT, txt == "" ? " " : txt);
   ObjectSetString(0, nm, OBJPROP_FONT, font);
   ObjectSetInteger(0, nm, OBJPROP_FONTSIZE, size);
   ObjectSetInteger(0, nm, OBJPROP_COLOR, clr);
}

void Btn(string n, int x, int y, int w, int h, string txt, color txtc, color bg, color border)
{
   string nm = PFX + "BTN_" + n;
   if(ObjectFind(0, nm) < 0)
   {
      ObjectCreate(0, nm, OBJ_BUTTON, 0, 0, 0);
      ObjectSetInteger(0, nm, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
      ObjectSetInteger(0, nm, OBJPROP_ZORDER, 10);
   }
   ObjectSetInteger(0, nm, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nm, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, nm, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, nm, OBJPROP_YSIZE, h);
   ObjectSetString(0, nm, OBJPROP_TEXT, txt);
   ObjectSetString(0, nm, OBJPROP_FONT, F_B);
   ObjectSetInteger(0, nm, OBJPROP_FONTSIZE, FS(1.5));
   ObjectSetInteger(0, nm, OBJPROP_COLOR, txtc);
   ObjectSetInteger(0, nm, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, nm, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, nm, OBJPROP_STATE, false);
}

void Bar(string n, int x, int y, int w, int h, double frac, color fill)
{
   frac = MathMax(0.0, MathMin(1.0, frac));
   Rect(n + "_t", x, y, w, h, C_TRACK, C_TRACK);
   int fw = (int)MathRound(w * frac);
   Rect(n + "_f", x, y, MathMax(fw, 1), h, fw < 1 ? C_TRACK : fill, fw < 1 ? C_TRACK : fill);
}

color UseColor(double frac) { return frac >= 1.0 - EPS ? C_RED : (frac >= Warn_At_Pct / 100.0 - EPS ? C_AMBER : C_GREEN); }

void SetupChart()
{
   if(!ShowPanel || !gDash) return;
   ChartSetInteger(0, CHART_FOREGROUND, false);
   if(HideChart) ChartSetInteger(0, CHART_SHOW, false);
}

void RestoreChart() { ChartSetInteger(0, CHART_SHOW, true); }

void StateText(string &title, string &sub, color &fg, color &bg)
{
   if(gState == "NOT_DEMO")      { title = "DEMO ACCOUNT NAHI - GUARD BAND";       sub = "Require_Demo = true. Yeh EA sirf demo par kaam karta hai.";            fg = C_RED;   bg = C_RBG; return; }
   if(gState == "WRONG_ACCOUNT") { title = "GALAT ACCOUNT - GUARD BAND";           sub = "Yeh account ..." + gLast4 + " hai, input Account_Suffix = " + Account_Suffix; fg = C_RED; bg = C_RBG; return; }
   if(gState == "NO_SYMBOL")     { title = "GOLD SYMBOL NAHI MILA";               sub = "Market Watch me XAUUSDc / XAUUSDm / XAUUSD / GOLD dikhao.";           fg = C_RED;   bg = C_RBG; return; }
   if(gState == "EMERGENCY")     { title = "EMERGENCY STOP - EA RUKA";            sub = "Apne trade band. Dobara chalane ke liye RESET 2 baar dabao.";          fg = C_RED;   bg = C_RBG; return; }
   if(gState == "MAXDD_STOP")    { title = "MAX DRAWDOWN " + DoubleToString(Max_DD_Pct, 1) + "% POORA - EA RUKA"; sub = "Apne trade band. RESET 2 baar dabao (start balance naya ho jayega)."; fg = C_RED; bg = C_RBG; return; }
   if(gState == "DAILY_STOP")    { title = "AAJ KA LOSS " + DoubleToString(Daily_Loss_Pct, 1) + "% POORA - AAJ NAYE TRADE BAND"; sub = "Khule trade apne SL/TP par. Kal (server din) apne aap chalu."; fg = C_AMBER; bg = C_ABG; return; }
   if(gState == "WARN")          { title = "DHYAN - SEEMA KE PAAS";               sub = "Daily ya DD seema ka " + DoubleToString(Warn_At_Pct, 0) + "% istemal ho chuka."; fg = C_AMBER; bg = C_ABG; return; }
   if(gPaused)                   { title = "PAUSE - NAYE TRADE BAND";             sub = "RESUME dabao. Guard chalu hai.";                                       fg = C_AMBER; bg = C_ABG; return; }
   title = "SAB THEEK - GUARD CHALU";
   sub   = "Phase 1: yeh EA koi naya trade nahi kholta. Sirf suraksha + data.";
   fg = C_GREEN; bg = C_GBG;
}

void Panel()
{
   if(!ShowPanel) return;
   if(!gDash)
   {
      gW = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS);
      gDpi = (double)TerminalInfoInteger(TERMINAL_SCREEN_DPI); if(gDpi < 72) gDpi = 96;
      gU = 10;
      Btn("DASH", gW - 170, 30, 150, 34, "DASHBOARD", C_BG, C_GOLD, C_GOLD);
      ChartRedraw(0);
      return;
   }
   gW = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS);
   gH = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS);
   if(gW < 200 || gH < 150) return;
   gDpi = (double)TerminalInfoInteger(TERMINAL_SCREEN_DPI);
   if(gDpi < 72) gDpi = 96;
   gU = MathMin(gW / 100.0, gH / 62.0);                        // 100 unit chauda, 62 unit uncha
   int m = PX(2.2);
   int W = gW, H = gH, CW = W - 2 * m;

   double bal = AccountInfoDouble(ACCOUNT_BALANCE), eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double flt = eq - bal;

   // ---------- background + frame ----------
   Rect("bg", 0, 0, W, H, C_BG, C_BG);
   Rect("frame", PX(0.8), PX(0.8), W - 2 * PX(0.8), H - 2 * PX(0.8), C_BG, C_LINE);

   // ---------- header ----------
   int y = PX(2.0);
   Lbl("t1", m, y, Spaced("AI GOLD INTELLIGENCE") + "   ·   " + Spaced(gSym == "" ? "NO SYMBOL" : gSym), F_B, FS(1.6), C_GOLD);
   datetime ist = TimeGMT() + 19800;
   MqlDateTime it; TimeToStruct(ist, it);
   MqlDateTime st; TimeToStruct(TimeCurrent(), st);
   Lbl("ist", W - m, y, StringFormat("IST  %02d:%02d:%02d", it.hour, it.min, it.sec), F_B, FS(1.7), C_CREAM, 1);
   Lbl("srv", W - m, y + PX(2.4), StringFormat("SERVER  %02d:%02d   ·   %s", st.hour, st.min, DayKeyStr(gDayKey)), F_B, FS(1.3), C_MUTED, 1);
   Lbl("ph", m, y + PX(2.4), "PHASE 1  ·  GUARD + DATA  ·  EA v" + EA_VERSION + "  ·  ..." + gLast4 + (gDemo ? "  DEMO" : "  REAL") + (gCent ? "  ·  CENT (" + gCur + ")" : ""), F_B, FS(1.3), C_SILVER);

   // ---------- banner ----------
   string bt, bs; color bfg, bbg;
   StateText(bt, bs, bfg, bbg);
   int by = PX(7.0), bh = PX(5.4);
   Rect("ban", m, by, CW, bh, bbg, bfg);
   Lbl("ban1", m + PX(1.2), by + PX(0.7), bt, F_BLK, FS(2.0), bfg);
   Lbl("ban2", m + PX(1.2), by + PX(3.2), bs, F_B, FS(1.35), C_CREAM);

   // ---------- equity ----------
   y = PX(14.0);
   Lbl("eqL", m, y, Spaced("EQUITY"), F_B, FS(1.3), C_GOLD2);
   Lbl("eq", m - PX(0.2), y + PX(1.6), Num(eq, 2), F_SERIF, FS(6.0), C_GOLD);
   Lbl("eqC", m, y + PX(9.2), gCur + (gCent ? "   (cent: 100 " + gCur + " = 1 USD)" : ""), F_B, FS(1.3), C_MUTED);

   int rx = m + (int)(CW * 0.58);
   Lbl("bL", rx, y, Spaced("BALANCE"), F_B, FS(1.2), C_GOLD2);
   Lbl("bV", rx, y + PX(1.6), Money(bal), F_SERIF, FS(2.3), C_CREAM);
   Lbl("fL", rx, y + PX(4.6), Spaced("FLOATING"), F_B, FS(1.2), C_GOLD2);
   Lbl("fV", rx, y + PX(6.2), Money(flt, true), F_SERIF, FS(2.3), flt > 0 ? C_GREEN : (flt < 0 ? C_RED : C_CREAM));
   double todayPL = eq - gDayEq;
   int rx2 = m + (int)(CW * 0.80);
   Lbl("tL", rx2, y, Spaced("TODAY"), F_B, FS(1.2), C_GOLD2);
   Lbl("tV", rx2, y + PX(1.6), Num(todayPL, 2, true), F_SERIF, FS(2.3), todayPL > 0 ? C_GREEN : (todayPL < 0 ? C_RED : C_CREAM));
   Lbl("sL", rx2, y + PX(4.6), Spaced("START"), F_B, FS(1.2), C_GOLD2);
   Lbl("sV", rx2, y + PX(6.2), Num(gStartBal, 2), F_SERIF, FS(2.3), C_CREAM);

   // ---------- progress bars ----------
   y = PX(26.0);
   int bw = CW, bhh = PX(1.3);
   double dlFrac = Daily_Loss_Pct > 0 ? gDlPct / Daily_Loss_Pct : 0;
   double ddFrac = Max_DD_Pct > 0 ? gDdPct / Max_DD_Pct : 0;
   Lbl("dlL", m, y, Spaced("DAILY LOSS") + "     " + DoubleToString(gDlPct, 2) + "%  /  " + DoubleToString(Daily_Loss_Pct, 1) + "%", F_B, FS(1.35), C_CREAM);
   Lbl("dlR", W - m, y, "din shuru " + Num(gDayEq, 2) + "  ·  band at " + Num(gDayEq * (1 - Daily_Loss_Pct / 100.0), 2), F_B, FS(1.2), C_MUTED, 1);
   Bar("dlB", m, y + PX(2.2), bw, bhh, dlFrac, UseColor(dlFrac));
   y += PX(4.8);
   Lbl("ddL", m, y, Spaced("MAX DRAWDOWN") + "     " + DoubleToString(gDdPct, 2) + "%  /  " + DoubleToString(Max_DD_Pct, 1) + "%", F_B, FS(1.35), C_CREAM);
   Lbl("ddR", W - m, y, "start " + Num(gStartBal, 2) + "  ·  floor " + Num(gStartBal * (1 - Max_DD_Pct / 100.0), 2), F_B, FS(1.2), C_MUTED, 1);
   Bar("ddB", m, y + PX(2.2), bw, bhh, ddFrac, UseColor(ddFrac));

   // ---------- tiles ----------
   y = PX(36.4);
   int tw = (CW - 3 * PX(1.0)) / 4, th = PX(6.2);
   string tl[4], tv[4]; color tc[4];
   long spr = (gSym != "") ? SymbolInfoInteger(gSym, SYMBOL_SPREAD) : 0;
   tl[0] = "NAYE TRADE";   tv[0] = gAllowNew ? "ALLOWED" : "BAND";         tc[0] = gAllowNew ? C_GREEN : C_AMBER;
   tl[1] = "PYTHON LINK";  tv[1] = (gPyAge < 0) ? "NAHI MILA" : (gPyAge <= Python_Stale_Sec ? "OK  " + IntegerToString(gPyAge) + "s" : "OFF  " + IntegerToString(gPyAge / 60) + "m");
   tc[1] = (gPyAge >= 0 && gPyAge <= Python_Stale_Sec) ? C_GREEN : C_AMBER;
   tl[2] = "SPREAD";       tv[2] = IntegerToString(spr) + " pts";          tc[2] = C_CREAM;
   tl[3] = "AI / FIXED";   tv[3] = "PHASE 3 / 2";                          tc[3] = C_MUTED;
   for(int i = 0; i < 4; i++)
   {
      int tx = m + i * (tw + PX(1.0));
      Rect("tile" + IntegerToString(i), tx, y, tw, th, C_PANEL, C_LINE);
      Lbl("tileL" + IntegerToString(i), tx + PX(1.0), y + PX(0.8), Spaced(tl[i]), F_B, FS(1.1), C_GOLD2);
      Lbl("tileV" + IntegerToString(i), tx + PX(1.0), y + PX(2.7), tv[i], F_BLK, FS(1.9), tc[i]);
   }

   // ---------- info line ----------
   y = PX(44.0);
   string info = "-";
   if(gSym != "")
   {
      int dg = (int)SymbolInfoInteger(gSym, SYMBOL_DIGITS);
      info = gSym + "  ·  digits " + IntegerToString(dg)
           + "  ·  tick " + DoubleToString(SymbolInfoDouble(gSym, SYMBOL_TRADE_TICK_SIZE), dg) + " = " + DoubleToString(SymbolInfoDouble(gSym, SYMBOL_TRADE_TICK_VALUE), 4) + " " + gCur
           + "  ·  lot min " + DoubleToString(SymbolInfoDouble(gSym, SYMBOL_VOLUME_MIN), 2) + " step " + DoubleToString(SymbolInfoDouble(gSym, SYMBOL_VOLUME_STEP), 2)
           + "  ·  contract " + DoubleToString(SymbolInfoDouble(gSym, SYMBOL_TRADE_CONTRACT_SIZE), 0)
           + "  ·  trades: apne " + IntegerToString(gOwnPos) + " / sab " + IntegerToString(gAllPos);
   }
   Lbl("info", m, y, info, F_B, FS(1.2), C_MUTED);

   // ---------- trade table (apne magic wale) ----------
   y = PX(46.8);
   Rect("tbl", m, y, CW, PX(7.6), C_PANEL, C_LINE);
   Lbl("thd", m + PX(1.0), y + PX(0.6), "TICKET          TYPE      LOT       OPEN            P/L", F_MONO, FS(1.2), C_GOLD2);
   int row = 0;
   for(int i = 0; i < PositionsTotal() && row < 3; i++)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0 || !IsOwnMagic(PositionGetInteger(POSITION_MAGIC))) continue;
      string sym = PositionGetString(POSITION_SYMBOL);
      int dg = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      double pl = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
      string ln = StringFormat("%-15I64u %-9s %-9s %-15s %s", t,
                               PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? "BUY" : "SELL",
                               DoubleToString(PositionGetDouble(POSITION_VOLUME), 2),
                               DoubleToString(PositionGetDouble(POSITION_PRICE_OPEN), dg), Num(pl, 2, true));
      Lbl("tr" + IntegerToString(row), m + PX(1.0), y + PX(2.3) + row * PX(1.7), ln, F_MONO, FS(1.2), pl >= 0 ? C_GREEN : C_RED);
      row++;
   }
   if(row == 0) Lbl("tr0", m + PX(1.0), y + PX(2.6), "Abhi koi AI GOLD trade nahi  (Phase 1 - EA trade nahi kholta)", F_B, FS(1.3), C_MUTED);
   for(int r = (row == 0 ? 1 : row); r < 3; r++) ObjectDelete(0, PFX + "tr" + IntegerToString(r));

   // ---------- buttons ----------
   int bty = H - m - PX(4.6), btn_h = PX(4.0);
   int bw4 = (CW - 3 * PX(1.0)) / 4;
   bool armE = (TimeLocal() - gArmEmg <= 5), armR = (TimeLocal() - gArmReset <= 5);
   Btn("PAUSE", m, bty, bw4, btn_h, gPaused ? "RESUME" : "PAUSE", C_BG, gPaused ? C_GREEN : C_GOLD, C_GOLD);
   Btn("EMG", m + (bw4 + PX(1.0)), bty, bw4, btn_h, armE ? "PAKKA? PHIR DABAO" : "EMERGENCY STOP", C_CREAM, C_RED, C_RED);
   Btn("RESET", m + 2 * (bw4 + PX(1.0)), bty, bw4, btn_h, armR ? "PAKKA? PHIR DABAO" : "RESET", C_BG, C_SILVER, C_SILVER);
   Btn("CHART", m + 3 * (bw4 + PX(1.0)), bty, bw4, btn_h, "CHART", C_GOLD, C_PANEL, C_GOLD);
   Lbl("foot", m, bty - PX(2.0), (gFileErr != "" ? "BRIDGE: " + gFileErr : "Bridge: Common\\Files\\AISamu\\ea_status_" + gLast4 + ".json  ·  har " + IntegerToString(Status_Every_Sec) + "s"), F_B, FS(1.1), gFileErr != "" ? C_RED : C_MUTED);

   ChartRedraw(0);
}

//+------------------------------------------------------------------+
//| Events                                                            |
//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(Magic_Base);
   gSym = FindGold();
   CheckAccount();
   gHalt     = (int)GVGet("HALT", 0);
   gDStopDay = (int)GVGet("DSTOPDAY", 0);
   gPaused   = (GVGet("PAUSED", 0) > 0.5);
   gDash     = ShowPanel;
   if(gSym == "") Print("[AGI] Gold symbol nahi mila - Market Watch me XAUUSDc/XAUUSDm/XAUUSD dikhao");
   PrintFormat("[AGI] v%s chalu: account ...%s %s, symbol %s, currency %s%s, halt %d", EA_VERSION, gLast4, gDemo ? "DEMO" : "REAL",
               gSym, gCur, gCent ? " (cent)" : "", gHalt);
   EventSetTimer(1);
   SetupChart();
   Guard();
   ReadPython();
   WriteStatus();
   Panel();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   ObjectsDeleteAll(0, PFX);
   RestoreChart();
   ChartRedraw(0);
}

void OnTick()
{
   Guard();
}

void OnTimer()
{
   Guard();
   ReadPython();
   WriteStatus();
   Panel();
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id == CHARTEVENT_CHART_CHANGE) { Panel(); return; }
   if(id != CHARTEVENT_OBJECT_CLICK || StringFind(sparam, PFX + "BTN_") != 0) return;
   ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
   string b = StringSubstr(sparam, StringLen(PFX + "BTN_"));

   if(b == "PAUSE")
   {
      gPaused = !gPaused;
      GVSet("PAUSED", gPaused ? 1 : 0);
      Print("[AGI] ", gPaused ? "PAUSE - naye trade band" : "RESUME");
   }
   else if(b == "EMG")
   {
      if(TimeLocal() - gArmEmg <= 5)
      {
         gArmEmg = 0;
         gHalt = 2; GVSet("HALT", 2);
         gLastClose = 0;
         Notify("EMERGENCY STOP dabaya - apne trade band, EA ruka.");
      }
      else gArmEmg = TimeLocal();
   }
   else if(b == "RESET")
   {
      if(TimeLocal() - gArmReset <= 5)
      {
         gArmReset = 0;
         gHalt = 0; GVSet("HALT", 0);
         if(Start_Balance <= 0)
         {
            gStartBal = AccountInfoDouble(ACCOUNT_BALANCE);
            GVSet("STARTBAL", gStartBal);
         }
         gLastAlert = "";
         Print("[AGI] RESET - EA phir chalu, start balance ", DoubleToString(gStartBal, 2), " (daily stop aaj ke liye wahi rahega)");
      }
      else gArmReset = TimeLocal();
   }
   else if(b == "CHART")
   {
      gDash = false;
      ObjectsDeleteAll(0, PFX);
      RestoreChart();
   }
   else if(b == "DASH")
   {
      gDash = true;
      ObjectsDeleteAll(0, PFX);
      SetupChart();
   }
   Guard();
   WriteStatus(true);
   Panel();
}
//+------------------------------------------------------------------+
