# گزارش نهایی: تحقیق، Gap Analysis و معماری پیشنهادی Technical Analysis Engine

**تاریخ:** 2026-08-22 · **نسخه:** 2.0 (نهایی — شامل تحلیل ماژول فعلی)

**ورودی‌های تحلیل:**
- فایل فعلی شما: `agents/technical/technical_analyzer.py` (Phase 3 — Deterministic 10-Factor Scoring Engine) و `agents/technical/mtf_scanner.py` (Phase 7 — MTF Scanner) — **CURRENT SOURCE OF TRUTH**
- Repositoryهای بررسی‌شده در سطح Source Code: `bmarshall511/forexflow` ، `amoghmahadevan/fxguru` ، `thalesians/pythalesians` (ریپوی رسمی خالی — کد از fork `ctolib/pythalesians`) ، `alexcolls/rex-ai`

> **قانون برچسب‌گذاری:** **[OBSERVED]** = در کد (فایل شما یا Repositoryها) واقعاً مشاهده شده · **[INFERRED]** = استنباط از implementation · **[PROPOSED]** = پیشنهاد جدید. این سه هرگز مخلوط نشده‌اند.

---

## 1. خلاصه اجرایی

1. **[OBSERVED]** معماری فلسفی فایل فعلی شما **درست است و در سطح بهترین‌ها**: امتیازدهی کاملاً Deterministic در Python، LLM فقط برای Narrative (`LLMStrategy` فقط `strategy` و `reasoning` دارد — هیچ Score از LLM بیرون نمی‌آید)، تفکیک `0=Neutral` از `None=Not Evaluated`، و Stateless بودن. این دقیقاً همان الگوی `packages/shared` در ForexFlow است. **پایه را نگه دارید؛ بازنویسی کامل لازم نیست — گفته‌های این گزارش همه Extention/Refactor تدریجی است.**
2. **[OBSERVED]** سه دسته مشکل در فایل فعلی: **(الف) باگ‌ها و ناسازگاری‌های منطقی** (۶ مورد — بخش ۱۶.۱)، **(ب) ریسک Lookahead** (کندلِ بسته‌نشدهٔ آخر yfinance، باکت ناقص ری‌سیمپل 2h/4h — بخش ۱۶.۲)، **(ج) شکاف‌های قابلیتی** نسبت به ForexFlow (Regime، CHoCH، Zone Scoring، Evidence Ledger، Backtest — بخش ۱۶.۳).
3. **[OBSERVED]** بحرانی‌ترین شکاف علمی: **وزن‌های ۱۰ فاکتور (0.20/0.15/0.13/…) بدون هیچ Backtest یا Evidence انتخاب شده‌اند** — دقیقاً همان چیزی که Prompt خودتان ممنوع کرده بود. هیچ Backtesting Engineای در پروژه وجود ندارد.
4. **[OBSERVED]** `volatility` در واقع Volatility نیست: `ADX + CHOP` امتیاز «ترند-بودن» می‌دهد نه نوسان؛ و **ATR در کل فایل وجود ندارد** — در حالی که ATR پایهٔ Toleranceها، عرض Zone، SL و Regime در همهٔ Repositoryهای بررسی‌شده است.
5. **[OBSERVED]** فاکتور `structure` فقط ستون `BOS` را می‌خواند؛ کتابخانه `smc.bos_choch` ستون `CHOCH` را هم برمی‌گرداند ولی نادیده گرفته شده — ارزان‌ترین بهبود ممکن (سیگنال بازگشت روند).
6. **[OBSERVED]** در `smc_location` اگر FVG/OB «Mitigated» نشده نباشد، نسخه Mitigated بدون جریمه استفاده می‌شود (`bull_unmit if not empty else bull_mit`) — یعنی Zone فرسوده هم‌قدر Zone تازه امتیاز می‌گیرد؛ مفهوم Freshness در ForexFlow (۲ امتیاز از ۱۲) اینجا غایب است.
7. **[OBSERVED]** MTF دو لایهٔ خوب دارد (Scanner با نقش‌های HTF/MTF/LTF + فاکتور `mtf_confluence`) اما: `HTF_MAP["W1"]="1wk"` یعنی W1 با خودش Confluence می‌سازد (همیشه +0.8 اگر Trend داشته باشد)؛ `DIRECTION_DEADBAND=0.15` در Scanner با آستانه `0.1` در Analyzer ناسازگار است؛ `HTF_WEIGHTS` تعریف شده ولی هرگز استفاده نمی‌شود؛ و Confluence فقط EMA-Trend است (نه Structure/Zone).
8. **[OBSERVED]** از تکنیک‌های ForexFlow، **Evidence Ledger با توضیح per-evidence** (`value/max/label/explanation`)، **Regime Detector با confidence**، **۷ Odds Enhancer برای Zone**، **جریمه‌های نرم MTF** و **قواعد Anti-pattern در Prompt** غایب‌اند — همه با ساختار فعلی شما سازگار و قابل افزودن تدریجی‌اند.
9. **[PROPOSED]** نقشهٔ راه: **P0 = رفع ۶ باگ + ضد-Lookahead + ATR + Validation + تست** (بدون قابلیت جدید)، **P1 = Regime + Evidence Ledger + Freshness + CHoCH + MTF v2 + Confidence v2 + Backtest Engine و کالیبراسیون وزن‌ها + Prompt v2**، **P2 = Currency Strength، Session، Seasonality، GARCH، الگوهای LLM پیشرفته (Debate/Reflection)**.
10. **[PROPOSED]** `direction` سه‌حالته فعلی به هفت‌حالته (`STRONG_BULLISH…STRONG_BEARISH`) گسترش یابد؛ `score` (−1..+1) و `confidence` (0..1) — که در فایل فعلی جدا هستند — حفظ شوند اما فرمول Confidence با عوامل MTF Agreement، تعداد تناقض، وضوح Regime و عمق داده غنی‌تر شود.

---

## 2. تحلیل Current Technical Module — [OBSERVED] (مگر خلافش ذکر شود)

### 2.1 Architecture

**فایل ۱: `agents/technical/technical_analyzer.py`**

| جزء | نام | نقش |
|-----|-----|-----|
| Pydantic Models | `ComponentScores`, `TechnicalMetrics`, `LLMStrategy`, `TechnicalReport` | قراردادهای داده |
| Data Layer | `_fetch_price_history(ticker, interval)` | yfinance + ری‌سیمپل 2h/4h از 1h (period=3mo) |
| Helpers | `_clamp`, `_last_indicator_value` | ایمن‌سازی (هندل DataFrame تمام-NaN) |
| Core Engine | `calculate_technical_metrics(ticker, timeframe)` | محاسبه ۱۰ فاکتور + score + confidence |
| LLM Layer | `TechnicalAgent` (`analyze`) | پرامپت + chain (`prompt \| llm \| strip_json \| PydanticOutputParser`) + retry + fallback |
| Constants | `TIMEFRAME_MAP` (M15..W1)، `HTF_MAP`، `_RESAMPLE_FROM_1H`، `HISTORY_PERIOD` | پیکربندی |

**فایل ۲: `agents/technical/mtf_scanner.py`** — `DEFAULT_TIMEFRAMES` (W1,D1,H4,H2,H1,M30,M15) ، `TIMEFRAME_ROLES` (W1/D1→HTF، H4/H2→MTF، H1/M30/M15→LTF) ، `DIRECTION_DEADBAND=0.15` ، `HTF_WEIGHTS` (استفاده‌نشده) ، dataclassهای `TimeframeScore`/`MTFMatrix` ، توابع `scan_timeframes`/`_score_one`/`_compute_htf_bias` (بدون هیچ LLM).

**Dependencies:** `yfinance`, `pandas`, `numpy`, `pandas_ta_classic` (اکسسور `df.ta`), `smartmoneyconcepts` (`smc`), `langchain_core`, `pydantic`, `core.llm_utils` (`invoke_with_retry`, `_strip_json_markdown`).

**Data Flow:**
```
yfinance (7 interval + ری‌سیمپل 2h/4h از 1h)
  → df (lowercase) + df_dt (datetime index برای previous_high_low)
  → pandas_ta: EMA50/200, Supertrend(10,3), RSI14, MACD(12,26,9), ADX14, CHOP14, 10×CDL
  → smc: swing_highs_lows(5) → bos_choch / fvg / ob / liquidity / previous_high_low / retracements
  → 10 ComponentScore (هرکدام Optional[-1..1])
  → Σ(weight × score) → technical_score ∈ [-1,1]   (شرط: structure یا smc_location ارزیابی شده)
  → confidence = 0.2×data_q + 0.3×setup_q + 0.5×agreement
  → LLM (فقط strategy + reasoning) → TechnicalReport(direction ∈ {1,0,-1})
  [mtf_scanner] → حلقه روی 7 TF → MTFMatrix + htf_bias از D1/W1
```

