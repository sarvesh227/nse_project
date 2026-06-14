# 🚀 NSE ORB Scanner — Multi-Strategy Algorithmic Screener

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green.svg)](https://fastapi.tiangolo.com)
[![XGBoost](https://img.shields.io/badge/XGBoost-ML-orange.svg)](https://xgboost.readthedocs.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A **real-time algorithmic stock screener** for the Indian stock market (NSE) that combines Opening Range Breakout detection, multi-stage investment funnels, and XGBoost machine learning models to identify high-probability trading and investment opportunities across 50+ NSE F&O stocks.

---

## ✨ Key Features

- **4 Strategy Modes** — ORB (intraday), Investment (2–3 months), Hybrid AI, and Pure ML
- **Real-Time Scanning** — Scans 50+ NSE F&O stocks in <5 seconds via Angel One SmartAPI
- **Smart Filtering** — Volume (>500K), Gap (>0.3%), Range (<5%) with configurable thresholds
- **Deterministic Scoring Engine (0–100)** — Weighted algorithm across R:R, Volume, Gap, Range, and Signal
- **XGBoost ML Models** — Trained on 5 years of historical data across 3 time horizons
- **Hybrid AI Funnel** — Rule-based filters + ML prediction + news sentiment + market regime detection
- **6-Stage Investment Funnel** — Liquidity → Trend → Momentum → 52W-High → Quality → Risk/Reward
- **Automated Trade Plans** — Deterministic Entry/Stop/Target with exact Risk:Reward ratios
- **FastAPI Simulation API** — Time-travel backtesting at any historical datetime
- **Pro Terminal UI** — Rich library with color-coded tables, score bars, and trade plan panels

---

## 🚀 Quick Start

### 1. Clone & Setup

```bash
git clone https://github.com/sarvesh227/nse_project.git
cd nse_project
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

### 2. Configure Angel One API

Copy the example env file and add your Angel One credentials:

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
ANGEL_API_KEY=your_api_key
ANGEL_CLIENT_ID=your_client_id
ANGEL_PASSWORD=your_password
ANGEL_TOTP_SECRET=your_totp_secret
```

### 3. Download Scrip Master

Download the Angel One scrip master JSON and place it in the project root:

```
https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json
```

Save as `angel_scrip_master.json` in the project directory.

### 4. Run

```bash
# Intraday ORB Scanner (auto-refreshes every 60s)
python main.py

# Multi-mode runner
python run.py orb        # Opening Range Breakout (intraday)
python run.py invest     # Medium-term Investment Funnel (2-3 months)
python run.py hybrid     # Investment Funnel + AI Prediction
python run.py ml         # Pure XGBoost ML Predictor (5-10 days)
```

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         run.py (CLI)                            │
│              orb | invest | hybrid | ml                         │
└────────────────────────┬────────────────────────────────────────┘
                         │
        ┌────────────────┼────────────────────┐
        ▼                ▼                    ▼
  ┌──────────┐    ┌────────────┐      ┌────────────┐
  │ ORB      │    │ Investment │      │ Hybrid AI  │
  │ Strategy │    │ Strategy   │      │ Strategy   │
  └────┬─────┘    └─────┬──────┘      └──┬───┬─────┘
       │                │               │   │
       ▼                ▼               ▼   ▼
  ┌──────────────────────────┐   ┌──────────────┐
  │      data_feed.py        │   │  ML Engine   │
  │   (Angel One SmartAPI)   │   │  (XGBoost)   │
  └──────────┬───────────────┘   └──────┬───────┘
             │                          │
             ▼                          ▼
  ┌──────────────────┐        ┌──────────────────┐
  │   scanner.py     │        │  ml/dataset.py   │
  │   scorer.py      │        │  ml/train.py     │
  │   trade_plan.py  │        │  ml/benchmark.py │
  └────────┬─────────┘        │  ml/news_sent..  │
           │                  └──────────────────┘
           ▼
  ┌──────────────────┐        ┌──────────────────┐
  │   display.py     │        │  api/server.py   │
  │   (Rich UI)      │        │  (FastAPI)       │
  └──────────────────┘        └──────────────────┘
```

---

## 📊 Scoring Engine (0–100)

| Factor   | Weight | Perfect Score         |
|----------|--------|-----------------------|
| R:R      | 30 pts | ≥ 4:1                 |
| Vol-X    | 25 pts | ≥ 2x average volume   |
| Gap      | 20 pts | 0.5–2.0% (sweet spot) |
| Range    | 15 pts | ≤ 0.75% (tight ORB)   |
| Signal   | 10 pts | LONG/SHORT confirmed  |

**Score Colors:** 🟢 80+ Elite · 🟡 60–79 Strong · 🟠 40–59 Watch · 🔴 <40 Pass

---

## 🧠 ML Pipeline

### Feature Engineering (11 features)

| Category          | Features                                    |
|-------------------|---------------------------------------------|
| Momentum          | `Ret_5d`, `Ret_10d`, `Ret_20d`, `Ret_60d`  |
| Trend Distance    | `Dist_SMA_20`, `Dist_SMA_50`               |
| Oscillator        | `RSI_14`                                    |
| Compression       | `Compression_20`, `Vol_Contraction`         |
| Breakout Proximity| `Dist_High_60`                              |
| Volume            | `Vol_Ratio` (5-day / 20-day)                |

### Training

```bash
python ml/train.py
```

Trains 3 XGBoost models with GridSearchCV hyperparameter optimization:

| Model      | Horizon  | Target              |
|------------|----------|---------------------|
| `intraday` | 1 day    | >1.5% return        |
| `swing`    | 5 days   | >4.0% return        |
| `invest`   | 60 days  | >15.0% return       |

### Benchmarking

```bash
python ml/benchmark.py --dates "2024-06-15,2024-10-15,2025-02-15"
```

---

## 🔬 Investment Funnel (6 Stages)

Stocks pass through a sequential elimination pipeline:

| Stage | Filter               | Criteria                                         |
|-------|----------------------|--------------------------------------------------|
| A     | Liquidity & Price    | >150K avg volume, >₹30, >₹5Cr traded value      |
| B     | Trend Alignment      | Price > SMA50 > SMA100 > SMA200                  |
| C     | Momentum             | 3M >3%, 6M >8%, 12M >10%, RS positive vs Nifty   |
| D     | 52W-High Proximity   | Within 10% of 52-week high or recent breakout     |
| E     | Quality Gate         | ATR% <6.5%, drawdown <40%, no parabolic move      |
| F     | Risk/Reward          | Risk <12%, minimum R:R viable                     |

---

## 🌐 Simulation API

```bash
python api/server.py
```

Starts a FastAPI server at `http://localhost:8000` with an interactive dashboard.

### Endpoints

| Endpoint     | Description                                    |
|--------------|------------------------------------------------|
| `GET /`      | Interactive HTML dashboard                     |
| `GET /simulate` | Run strategy at a specific historical datetime |
| `GET /future`   | Fetch future data after a cutoff point         |

**Example:**
```
GET /simulate?symbol=RELIANCE.NS&datetime=2024-04-15T09:30:00&strategy=hybrid
```

---

## 📁 Project Structure

```
nse_project/
├── main.py                  # ORB scanner entry point (auto-refresh)
├── run.py                   # Multi-mode CLI runner
├── config.py                # Strategy parameters & watchlist
├── scanner.py               # ORB detection + filtering
├── scorer.py                # 0-100 weighted scoring engine
├── display.py               # Rich terminal UI (tables, panels)
├── trade_plan.py            # Entry/Stop/Target generator
├── data_feed.py             # Angel One SmartAPI data layer
├── angel_client.py          # TOTP auth & session management
├── angel_token_map.py       # Symbol → token lookup from scrip master
├── universe.py              # Stock universe definitions
├── backtest.py              # Backtesting engine
├── test_api.py              # API test suite
│
├── strategies/
│   ├── base.py              # Abstract Strategy interface
│   ├── orb_strategy.py      # Opening Range Breakout
│   ├── investment_strategy.py # 6-stage investment funnel
│   ├── hybrid_strategy.py   # AI-augmented investment funnel
│   ├── swing_strategy.py    # Swing trading strategy
│   └── ml_strategy.py       # Pure XGBoost predictor
│
├── ml/
│   ├── dataset.py           # Feature engineering & label generation
│   ├── train.py             # Multi-horizon XGBoost training
│   ├── benchmark.py         # Automated performance benchmarking
│   └── news_sentiment.py    # Google News sentiment analysis
│
├── core/
│   └── simulator.py         # Time-based simulation engine
│
├── api/
│   ├── server.py            # FastAPI simulation endpoints
│   └── dashboard.html       # Interactive web dashboard
│
├── requirements.txt
├── .env.example             # Environment variable template
└── .gitignore
```

---

## 🔧 Tech Stack

| Layer            | Technologies                                          |
|------------------|-------------------------------------------------------|
| **Language**     | Python 3.10+                                          |
| **Data Source**  | Angel One SmartAPI (real-time + historical OHLCV)     |
| **ML/AI**        | XGBoost, scikit-learn, joblib, GridSearchCV            |
| **Data**         | pandas, NumPy                                         |
| **Auth**         | pyOTP (TOTP 2FA), python-dotenv                       |
| **Terminal UI**  | Rich (tables, panels, progress bars, color themes)    |
| **Web API**      | FastAPI, Uvicorn, CORS middleware                     |
| **Sentiment**    | BeautifulSoup4, requests (Google News scraping)       |

---

## 📈 Sample Output

```
SYMBOL     PRICE      CHG%    GAP%   ORB-H      ORB-L     RANGE  SIGNAL  VOL     VOL-X  R:R    SCORE
TATASTEEL  ₹152.30   +1.45%  +0.85%  ₹153.20   ₹148.20   3.4%   ▲LONG   12.5L   2.1x   3.2:1  ████│░░ 87
NTPC       ₹385.40   +0.92%  +0.45%  ₹387.10   ₹382.50   1.2%   ◆WATCH  8.2L    1.8x   2.1:1  ██│░░░│ 68
```

---

## 📝 License

This project is for educational and research purposes.

## 🤝 Connect

Built by **Sarvesh** — feel free to open issues or contribute!

⭐ Star this repo if you find it useful!