### 2.2 Data

- **OHLC:** کامل (open/high/low/close از yfinance با `auto_adjust=True`) · **Volume:** فقط پرکردن صفر برای نیاز `smartmoneyconcepts` (برای FX منطقی) · **bid/ask:** موجود نیست (محدودیت yfinance) · **Timeframes:** M15/M30/H1/H2/H4/D1/W1 (H2/H4 ری‌سیمپل) · **Derived:** سوئینگ‌ها، BOS، FVG (Top/Bottom/MitigatedIndex)، OB، Sweep (Level/Liquidity/Swept)، PreviousHigh/Low، Retracement%.
- **عمق تاریخ:** 1d→1y ، 60m→3mo ، 30m→1mo ، 15m→5d ، 1wk→5y ، 2h/4h→3mo(از 1h). [INFERRED] برای EMA200 همه کافی‌اند جز موارد حاشیه‌ای.

### 2.3 Indicators — فهرست کامل مشاهده‌شده

`EMA(50)` ، `EMA(200)` ، `Supertrend(10, 3)` ، `RSI(14)` ، `MACD(12, 26, 9)` (فقط histogram) ، `ADX(14)` ، `Choppiness(14)` ، ۱۰ الگوی `cdl_pattern` (engulfing, hammer, shootingstar, morningstar, eveningstar, piercing, darkcloudcover, 3whitesoldiers, 3blackcrows, harami).
**غایب:** `ATR` (!)، `SMA`، `Bollinger Bands`، `Stochastic`، `Williams %R`، `Keltner`، `Divergence`.

### 2.4 Price Action

- Candlestick Patterns: **بله** — ۱۰ الگو، فقط سطر آخر، امتیاز خالص: `±(0.5 + 0.25×(|net|−1))` سقف ±1.0.
- Swing High/Low: **بله** (`smc.swing_highs_lows(swing_length=5)`). · HH/HL/LH/LL برچسب‌گذاری: **نه**. · BOS: **بله** (فقط آخرین رویداد، ±0.8). · CHoCH: **نه** (ستون `CHOCH` خوانده نمی‌شود).

### 2.5 Market Structure

`structure` = آخرین BOS فقط. تاریخچهٔ رویدادها، برچسب سوئینگ‌ها، وضعیت روند ساختاری (confirmed/forming/terminated) و سطح کنترل‌کننده وجود ندارد — روند صرفاً EMA-محور است (`trend_status` از EMA50/200 + Supertrend).

### 2.6 SMC

| مفهوم | وضعیت | جزئیات |
|-------|--------|--------|
| FVG | ✅ | ترجیح Unmitigated، fallback به Mitigated بدون جریمه؛ فقط «وجود در جهت درست» (±0.5) |
| Order Block | ✅ | همان الگو (±0.8)؛ بدون اعتبارسنجی Displacement (به کتابخانه واگذار شده) |
| Liquidity Sweep | ✅ | recency ~۵ کندل؛ امتیاز بازیابی سطح: ±0.8 بازیافته / ±0.4 نشده |
| OTE | ✅ | retracement ∈ [61.8, 78.6] → ±0.8 بر اساس جهت leg |
| PDH/PDL | ✅ | شکست در tail(3): ±0.6؛ ایستادن روی سطح (tol=0.1% ثابت): ±0.4 |
| Supply/Demand Zone (Base) | ❌ | — |
| Equal Highs/Lows | ❌ | — |
| Premium/Discount (Curve) | ❌ | — |
| Zone Scoring / Freshness | ❌ | — |

### 2.7 Multi-Timeframe

- درون `calculate_technical_metrics`: یک HTF برای هر TF (`HTF_MAP`)، مقایسهٔ جهت EMA-Trend پایه با HTF → ±0.8 / 0 / None.
- `mtf_scanner`: هفت TF با نقش‌های HTF/MTF/LTF + `htf_bias` از D1/W1 + `strongest()` با |score|×confidence.
- **غایب:** تأیید Structure روی MTF، هم‌پوشانی Zone LTF با Zone/HTF هم‌جهت، LTF Confirmation Pattern (Engulfing/PinBar/InsideBar در ورود).

### 2.8 Signal Generation

```
technical_score = clamp(Σ w_k × (component_k یا 0), -1, 1)
weights: structure .20 | smc_location .15 | trend .13 | liquidity_sweep .12 | mtf .10 | ote .10 | pdh_pdl .08 | momentum .06 | volatility .04 | price_action .02
direction = +1 اگر score > 0.1 ، -1 اگر < -0.1 ، وگرنه 0
confidence = 0.2×(trend ارزیابی‌شده؟ +0.5، smc_location؟ +0.5) + 0.3×(OB/FVG فعال؟) + 0.5×(max(موافق،مخالف)/3 روی structure,trend,momentum)
```
نکتهٔ طراحی: مؤلفه‌های `None` مانند صفر وارد می‌شوند و وزنشان **نرمال‌سازی نمی‌شود** → غیبت فاکتور، score را به سمت صفر می‌راند (رقیق‌سازی محافظه‌کارانه؛ در ForexFlow مخرج با وزنِ موجودِ نرمال می‌شود).

### 2.9 LLM Usage

System Prompt (تحلیلگر SMC؛ ممنوعیت محاسبهٔ Score) + Human Template با تمام مقادیر + `PydanticOutputParser(LLMStrategy)` + `invoke_with_retry` + fallback «Stand aside» در خطا. جهت و Score کاملاً از Python می‌آیند. **[INFERRED]** این دقیقاً تقسیم کار درست است؛ ضعف‌ها فقط در محتوای پرامپت است (بخش ۱۵ و ۱۹).

### 2.10 نقاط قوت (نگه‌داشتنی)

1. تفکیک کامل Deterministic/LLM — هم‌تراز ForexFlow.
2. تفکیک `None` از `0` — دقیق‌تر از همهٔ ریپوهای بررسی‌شده.
3. وزن‌دهی دامنه‌ای معقول (سنگین‌ترین: Structure و SMC — هم‌راستا با تمرکز پروژه).
4. استفادهٔ واقعی از کتابخانهٔ `smartmoneyconcepts` به‌جای پیاده‌سازی سطحی.
5. لایهٔ MTF دومNota: نقش‌گذاری HTF/MTF/LTF صریح و مشابه `TIMEFRAME_SET_MAP` در ForexFlow.
6. مقاوم‌سازی: try/except per-factor، `_last_indicator_value`، fallback ری‌سیمپل، degraded-mode به‌جای crash.
7. Zéro کال LLM در `mtf_scanner` — الگوی درست اسکن.
8. `TechnicalReport` با direction/score/confidence جدا — زیرساخت خوب برای ۷ حالته.

### 2.11 نقاط ضعف (خلاصه — جزئیات در بخش ۱۶)

باگ‌های منطقی، ریسک Lookahead (کندل باز آخر)، نبود ATR/Regime/CHoCH/Freshness/Backtest، Evidence بدون توضیح، Confidence ساده، دو آستانهٔ direction ناسازگار، `HTF_MAP["W1"]` خودارجاع، `HTF_WEIGHTS` مرده، `HISTORY_PERIOD` مرده، برچسب اشتباه «Ranging» وقتی EMA200 HTF آن است (باید Not-Evaluated باشد)، نبود کش/موازی‌سازی (هر اسکن ۷TF ≈ ۱۳ دانلود)، نبود تست.

---

## 3. ForexFlow Analysis (`bmarshall511/forexflow`)

### 3.1 معماری کلی — [OBSERVED]

Monorepo با هستهٔ Pure جدا از Runtime — الگوی «یک‌بار محاسبه، همه‌جا مصرف»:

```
packages/shared/src/        ← هسته Technical کاملاً Pure (بدون I/O، بدون LLM)
  smc-detector.ts (Swings/BOS/CHoCH/FVG/OB/Sweep/EqualLevels) · trend-detector.ts (HH/HL/LH/LL + فیلتر ATR)
  zone-detector.ts (Supply/Demand دو-Pass) · zone-scorer.ts (۷ Odds Enhancer، ۰–۱۲)
  smc-scorer.ts (هم‌پوشانی Zone با OB/FVG/BOS، ۰–۲) · confluence-scorer.ts (۱۲ سیگنال وزن‌دار، ۰–۱۰۰)
  confluence-scoring.ts (۵ عامل ۰–۱۰ + گیت + Position-Sizing پویا) · technical-indicators.ts
  regime-detector.ts (۴ رژیم + confidence) · fibonacci-calculator.ts (OTE 61.8–78.6)
  divergence-detector.ts · key-levels.ts · session-utils.ts (Kill Zone) · trading-core/ (spread/circuit-breaker/…)
apps/daemons/src/ai-trader/ ← Pipeline سه‌سطحی (Tier1 deterministic → Tier2 Haiku → Tier3 Sonnet + Debate/Judge/Reflection)
apps/daemons/src/trade-finder/ ← اسکنر MTF (HTF Zone/Curve، LTF Entry + Confirmation) · entry-monitor.ts
apps/daemons/src/tv-alerts/ ← فیلتر سیگنال AI (fail-open)
```

### 3.2 SMC Detector — [OBSERVED]

`detectSwingPoints(candles, strength=3)` (N-bar Pivot) → `detectMarketStructure(swings)`: شکست هم‌جهت = **BOS**، خلاف جهت = **CHoCH** (روند flip می‌شود؛ نیاز ≥4 سوئینگ). `detectFairValueGaps`: Bullish وقتی `prev.high < next.low`؛ Mitigation = نفوذ **بدنه** به GAP. `detectOrderBlocks`: آخرین کندل مخالف با Displacement ≥ **2×** بدنه در ≤ **۵** کندل. `detectEqualLevels` (تلورانس 0.1%) → `detectLiquiditySweeps` (نفوذ + بسته‌شدن برگشتی).

### 3.3 Zone Detection و ۷ Odds Enhancer — [OBSERVED]

تشخیص: `classifyCandles` → `detectExplosiveMove` → `findBaseCluster`؛ دو Pass (Leg-first راست‌به‌چپ + Displacement چپ‌به‌راست)؛ رد Zone پهن‌تر از **1.5×ATR محلی** و Zone نقض‌شده.

| Enhancer | دامنه | معیار |
|----------|-------|-------|
| Strength | 0–2 | Move-out ≥ `minMoveOutMultiple×` عرض (+1) + شکست Zone مخالف (+1) |
| Time | 0–1 | کندل Basing: 1–3→1 ، 4–6→0.5 ، >6→0 |
| Freshness | 0–2 | تست‌نشده→2 ، نفوذ ≤50%→1 ، عمیق→0 |
| Trend | 0–2 | هم‌جهت confirmed→2 ، forming→1 |
| Curve | 0–1 | قیمت در یک‌سوم صحیح منحنی |
| Profit Zone | 0–3 | R:R تا Zone تازهٔ مخالف: ≥3:1→3 ، ≥2:1→2 ، ≥1:1→1 |
| Commodity Correlation | 0–1 | Zoneهای طلا/نفت هم‌جهت |

**[INFERRED]** پاسخ سؤال Prompt شما: بله — این هفت مفهوم در ForexFlow به Score جمع‌پذیر ۰–۱۲ با `value/max/label/explanation` تبدیل شده‌اند و به‌عنوان زیرنظامی از Confluence در پروژه شما قابل استفاده‌اند.

### 3.4 سه سیستم Confluence — [OBSERVED]

**(a)** ۱۲ سیگنال وزن‌دار (smc_structure 15، order_block 12، fibonacci_ote 12، fvg 10، supply_demand 10، trend 10، ema_alignment 8، divergence 8، rsi 6، adx_trend 6، macd 5، williams_r 4) + بونوس پیوسته regime×5 و session×5 → نرمال‌شده به ۰–۱۰۰ با **حذف null از مخرج**. **(b)** فیلتر ۵×(۰–۱۰): Trend(EMA50/200)، Momentum(RSI با Sweet-Spot دقیق 55–65 خرید / 35–45 فروش =10)، Volatility(ADX)، HTF Trend، Session(Kill Zone) + گیت `minScore` + `calculateSizeMultiplier`. **(c)** جریمه‌های نرم در `strategy-engine.ts`: مخالفت HTF −8 ، RSI ثانویه −5/−10 ، low-volatility −10 — **Penalty به‌جای Gate** (فقط R:R و Spread گیت سخت‌اند).

### 3.5 Regime — [OBSERVED]

`detectRegime`: `volatile` (ATR% >1.5× و BBWidth >1.3× تاریخ) ، `low_volatility` (BBWidth <0.5× = Squeeze) ، `trending` (ADX>25 + فاصله EMA20/50) ، `ranging` (پیش‌فرض) — همیشه با confidence ۰–۱۰۰. رفتار موتور هم Regime-شرطی است (SL در volatile ×1.5).

### 3.6 MTF — [OBSERVED]

`TIMEFRAME_SET_MAP`: hourly H4/H1/M15 ، daily D/H4/H1 ، weekly W/D/H4 ، monthly M/W/D (+نسخه FAST). HTF→Zone/Curve/Regime ، MTF→تأیید ، LTF→Entry + الگوی تأیید (`entry-monitor.ts`: Engulfing/PinBar/InsideBarBreakout) + بونوس هم‌پوشانی Zone LTF∩HTF. پروفایل‌ها (scalper/intraday/swing/news) هرکدام سه‌TF + minRR + ضرایب ATR مخصوص.

### 3.7 Pipeline سه‌سطحی AI — [OBSERVED]

Tier1 رایگان/Deterministic (۱۴ تکنیک، Snapshot، Confluence، R:R gate، spread-adjusted R:R) → Tier2 Haiku Triage («DEFAULT TO PASS» + ANTI-PATTERNS + RED FLAGS بسته) → Tier3 Sonnet تصمیم JSON-only با کالیبراسیون Confidence (۷۰+ فقط با ≥۳ سیگنال متمایز) + Multi-Agent (Technical Brief + Macro Brief + Bull/Bear Debate + Judge) + Re-evaluator («هرگز SL را باز نکن») + Reflection.

### 3.8 Spread — [OBSERVED]

`checkSpread` (رد اگر Spread > maxPercentِ ریسک)، `spreadImpactPercent = spread/reward`، R:R خام جدا از R:R پس از Spread.

---

## 4. FXGuru Analysis (`amoghmahadevan/fxguru`)

- **[OBSERVED]** جریان: `CandleManager` (تریگر فقط با «آخرین کندلِ کامل» — الگوی ضد-Lookahead) → `TechnicalsManager` (سیگنال BB mean-reversion با فیلتر `SPREAD ≤ maxspread` و `GAIN ≥ mingain`) → `TradeManager` (یک معامله per pair + sizing ریسک‌محور).
- **[OBSERVED]** Indicators (Pandas، روی mid): `BollingerBands(20,2)` روی Typical Price، `ATR(14)`، `KeltnerChannels(EMA20±2×ATR10)`، `RSI(14)` با `ewm(alpha=1/n)` (Wilder)، `MACD(12/26/9)`.
- **[OBSERVED]** **۹ الگوی کندلی کاملاً کمی** با Features استخراجی `body_perc/body_top_perc/body_bottom_perc` + نسخه‌های lag: HANGING_MAN (bottom>75%, body<15%)، SHOOTING_STAR (top<25%, body<15%)، SPINNING_TOP، MARUBOZU (>98%)، ENGULFING (فلیپ جهت + بدنه >1.1×)، TWEEZER_TOP/BOTTOM، MORNING/EVENING_STAR.
- **[OBSERVED]** Backtester `GuruTester`: سیگنال روی TF بالا، اجرا روی **M5 با bid/ask جدا** (خرید ask/بستن bid)؛ نتایج R-multiple؛ گزینه `use_spread=False`؛ ورود با تأخیر `time_d`. ⚠️ در کندل مبهم **TP قبل از SL** چک می‌شود (خوش‌بینی — در موتور شما باید برعکس باشد).
- **[INFERRED]** قابل انتقال به پروژهٔ شما: الگوهای کندلی کمی، الگوی CandleManager، و Backtest دو-TF با bid/ask.

## 5. PyThalesians Analysis

- **[OBSERVED]** ریپوی رسمی `thalesians/pythalesians` **خالی است** (README دوسطری + LICENSE، یک commit) — کد واقعی در forkها. [INFERRED] درس: منطق هسته باید internal باشد.
- **[OBSERVED]** `TechIndicator`: SMA/SMA2/ROC/RSI(dو نسخه)/BB/long-only با سیگنال ±1 و ffill.
- **[OBSERVED]** هستهٔ Quant: `signal.shift(1) × returns − |Δposition| × tc` (هزینه ∝ تغییر پوزیشن، بر حسب bp)؛ `CashBackTest`: Vol-Targeting دو سطحی (سیگنال با سقف leverage + پرتفوی)، ترکیب mean/sum، آمار IR/DD کامل؛ `Seasonality` (ساعت/روز کاری ماه/ماه)؛ لودرهای Bloomberg/Quandl/Dukascopy.
- **[OBSERVED]** ⚠️ Lookahead واقعی در تولید سیگنال RSI/BB: `signal.shift(-1)` برای تشخیص کراس.
- **[INFERRED]** ارزش برای شما: مدل هزینهٔ bp، Vol-Targeting، Seasonality به‌عنوان Feature — نه Indicatorهای روزانه.

## 6. rex-ai Analysis (`alexcolls/rex-ai`)

- **[OBSERVED]** Pipeline ویژگی: OANDA 28 جفت (کندل 5-second) → ماتریس‌های logs/rets/vols/higs/lows → **`reduceDimension`: شاخص synthetic هر ارز = میانگین log-return جفت‌ارزهای شامل آن (base=+، quote=−)** → Currency Strength → tendency (فیلتر Butterworth lowpass/highpass، RSI(60)، EMA(14)، Sharpe(24)، زمان sin/cos) + volatility (bb sma/std، ATR(14) Wilder، corr غلتان ۱۲۰).
- **[OBSERVED]** مدل m4: LSTM 4×100، lookback 24، هدف سه‌کلاسه با آستانهٔ ±0.07 روی log-return، تقسیم **زمانی** سالانه (2018/2021/2022). `risk_manager`: Vol همبستگی-وزن‌دار.
- **[OBSERVED]** ⚠️ `X.fillna(method='bfill')` = Data Leakage واقعی.
- **[PROPOSED]** مسیر ML برای شما فعلاً **P2** است؛ دو ایدهٔ غیر-ML ارزشمند: Currency Strength Index و خانوادهٔ Multi-scale Indicator.

---

## 7. Comparative Matrix

| قابلیت | Current Project (فایل شما) | ForexFlow | FXGuru | PyThalesians | rex-ai |
|---|---|---|---|---|---|
| Trend | **Partial** [OBS]: EMA50/200+Supertrend؛ بدون روند ساختاری HH/HL | OBS: swing-based + status | Not Found | OBS: SMA/SMA2/ROC | Not Found |
| Momentum | **Partial** [OBS]: RSI+MACD-hist فقط | OBS: RSI/MACD/Stoch/Williams%R+scorer | OBS: RSI/MACD | OBS: RSI/ROC | OBS: RSI چندمقیاسه |
| Volatility | **Weak/Mislabeled** [OBS]: ADX+CHOP (ترند-بودن)؛ **بدون ATR** | OBS: ATR/BB/ADX+Regime | OBS: ATR/Keltner/BB | OBS: rolling_volatility | OBS: ATR/GARCH/bb_std |
| Price Action | **Partial** [OBS]: ۱۰ CDL روی آخرین کندل | OBS: Engulf/PinBar/InsideBar+Divergence | OBS: ۹ الگوی کمی | Not Found | Not Found |
| Candlestick | **Yes** [OBS]: ۱۰ الگوی TA-Lib CDL | OBS (۳ الگوی تأیید) | OBS (۹ الگوی کامل) | Not Found | Not Found |
| Market Structure | **Partial** [OBS]: آخرین BOS فقط | OBS: BOS+CHoCH+سوئینگ+وضعیت روند | Not Found | Not Found | Not Found |
| BOS | **Yes** | OBS | Not Found | Not Found | Not Found |
| CHoCH | **Not Found** (ستون کتابخانه نادیده) | OBS | Not Found | Not Found | Not Found |
| Liquidity | **Partial** [OBS]: Sweep+PDH/PDL | OBS: +EqualLevels/key-levels | Not Found | Not Found | Not Found |
| FVG | **Yes** [OBS] (fallback به Mitigated بدون جریمه) | OBS (mitigation بدنه) | Not Found | Not Found | Not Found |
| Order Block | **Yes** [OBS] (همان fallback) | OBS (+displacement) | Not Found | Not Found | Not Found |
| Supply/Demand | **Not Found** | OBS: Zone+۷ Enhancer | Not Found | Not Found | Not Found |
| Fibonacci | **Partial** [OBS]: فقط retracement% برای OTE | OBS: سطوح+Extension | Not Found | Not Found | Not Found |
| OTE | **Yes** [OBS]: 61.8–78.6 | OBS | Not Found | Not Found | Not Found |
| Multi-Timeframe | **Partial** [OBS]: ۷TF Scanner+HTF EMA-confluence (باگ W1، بدون Zone/Structure MTF) | OBS: SET_MAP+Zone∩+پنالتی | OBS (سیگنال H/اجرا M5) | Not Found | OBS (چندمقیاسه) |
| Confluence | **Partial** [OBS]: ۱۰ فاکتور وزن‌دار؛ بدون Ledger/توضیح/نرمال‌سازی | OBS: سه لایهٔ کامل | Not Found | Not Found | Not Found |
| Zone Scoring | **Not Found** | OBS: ۰–۱۲ | Not Found | Not Found | Not Found |
| Technical Score | **Yes** [OBS]: −1..+1 Deterministic | OBS: ۰–۱۰۰+breakdown | Not Found | Not Found (±1) | Not Found |
| Backtesting | **Not Found** | Not Found (theoretical-monitor) | OBS: دو-TF bid/ask | OBS: کامل (bp/TC/VolTarget) | Not Found (تقسیم زمانی فقط) |
| ML Features | **Not Found** (لازم هم نیست P0/P1) | Not Found | Not Found | Not Found | OBS |
| Signal Confidence | **Partial** [OBS]: فرمول ۳بخشی (data/setup/agreement) | OBS: کالیبره + کاپ‌های قاعده‌مند | Not Found | Not Found | OBS (softmax، بدون کالیبراسیون) |

---

## 8. Technical Architecture Findings

- **[OBSERVED]** Pure Shared Core در ForexFlow ↔ فایل شما هم همین را رعایت کرده (`calculate_technical_metrics` بدون LLM) — **هم‌راستا**؛ کافی است به ماژول‌های خواهر (`agents/technical/regime.py` و…) شکسته شود.
- **[OBSERVED]** الگوی `TechnicalSnapshot` (قرارداد ثابت دادهٔ پیش‌محاسبه برای LLM) ↔ فایل شما معادل `TechnicalMetrics` + Human-Template دارد — **هم‌راستا**؛ فقط Poverty اطلاعاتی (Regime، توضیح Evidence، تناقض‌ها) دارد.
- **[OBSERVED]** نرمال‌سازی مخرج با حذف null (ForexFlow) ↔ فایل شما None→0 بدون نرمال‌سازی — **واگرا**؛ [PROPOSED] گزارش هر دو: `score_raw` (رقیق‌شده، برای تداوم سری زمانی) و `score_evaluated` (نرمال‌شده با وزن موجود، برای تصمیم) + اثر هرکدام در Confidence.
- **[OBSERVED]** Penalty-vs-Gate ↔ فایل شما عملاً همهٔ فاکتورها additiveاند و گیت فقط «structure یا smc_location ارزیابی شده» — [PROPOSED] گیت‌های سخت حداقلی فعلی نگه داشته شود + جریمهٔ نرم مخالفت HTF (الگوی −8 ForexFlow) به `mtf_confluence` اضافه شود (الان مخالفت −0.8 است که همین نقش را دارد — قابل قبول؛ مشکل فقط EMA-بودن آن است).
- **[OBSERVED]** `value/max/label/explanation` per-evidence ↔ فایل شما فقط float خالی — **بزرگ‌ترین شکاف Explainability** [PROPOSED].
- **[OBSERVED]** برای هر نقش موتور، بهترین منبع: Indicator→(ForexFlow+pta موجود شما) · PriceAction→FXGuru+entry-monitor · Structure→ForexFlow (یا smc موجود + CHoCH) · SMC→ForexFlow zone/scoring روی خروجی smc موجود · MTF→TIMEFRAME_SET_MAP+penalties · Confluence→سه‌لایه ForexFlow · Backtest→FXGuru اجرا + PyThalesians هزینه/آمار.

## 9. Feature Engineering Findings

- **[OBSERVED]** ForexFlow: خانوادهٔ کامل EMA20/50/200، RSI14، MACD، BB(20,2)، Williams%R، ADX(+DI/−DI)، Stoch(14,3)، ATR14. **[PROPOSED]** برای شما: افزودن `ATR14` (فوری)، `BB(20,2)` و `Stoch` (P1) به موتور موجود از طریق `pandas_ta_classic` — بدون کتابخانهٔ جدید.
- **[OBSERVED]** FXGuru: Features کمی کندل (`body_perc` و مشتقات + lag). **[PROPOSED]** به‌عنوان لایهٔ زیر ساخت الگوهای شما (فعلاً TA-Lib کفایت می‌کند؛ P2).
- **[OBSERVED]** rex-ai: Currency Strength + corr غلتان + Multi-scale (RSI/EMA در ۸/۲۴/۱۲۰). **[PROPOSED]** P1: `currency_strength` به‌عنوان Evidence اختیاری خانوادهٔ Macro/Correlation.
- **[OBSERVED]** ForexFlow regime features: ATR%، BBWidth نرمال‌به‌تاریخ، ADX، فاصله EMA. **[PROPOSED]** ورودی‌های `RegimeDetector` شما همین چهار quantity + CHOP موجود.
- **[OBSERVED]** PyThalesians/rex-ai: زمان/فصل. **[PROPOSED]** P2: `session` و `day_of_week` فقط به‌عنوان Context نه Score.
- **[PROPOSED]** هر Feature باید `as_of` (زمان کندل مبنا) داشته باشد؛ محاسبه فقط روی کندل‌های بسته.

## 10. Market Structure Findings

- **[OBSERVED]** ForexFlow: N-bar Pivot + فیلتر ATR + دنبالهٔ HH/HL یا LH/LL + وضعیت confirmed/forming/terminated + BOS/CHoCH state machine.
- **[OBSERVED]** وضعیت شما: `smc.swing_highs_lows(5)` + فقط آخرین `BOS`؛ CHOCH و برچسب سوئینگ‌ها و وضعیت روند ساختاری استفاده نمی‌شوند.
- **[PROPOSED]** ارزان‌ترین بهبود با بالاترین بازده: خواندن هر دو ستون `BOS`/`CHOCH` از خروجی موجود `smc.bos_choch` + نگهداری تاریخچهٔ رویدادها + نگاشت رویداد اخیر به امتیاز (BOS هم‌جهت روند = ادامه ±0.8؛ CHoCH = بازگشت با وزن متفاوت قابل کالیبراسیون) + برچسب‌گذاری سوئینگ‌ها برای `trend_status` ساختاری.

## 11. SMC Findings

- **[OBSERVED]** پارامترهای عملی ForexFlow (بالا، بخش ۳.۲–۳.۳) و معادل‌های شما: FVG✅(بدون Freshness) ، OB✅(بدون Displacement-check و Freshness) ، Sweep✅(با recency/recovery — حتی از ForexFlow غنی‌تر در after-state) ، OTE✅ ، PDH/PDL✅ (ForexFlow معادل ندارد؛ نقطهٔ قوت شما) ، S&D-Zone❌ ، EqualLevels❌ ، Premium/Discount❌.
- **[PROPOSED]** اصلاح فوری fallback: امتیاز Mitigated با ضریب (مثلاً ×0.5) یا حذف از امتیاز و ثبت فقط در metrics؛ افزودن فاصلهٔ نسبی (فاصلهٔ سطح تا قیمت ÷ ATR) به‌جای شرط بولین ساده؛ افزودن `smc.bos_choch` CHOCH.
- **[PROPOSED]** Zone Scoring سبک (P1): برای OB/FVG فعال، سه Enhancer سبک = Freshness (MitigatedIndex + عمق نفوذ)، Proximity (نسبت به ATR)، Alignment (با HTF bias) — نسخهٔ کامل ۷Enhancer برای S&D Zoneهای نوپا (P1/P2).

## 12. Multi-Timeframe Findings

- **[OBSERVED]** ForexFlow: نقش‌های صریح + دو سازوکار تجمیع (بونوس هم‌پوشانی Zone + جریمهٔ نرم HTF) + پروفایل‌های سه‌TF.
- **[OBSERVED]** وضعیت شما: Scanner نقش‌ها را دارد (نقطهٔ قوت)؛ اما Confluence درون-Analyzer فقط EMA-Trend است؛ `HTF_MAP["W1"]="1wk"` خودارجاع؛ `DIRECTION_DEADBAND` (0.15) با آستانهٔ Analyzer (0.1) ناسازگار؛ `HTF_WEIGHTS` بلااستفاده؛ هر اسکن ۷TF ≈ ۱۳ دانلود بدون کش؛ `htf_trend_status` وقتی EMA200 HTF آن است به «Ranging» برچسب می‌خورد (باید Not-Evaluated شود).
- **[PROPOSED]** MTF v2: (۱) `HTF_MAP["W1"]→"1mo"` یا None؛ (۲) یکدست‌سازی آستانه در یک ثابت مشترک؛ (۳) استفادهٔ واقعی از وزن‌ها یا حذفشان؛ (۴) افزودن ساختار HTF (BOS/CHoCH اخیر HTF) به کنفلوئنس؛ (۵) `CandleCache` مشترک بین Analyzer و Scanner (کلید: ticker+interval)؛ (۶) ورودی اختیاری `MTFMatrix` به `calculate_technical_metrics` برای جلوگیری از دانلود مجدد.

## 13. Confluence Findings

- **[OBSERVED]** سه لایهٔ ForexFlow + Evidence پیوسته به‌صورت بونوس + breakdown قابل‌استدلال برای LLM.
- **[OBSERVED]** وضعیت شما: یک لایهٔ ۱۰فاکتوری additive با وزن ثابت — ساده و قابل‌فهم، اما: بدون توضیح، بدون تفکیک جهت/کیفیت، بدون ثبت Evidence متناقض، بدون نمایش «چند فاکتور اصلاً ارزیابی نشد».
- **[PROPOSED]** `Evidence Ledger`: هر فاکتور → `{id, family, direction, weight, value, max, explanation}` (برای فایل شما: familyهای Structure/SMC/Trend/Momentum/Regime/MTF/Location). Score همان فرمول فعلی، اما Ledger هم‌زمان ساخته شود و به Prompt و Report تزریق شود؛ `conflict_count` (وزن‌دار مخالف جهت غالب) محاسبه و در Confidence استفاده شود.

## 14. Backtesting Findings

- **[OBSERVED]** FXGuru: اجرای M5 bid/ask ولی TP-first خوش‌بینانه؛ PyThalesians: مدل هزینهٔ bp + shift(1) + VolTarget ولی روزانه؛ ForexFlow: spread-aware تصمیم ولی بدون Backtest تاریفی کامل؛ rex-ai: تقسیم زمانی درست ولی bfill-leakage.
- **[OBSERVED]** وضعیت شما: هیچ Backtestای وجود ندارد؛ وزن‌ها و آستانه‌ها (0.20…، ±0.1، tol=0.1%، tail(3)، ~۵ کندل sweep) همه hard-coded بدون Evidence‌اند.
- **[PROPOSED]** بخش ۲۳ فرایند کامل را مشخص کرده است؛ پیش‌نیاز فوری: قابلیت Replay — تابع `calculate_technical_metrics` باید بتواند DataFrame ورودی را به‌جای دانلود بپذیرد (پارامتر `data: Optional[pd.DataFrame]`) تا Backtest بتواند تاریخ گذشته را بازپخش کند.

## 15. Prompt Engineering Findings

- **[OBSERVED]** شش الگوی ForexFlow (Triage لیبرال با ANTI-PATTERNS، تصمیم JSON-only با کالیبراسیون Confidence، Re-eval با «هرگز SL را باز نکن»، Debate/Judge، Reflection، فیلتر fail-open).
- **[OBSERVED]** پرامپت فعلی شما: نقش (SMC expert) ✅، هدف (فقط استراتژی+reasoning) ✅، Input ساخت‌یافته ✅، خروجی Pydantic ✅، retry/fallback ✅. غایب: Anti-patterns، قاعدهٔ دادهٔ Missing، منع پنهان‌کردن تناقض، قاعدهٔ عدم قطعیت، قید «ادعا بدون Evidence نده»، خروجی ساخت‌یافتهٔ Evidence/ریسک.
- **[PROPOSED]** بخش ۱۹ پرامپت ارتقایافتهٔ هم‌ساخت با فیلدهای واقعی فایل شما.

---

## 16. Gap Analysis

### 16.1 باگ‌ها و ناسازگاری‌های منطقی — [OBSERVED] (اولویت P0)

| # | مورد | محل | اثر |
|---|------|-----|-----|
| B1 | `HTF_MAP["W1"]="1wk"` — HTFِ W1 خودش است | technical_analyzer.py | `mtf_confluence` در W1 خودهمبستگی → همیشه +0.8 با روند |
| B2 | آستانهٔ direction: `0.1` در Analyzer vs `DIRECTION_DEADBAND=0.15` در Scanner | هر دو فایل | direction یک نماد بین دو لایه متفاوت گزارش می‌شود |
| B3 | `HTF_WEIGHTS={"D1":0.6,"W1":0.4}` هرگز استفاده نمی‌شود | mtf_scanner.py | Config گمراه‌کننده؛ منطق bias وزن‌ها را نادیده می‌گیرد |
| B4 | وقتی EMA200 HTF آن است، `htf_dir=0` → برچسب «Ranging» | technical_analyzer.py (بخش ۷) | «دادهٔ ناکافی» به‌عنوان «خنثی» گزارش می‌شود — برخلاف اصل None≠0 خود فایل |
| B5 | Fallback بی‌جریمه به OB/FVGهای Mitigated | بخش ۵/۶ | Zone فرسوده هم‌وزن تازه؛ Freshness غایب |
| B6 | `HISTORY_PERIOD` مرده؛ fallback دومی `smc.bos_choch(df, swings)` بدون `close_break=True` → معناشناسی متفاوت بین دو try | فایل ۱ | ناپایداری معنایی شرط شکست |

### 16.2 ریسک‌های Lookahead — [OBSERVED]/[INFERRED] (P0)

| # | مورد | شرح |
|---|------|------|
| L1 | کندل آخر yfinance می‌تواند **بسته‌نشده** باشد (intraday و حتی daily در ساعات بازار) — [OBSERVED از رفتار شناخته‌شدهٔ yfinance، [INFERRED] برای FX 24/5 تقریباً همیشه آخرین سطر روز جاری ناقص است] | همهٔ `iloc[-1]`/`closes[-1]`/`last_row` روی کندل باز عمل می‌کنند: BOS با close زنده، الگوی CDL روی کندل ناتمام، snapshot ناپایدار بین دو فراخوانی. **اصلاح:** حذف سطر آخر مگر قطع بسته‌شدن (الگوی `last_complete_candle` در FXGuru) یا نگهداری فیلد `last_bar_closed: bool` |
| L2 | باکت آخر `resample("2h"/"4h")` می‌تواند جزئی باشد (۴ کندل 1h کامل نه) | همان اثر در HTF؛ اصلاح: `dropna` کافی نیست — باید باکت ناقص حذف شود |
| L3 | سوئینگ N-bar (swing_length=5) ذاتاً ۵ کندل تأخیر تأیید دارد | مجاز، اما باید در معنای «BOS اخیر» لحاظ شود و در Backtest با همان تأخیر بازپخش شود — [INFERRED از الگوریتم N-bar، مشابه ForexFlow] |
| L4 | `auto_adjust=True` قیمت‌های تعدیل‌شده می‌دهد | برای FX تقریباً بی‌اثر؛ برای tickers غیر-FX با تقسیم/سود ناسازگاری تاریخی ایجاد می‌کند — [INFERRED] |

### 16.3 شکاف‌های قابلیتی نسبت به یافته‌های تحقیق

| قابلیت | وضعیت شما | استاندارد مشاهده‌شده | شدت |
|--------|-----------|----------------------|------|
| Market Regime (enum+confidence+رفتار شرطی) | Not Found (فاکتور mislabeled) | ForexFlow `regime-detector.ts` | **بالا** |
| CHoCH | Not Found (داده موجود، خوانده نمی‌شود) | ForexFlow | **بالا (ارزان)** |
| ATR | **Not Found** | همهٔ ریپوها | **بالا** |
| Freshness/Zone Scoring | Not Found | ۷ Odds Enhancer | بالا |
| Supply/Demand Zone (Base) + Curve | Not Found | ForexFlow zone-detector | متوسط |
| روند ساختاری HH/HL + status | Not Found | ForexFlow trend-detector | متوسط |
| Equal Highs/Lows | Not Found | ForexFlow | متوسط |
| Evidence Ledger + توضیح | Not Found | ForexFlow breakdown | **بالا** (Explainability) |
| Backtesting + کالیبراسیون وزن | Not Found | FXGuru+PyThalesians | **بحرانی** |
| اعتبارسنجی داده (gap/dup/sanity) | فقط `len<50` | ForexFlow/FXGuru | بالا |
| ۷ حالته شدن direction | ۳ حالته | — (پیشنهاد Prompt شما) | متوسط |
| Confidence غنی (MTF-agreement، تناقض، Regime) | ۳ عامل ساده | ForexFlow کالیبراسیون | متوسط |
| Divergence | Not Found | ForexFlow | متوسط |
| کش/موازی‌سازی MTF | ۱۳ دانلود per scan | ForexFlow CandleCache | متوسط (کارایی) |
| Session/Kill-zone | Not Found | ForexFlow | کم/متوسط |
| bid/ask و Spread | Not Found (محدودیت yfinance) | FXGuru/ForexFlow | متوسط (برای Backtest واقعی) |
| تست (unit/golden/anti-leakage) | فقط CLI smoke | — | بالا |

---

## 17. Recommended Technical Architecture — [PROPOSED]

اصل: **توسعهٔ تدریجی فایل‌های موجود، نه بازنویسی.** ساختار هدف درون `agents/technical/`:

```
agents/technical/
├── technical_analyzer.py   # موجود — KEEP به‌عنوان orchestrator؛ امضا: calculate_technical_metrics(ticker, timeframe, data=None, mtf_context=None)
├── mtf_scanner.py          # موجود — EXTEND (کش، آستانهٔ مشترک، وزن‌های واقعی)
├── data_provider.py        # جدید P0 — _fetch_price_history + CandleCache + DataValidator (بسته‌بندی، نه دوباره‌نویسی: منطق فعلی منتقل می‌شود)
├── regime.py               # جدید P1 — RegimeDetector (ADX/CHOP موجود + ATR%/BBWidth)
├── evidence.py             # جدید P1 — Evidence Ledger + weights از config
├── smc_quality.py          # جدید P1 — Freshness/Proximity برای OB/FVG (روی خروجی smc موجود)
└── backtest/               # جدید P1 — replay engine + metrics (bid/ask-آماده برای آینده)
```

**قواعد سخت [PROPOSED]:** هیچ مقدار عددی از LLM نمی‌آید (الان برقرار است — حفظ شود)؛ هر فاکتور علاوه بر float، `explanation` هم می‌دهد؛ همهٔ محاسبات فقط روی کندل بسته؛ `TechnicalMetrics` فیلدهای `as_of`، `bars_used`، `last_bar_closed`، `regime`، `evidence[]`، `conflicts[]` را می‌گیرد.

## 18. Recommended Technical Pipeline — [PROPOSED]

```
yfinance (یا provider آینده) + CandleCache
  ↓ DataValidator (بسته‌بودن کندل، gap/dup/sanity، bars_used)          ← P0
  ↓ IndicatorEngine (موجود + ATR؛ P1: BB/Stoch)
  ↓ StructureEngine (موجود + CHOCH + تاریخچه + برچسب سوئینگ)            ← P0/P1
  ↓ SMCEngine (موجود + Freshness/Proximity/Displacement-check)          ← P0/P1
  ↓ RegimeDetector (جدید P1) → regime + confidence
  ↓ MTF: Scanner (موجود، اصلاح‌شده) → htf_bias → جریمه/بونوس در Confluence
  ↓ ConfluenceEngine (موجود + Evidence Ledger + نرمال‌سازی دومرحله‌ای)
  ↓ TechnicalScore → direction(۷ حالته از score×confidence) + score + confidence v2
  ↓ LLM Interpretation (فقط narrative/evidence/risks/uncertainty)
  ↓ Structured Technical Signal (Pydantic-validated + audit fields)
```

**Signal States [PROPOSED]:** نگاشت پیشنهادی اولیه (کالیبره با Backtest): `|score|≥0.5 و conf≥0.6 → STRONG_*` ، `0.25–0.5 → *` ، `deadband–0.25 → WEAK_*` ، زیر deadband یا conflict_count بالا → `NEUTRAL`.

**Confidence v2 [PROPOSED]:** حفظ سه عامل فعلی + افزودن: `mtf_agreement` (هم‌جهتی HTF-bias با direction)، `conflict_penalty` (وزن Evidenceهای خلاف جهت)، `regime_clarity` (|conf الصاقی RegimeDetector|)، `depth` (نسبت bars_used به حداقل لازم EMA200). فرمول وزنی — خود وزن‌های Confidence هم تابع فرایند بخش ۲۳.

## 19. Production-Ready Technical Analyst Prompt — [PROPOSED]

نسخهٔ ارتقایافتهٔ هم‌ساخت با فیلدهای واقعی `_TECH_HUMAN_TEMPLATE` (جایگزین `_TECH_SYSTEM_PROMPT` می‌شود؛ Human-Template فعلی شما باقی می‌ماند):

```text
SYSTEM
You are a Forex Technical Analyst specialized in Smart Money Concepts.
You receive a deterministic technical snapshot computed by a Python engine
(10 weighted factors -> score/confidence). Your ONLY job is interpretation:
strategy narrative, evidence handling, risks, uncertainty.

HARD CONSTRAINTS
1. Never recompute, second-guess, or "fix" any number. Treat every value as final.
2. Never invent indicators, levels, or patterns not present in the snapshot.
3. If a value is "N/A" or None, it is NOT evaluated — never guess it and never
   treat missing evidence as silent confirmation.
4. Never hide contradictions. If any component or the HTF trend opposes the
   direction, you MUST mention it explicitly.
5. You may NOT upgrade direction or score. You may only suggest extra caution
   (downgrade) and must say why.
6. Direction thresholds are fixed by the engine (deadband). Do not invent
   your own thresholds.
7. Confidence calibration: >=3 agreeing factor families -> keep given
   confidence; 2 -> describe as "moderate"; <=1 or HTF conflict -> describe
   as "low" and recommend standing aside unless price is at an active OB/FVG.
8. Output ONLY valid JSON matching the schema. No markdown fences, no prose.

ANTI-PATTERNS (do NOT do these)
- Calling RSI 55-70 "overbought" or 30-45 "oversold".
- Treating HTF ranging as a contradiction of an LTF trend (pullback context).
- Treating high ADX/CHOP trendiness as "volatility risk" by itself.
- Claiming a zone is "fresh" or "swept" unless the snapshot says so.
- Definitive language ("will", "guaranteed", "certain") in any market state.
- Recommending entries beyond the levels given (no invented SL/TP unless
  derived explicitly from an active OB/FVG/PDH-PDL level in the snapshot).
```

**[PROPOSED]** دو افزودنی کوچک به Human-Template: سطر `Regime:` (پس از پیاده‌سازی RegimeDetector) و سطر `Conflicts:` (از Evidence Ledger).

## 20. Structured Output Schema — [PROPOSED]

توسعهٔ `LLMStrategy` (نه جایگزینی — `TechnicalReport` ساختار خوبی دارد):

```python
class TechnicalNarrative(BaseModel):        # جایگزین LLMStrategy
    strategy: str                            # همان تعریف فعلی
    reasoning: str                           # همان تعریف فعلی
    supporting_evidence: list[str]           # ارجاع به نام فاکتورها/سطوح (مثلاً "smc_location: bullish OB 1.0842")
    contradicting_evidence: list[str]        # اجباری در صورت وجود؛ [] مجاز
    risks: list[str]                         # حداقل ۱ مورد؛ مثلاً "CHOP 66 — chop risk"
    uncertainty_notes: str                   # هر N/A/None باید اینجا ذکر شود؛ "" مجاز
    downgrade_suggested: bool = False        # فقط هشدار؛ score را تغییر نمی‌دهد

class TechnicalReport(BaseModel):           # توسعهٔ موجود
    direction: int                           # موقتاً حفظ؛ هدف: enum هفت‌حالته
    direction_label: str                     # "BULLISH" ... (P1)
    score: float; confidence: float
    regime: Optional[str]; htf_bias: Optional[str]
    evidence: list[EvidenceItem]             # از Ledger (deterministic)
    conflicts: list[str]
    as_of: datetime; bars_used: int; last_bar_closed: bool
    narrative: TechnicalNarrative
    llm_status: Literal["ok","fallback","rejected_inconsistent"]
```

**[PROPOSED]** Validation پس از LLM: اگر narrative با جهت/داده تناقض ساختاری داشت (مثلاً استراتژی SELL برای score مثبت) → یک retry → در تکرار، `llm_status="fallback"` و خروجی Deterministic معتبر می‌ماند (زیرساخت fallback فعلی شما این را ممکن می‌کند).

---

## 21. Existing Project Integration (KEEP / EXTEND / REFACTOR / REPLACE / IGNORE)

| جزء فعلی | برچسب | دلیل (با معیارهای Overengineering) |
|----------|-------|-------------------------------------|
| تفکیک Deterministic/LLM + `LLMStrategy` بدون Score | **KEEP** | هم‌تراز بهترین الگو (ForexFlow)؛ Explainability+Robustness |
| `None` ≠ `0` در `ComponentScores` | **KEEP** | کیفیت اطلاعات؛ فقط B4 باید هم‌راستا شود |
| `calculate_technical_metrics` (ساختار کلی ۱۰ فاکتور) | **EXTEND** | افزودن `data=None`/`mtf_context=None` برای Replay و کش؛ بدون تغییر رفتار پیش‌فرض |
| `_clamp`, `_last_indicator_value` | **KEEP** | ابزار ایمن |
| `_fetch_price_history` (منطق ری‌سیمپل 2h/4h) | **REFACTOR** | انتقال به `data_provider.py` + حذف کندل/باکت ناقص (L1/L2) + CandleCache (کاهش Information ریسک و هزینه) |
| فاکتور Trend (EMA+Supertrend) | **EXTEND** | افزودن وضعیت روند ساختاری (HH/HL) در P1؛ EMA-قسمت حفظ |
| فاکتور Momentum | **KEEP** | کافی؛ (اختیاری P1: sweet-spot ForexFlow) |
| فاکتور Volatility (ADX+CHOP) | **REFACTOR** | تغییر نام به `trend_quality` + ساخت `RegimeDetector` واقعی با ATR%/BBWidth (کاهش False Signal در رنج) |
| فاکتور Price Action (۱۰ CDL) | **EXTEND** | وزن‌دهی الگوها + در نظر گرفتن ۲-۳ کندل آخر (Signal Quality) |
| فاکتور Structure (فقط BOS) | **EXTEND** | افزودن CHOCH + تاریخچه رویداد (ارزان‌ترین بهبود؛ کاهش False Signals در بازگشت‌ها) |
| فاکتور SMC Location | **REFACTOR** | جریمهٔ Mitigated (B5) + Proximity نسبت به ATR + توضیح سطح |
| فاکتور Liquidity Sweep | **KEEP** | منطق recovery خوب است؛ (P1: EqualLevels) |
| فاکتور PDH/PDL | **EXTEND** | tol نسبی به ATR به‌جای 0.1% ثابت؛ (P2: PWH/PWL) |
| فاکتور OTE | **KEEP** | منطق درست 61.8–78.6 |
| فاکتور MTF Confluence | **REFACTOR** | B1/B4 + افزودن ساختار HTF؛ سپس EXTEND با Zone-overlap |
| `mtf_scanner` (نقش‌ها، MTFMatrix، `strongest`) | **EXTEND** | B2/B3 + کش + موازی‌سازی + تزریق به Analyzer |
| دیکشنری `weights` (hard-coded) | **REFACTOR** | انتقال به config + فرایند کالیبراسیون بخش ۲۳ (بهایر Backtest) |
| فرمول Confidence فعلی | **EXTEND** | افزودن عوامل MTF/تناقض/Regime/عمق (Confidence v2) |
| `direction` سه‌حالته + آستانه 0.1 | **REFACTOR** | enum هفت‌حالته + آستانهٔ مشترک config + گیت confidence |
| `_TECH_SYSTEM_PROMPT` | **REFACTOR** | جایگزینی با نسخهٔ بخش ۱۹ (Anti-patterns/قواعد) |
| `TechnicalAgent` chain (retry/strip/parser/fallback) | **KEEP** | زیرساخت درست؛ فقط parser به `TechnicalNarrative` |
| `smartmoneyconcepts` | **KEEP** | خروجی‌اش با نیاز شما هم‌پوشان است؛ شرط: pin نسخه + Golden-test خروجی‌ها (Robustness) |
| `pandas_ta_classic` | **KEEP** | — |
| yfinance به‌عنوان تنها منبع | **KEEP (P0)** → **EXTEND (P2)** | abstraction provider برای آیندهٔ bid/ask (OANDA) — فقط وقتی Backtest Spread-دار لازم شد |
| `HISTORY_PERIOD`، `HTF_WEIGHTS` | **REFACTOR** | حذف یا استفادهٔ واقعی (B3/B6) |
| ML (مسیر rex-ai) | **IGNORE (تا P2)** | بدون Baseline اثبات‌شده؛ Explainability را کاهش می‌دهد |
| Seasonality / GARCH / Session | **IGNORE (تا P2)** | اولویت پایین‌تر از P0/P1 |

---

## 22. Testing Strategy — [PROPOSED]

1. **Unit — دادهٔ ساختگی:** هر فاکتور با کندل‌های hand-crafted (BOS/CHoCH معلوم، FVG سه‌کندلی، sweep مصنوعی، retracement دقیق 70%) — پوشش ≥۹۰٪ منطق فاکتورها.
2. **Golden-file:** خروجی `calculate_technical_metrics` روی ۵ جفت‌ارز × ۵ TF ذخیره شود؛ هر تغییر الگوریتم → diff آگاهانه (نگه‌دارندهٔ Regression در برابر تغییر نسخهٔ `smartmoneyconcepts`/`pandas_ta_classic`).
3. **Anti-Lookahead:** برای t تصادفی، مقدار فاکتورها با `df.iloc[:t]` باید برابر مقدار با `df.iloc[:t+10]` در همان t باشد (استثنا: سوئینگ‌ها درون پنجرهٔ تأیید — باید مستند و قطعی شود). تست L1: سطر آخر پس از اعمال DataValidator همیشه بسته باشد.
4. **Contract-test LLM:** با LLM ماکت: schema-valid، رفتار با N/A، تناقض، retry/reject/fallback (`llm_status`).
5. **Determinism:** دو فراخوانی روی DataFrame یکسان → خروجی بایت‌به‌بایت یکسان (بدون وابستگی به زمان دیوار).
6. **Integration:** `scan_timeframes` روی EURUSD=X؛ صحت نقش‌ها و htf_bias با سناریوهای ساختگی (D1 صعودی/W1 نزولی → Mixed).

## 23. Backtesting Strategy — [PROPOSED]

**پیش‌نیاز (P0):** قابلیت Replay (`data=` ورودی) بدون آنکه رفتار live تغییر کند.

**موتور (P1):** بازپخش روزشمار/کندل‌شمار `calculate_technical_metrics` روی تاریخ؛ ثبت direction/score/confidence در هر گام؛ ارزیابی جهت نسبت به بازده افق‌های k-کندلی (3/10/30) — چون هنوز Entry/SL/TP ندارید، ابتدا **Signal-Level Backtest** (hit-rate جهت،Information Coefficient: corr(score_t, return_{t→t+k}))، سپس در فاز بعد Trade-Level با فرض‌های ورود/خروج ATR-محور. هزینه‌ها: مدل bp (الگوی PyThalesians) + سقف Spread ثابت نماد (تا آمدن bid/ask). قاعدهٔ محافظه‌کارانهٔ FXGuru معکوس: در ابهام، سیگنال حساب نشود.

**فرایند کالیبراسیون وزن‌ها (پاسخ مستقیم به Prompt شما):**
1. Baseline: همان وزن‌های فعلی + نسخهٔ وزن-مساوی — هر دو ثبت شوند.
2. Evidence منفرد: هر فاکتور تنها → IC و hit-rate روی ≥۳ سال × ≥۵ جفت‌ارز.
3. Walk-Forward: بهینهٔ وزن روی پنجرهٔ ۱۸ ماه → آزمون ۳ ماه بعد → غلتان؛ فقط توزیع out-of-sample گزارش می‌شود.
4. Sensitivity: هر وزن ±۳۰٪ — وزن حساس → ساده‌سازی/حذف؛ آستانه‌های deadband/tol هم همین‌طور.
5. پذیرش: تغییر وزن فقط با برتری در ≥۶۰٪ پنجره‌های out-of-sample و افت نه‌در-نمونه.
6. وزن‌های شرطی بر Regime فقط بعد از تثبیت مراحل ۱–۵.

**ضد-Lookahead در Backtest:** هیچ `bfill`/`shift(-1)` (نمونه‌های واقعی: rex-ai/PyThalesians)؛ سوئینگ/BOS با همان تأخیر تأیید؛ کندل باز هرگز؛ normalizerها فقط از پنجرهٔ گذشته؛ عدم استفادهٔ آینده از `MitigatedIndex` (این فیلد post-hoc است و در Replay باید تا t بریده شود — نکتهٔ ظریف و مهم [INFERRED]).

## 24. Risks

| ریسک | شدت | نوع |
|------|------|------|
| وزن‌ها/آستانه‌های بدون Evidence (وضعیت فعلی) | بحرانی | [OBSERVED] وضعیت + [PROPOSED] اصلاح ۲۳ |
| کندل باز آخر (L1/L2) | بالا | [OBSERVED/INFERRED] |
| B1–B6 (خودهمبستگی W1، آستانه‌های دوگانه،…) | بالا | [OBSERVED] |
| تغییر رفتار کتابخانهٔ `smartmoneyconcepts` در آپدیت | متوسط | [INFERRED] → pin + golden-test |
| MitigatedIndex در Replay (شکاف آینده در دادهٔ کتابخانه) | متوسط | [INFERRED] |
| yfinance محدودیت (بدون bid/ask، قطعی سرویس، تفکیک H2/H4 مصنوعی) | متوسط | [OBSERVED] → abstraction |
| Overfitting در کالیبراسیون وزن | بالا | [PROPOSED] قواعد ۲۳ |
| LLM فارغ از قواعد، جهت بپیچد | متوسط | [PROPOSED] downgrade-only + validator |
| پیچیدگی Zyadi: Evidence Ledger/Regime اگر بدون تست اضافه شود | متوسط | [PROPOSED] ترتیب P0 قبل از P1 |
| AGPL بودن ForexFlow | متوسط | [OBSERVED] — فقط ایده/الگوریتم؛ کد copy نشود |

## 25. Implementation Roadmap — [PROPOSED]

### P0 — ضروری (صحت و اعتمادپذیری؛ بدون قابلیت جدید)
1. رفع B1–B6 (W1-HTF، آستانهٔ مشترک direction در یک ثابت، حذف/استفادهٔ HTF_WEIGHTS، برچسب Not-Evaluated به‌جای Ranging، جریمهٔ Mitigated، حذف کدهای مرده/یکسان‌سازی fallback).
2. Anti-Lookahead: حذف کندل/باکت ناقص (L1/L2) + فیلدهای `as_of/bars_used/last_bar_closed`.
3. افزودن `ATR(14)` به metrics (پایهٔ tolها و Regime آینده) + نسبت‌سازی tol PDH/PDL و Proximity به ATR.
4. `data_provider.py` + `CandleCache` (کاهش ۱۳→~۷ دانلود) + `DataValidator`.
5. قابلیت Replay (`data=`, `mtf_context=`) — رفتار live تغییر نکند.
6. تست‌های ۲۲ (unit حداقل برای فاکتورها + anti-leakage + determinism).

### P1 — مهم (کیفیت سیگنال و شفافیت)
1. CHOCH + تاریخچهٔ Structure + برچسب سوئینگ (بخش ۱۰).
2. `regime.py` (RegimeDetector با confidence) + تغییر نام فاکتور volatility → trend_quality + رفتار شرطی سبک (مثلاً جریمهٔ رنج در confidence).
3. `evidence.py`: Evidence Ledger + `explanation` per فاکتور + `conflicts[]` + گزارش `score_raw`/`score_evaluated`.
4. `smc_quality.py`: Freshness (عمق mitigation) + Proximity (ATR-relative) + در نظر گرفتن displacement (در صورت امکان از خروجی ob).
5. MTF v2 (بخش ۱۲: ساختار HTF در confluence، کش مشترک، تزریق MTFMatrix).
6. Confidence v2 + direction هفت‌حالته با گیت confidence.
7. `backtest/`: Signal-level (IC/hit-rate) → فرایند کالیبراسیون وزن‌ها (بخش ۲۳).
8. Prompt v2 (بخش ۱۹) + `TechnicalNarrative` + validator/fallbackِ `llm_status`.
9. Golden-tests برای pin کتابخانه‌ها.

### P2 — بعداً
1. S&D Zone کامل با ۷ Odds Enhancer + Premium/Discount + EqualLevels.
2. Currency Strength Index (الگوی rex-ai) به‌عنوان Evidence خانوادهٔ Correlation.
3. Session/Kill-zone؛ Seasonality (PyThalesians) به‌عنوان Context.
4. GARCH برای پیش‌بینی Volatility → ورودی Regime.
5. الگوهای LLM پیشرفته: Debate (Bull/Bear/Judge) و Reflection — پس از تثبیت لایهٔ تک‌عاملی.
6. Provider دوم (OANDA) برای bid/ask و Backtest Trade-level با Spread واقعی.
7. ارزیابی ML فقط پس از Basline بالغ.

---

## پیوست: شواهد قابل راستی‌آزمایی

- **فایل شما:** تمام ارجاعات B1–B6/L1–L4 با شمارهٔ بخش کد (بخش‌های ۲.۳–۲.۸ و ۱۶) مشخص شده‌اند.
- **ForexFlow:** `packages/shared/src/{smc-detector,zone-detector,zone-scorer,smc-scorer,confluence-scorer,confluence-scoring,regime-detector,trend-detector,fibonacci-calculator,technical-indicators}.ts` · `packages/types/src/index.ts` (TIMEFRAME_SET_MAP) · `apps/daemons/src/ai-trader/{prompt-builder,strategy-engine}.ts` · `apps/daemons/src/trade-finder/{scanner,entry-monitor}.ts` · `apps/daemons/src/tv-alerts/ai-signal-filter.ts`
- **FXGuru:** `technicals/{indicators,patterns}.py` · `bot/{candle_manager,technicals_manager}.py` · `simulation/guru_tester.py`
- **PyThalesians (fork ctolib):** `pythalesians/timeseries/techind/techindicator.py` · `pythalesians/timeseries/calcs/timeseriescalcs.py` · `pythalesians/backtest/cash/cashbacktest.py` · `pythalesians/economics/seasonality/seasonality.py`
- **rex-ai:** `docker/rex-ai-data/{indicators,tendency,volatility}.py` · `systems/s1/src/{predictions,risk_manager}.py` · `systems/s1/src/model/m4.py`
