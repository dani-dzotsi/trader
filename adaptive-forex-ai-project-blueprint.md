# Adaptive Forex AI

## Complete Project Blueprint, Architecture, Requirements, and Phase 1 Implementation Handoff

**Document purpose:** This document consolidates the project decisions,
requirements, architecture, safety principles, implementation plan,
repository structure, initial code, and agent handoff instructions
discussed so far. It is intended to be exported into a coding agent's
workspace and used as the project's working specification.

**Working project name:** Adaptive Forex AI\
**Initial broker:** Exness\
**Trading platform:** MetaTrader 5 (MT5)\
**Initial market:** Forex\
**Initial instrument:** EURUSD\
**Trading style:** Swing trading\
**Execution objective:** Autonomous trading, subject to hard risk
controls\
**Learning objective:** Learn from both winning and losing trades\
**Development approach:** Develop core application locally on Ubuntu;
validate MT5 integration in a compatible terminal environment; later
deploy to a Windows VPS if required.

------------------------------------------------------------------------

# 1. Executive Summary

Build an autonomous, machine-learning-assisted Forex trading system that
connects to MetaTrader 5, observes market conditions, generates and
evaluates trading opportunities, executes authorized trades, monitors
positions, records outcomes, and improves its strategy through a
controlled machine-learning research and model-promotion process.

This is not intended to be a basic Expert Advisor with a few indicators.
It is a modular trading application with separate responsibilities for:

1.  Market data collection.
2.  Feature engineering and market-regime detection.
3.  Strategy and signal generation.
4.  Machine-learning evaluation.
5.  Risk authorization.
6.  Trade execution and reconciliation.
7.  Trade outcome analysis.
8.  Model training, evaluation, versioning, and rollback.
9.  Monitoring and operational controls.

The learning engine must not make uncontrolled changes to live trading
behaviour after individual losses. It should form hypotheses from
accumulated evidence, test candidate changes using chronological
historical data and forward/demo evaluation, and promote only candidates
that pass defined validation criteria.

The first milestone is infrastructure and MT5 integration, not AI
strategy development or autonomous live trading.

# 2. Finalized Product Requirements

## 2.1 Confirmed decisions

  -----------------------------------------------------------------------
  Area                                Decision
  ----------------------------------- -----------------------------------
  Project                             Adaptive Forex AI

  Broker                              Exness

  Trading platform                    MetaTrader 5

  Asset class                         Forex

  Initial instrument                  EURUSD

  Expansion                           Other major Forex pairs after
                                      validation

  Trading style                       Swing trading

  Initial timeframes                  H1 and H4

  Execution                           Autonomous, subject to risk
                                      authorization and system safeguards

  Learning                            Learn from both wins and losses

  Development                         Local development on Ubuntu

  MT5 integration testing             Compatible MT5 terminal environment

  Later deployment                    Windows VPS is the planned
                                      straightforward production option

  Backend language                    Python

  API framework                       FastAPI

  Database                            PostgreSQL

  Data processing                     Pandas and NumPy

  Initial ML                          Scikit-learn and XGBoost

  Later ML experiments                PyTorch, only when justified

  Model tracking                      MLflow

  Database migrations                 Alembic

  Initial orchestration               Simple application loop /
                                      APScheduler where suitable

  Frontend                            React + TypeScript, after core
                                      trading pipeline

  Initial account                     Exness demo account only
  -----------------------------------------------------------------------

## 2.2 Product objective

The system should be able to:

-   Collect current and historical market data from MT5.
-   Calculate technical and statistical features.
-   Identify market regimes such as trending, ranging, and
    high-volatility conditions.
-   Generate candidate trading opportunities.
-   Estimate the quality and expected outcome of candidate trades.
-   Apply independent risk checks before execution.
-   Place, monitor, modify, and close trades through MT5.
-   Reconcile internal trade records against actual broker/terminal
    state.
-   Store every decision, including decisions not to trade.
-   Evaluate both winning and losing trades.
-   Identify recurring patterns and strategy weaknesses.
-   Train candidate ML models using historical observations.
-   Evaluate candidate models using leakage-safe chronological
    validation.
-   Promote validated models with version tracking and rollback.
-   Expose system health and trading performance through an API and
    dashboard.

## 2.3 Explicit non-goals for the first version

Do not initially build:

-   Multi-broker support beyond keeping the adapter boundary
    broker-independent.
-   Multiple asset classes.
-   Many currency pairs before EURUSD has been validated.
-   Unrestricted reinforcement learning.
-   A model that directly controls broker execution without risk
    authorization.
-   A complex microservices architecture.
-   A sophisticated frontend before the trading pipeline is reliable.
-   Live-money autonomous trading before adequate demo validation.

# 3. Critical Platform and Operating-System Considerations

The developer's primary development computer runs Ubuntu 26.04. The MT5
integration needs to be designed with this constraint in mind.

## 3.1 Important compatibility distinction

The official MetaTrader 5 Python package is designed to communicate with
an installed MetaTrader 5 terminal through the terminal's integration
mechanism. The commonly documented official Python integration is
Windows-oriented. Do not assume that installing `MetaTrader5` with pip
on native Ubuntu will provide a supported working integration.

The MT5 desktop terminal is also primarily a Windows application.
Wine-based operation may be possible in some environments, but it should
not be treated as a guaranteed or production-supported foundation
without testing.

## 3.2 Recommended development architecture

Keep the core application portable and independent of the MT5 terminal.

**Ubuntu development environment:** - Python application and business
logic. - FastAPI. - PostgreSQL in Docker. - Market feature
calculations. - Strategy logic. - Risk calculations. - ML training and
evaluation. - Unit tests and mock terminal tests. - Dashboard
development.

**MT5 adapter environment:** - Exness MT5 terminal. - MT5-specific
connector. - Account and symbol validation. - Market data retrieval. -
Demo order submission and reconciliation.

The initial straightforward route is to run the terminal and Python MT5
adapter on Windows, then later move the same adapter/application to a
Windows VPS.

## 3.3 Possible Linux-first integration alternative

To reduce dependence on Windows during development, investigate a
separate MQL5 Expert Advisor (EA) connector:

-   The EA runs inside MT5.
-   The EA reads market data and account/position state.
-   The EA sends normalized messages to a Python service through an
    agreed protocol, such as HTTP using MQL5's `WebRequest`.
-   The Python service performs feature engineering, strategy
    evaluation, ML inference, and risk calculations.
-   The Python service returns an authorized action.
-   The EA validates the response and performs MT5-specific execution.
-   The EA reports execution results back to the Python service.

This still requires an MT5 terminal environment. It does not magically
make the MT5 terminal native to Ubuntu. However, it can keep the main
Python application on Ubuntu and isolate terminal-specific execution in
MQL5. It is a viable alternative architecture to investigate if a
Windows desktop/VPS is a major blocker.

Security requirements for this bridge: - Authenticate every request. -
Use request IDs and idempotency keys. - Validate all commands and
parameters. - Do not expose an unauthenticated execution endpoint. - Use
TLS when communication leaves localhost/private network. - Reject stale,
duplicated, malformed, or unauthorized commands. - Keep risk enforcement
at the execution boundary as well as in the Python service. - Define
timeout and reconnect behaviour. - Never assume an HTTP success means a
broker order was filled.

The coding agent should compare the Windows Python adapter and MQL5 EA
bridge before committing to the production integration path. Keep the
rest of the application independent of that decision.

# 4. High-Level Architecture

The logical architecture is:

``` text
                         EXNESS / MT5
                              |
                    MT5 Terminal / Adapter
                              |
                    Market & Account Data
                              |
                              v
+----------------------------------------------------------+
|                  PYTHON TRADING APPLICATION              |
|                                                          |
|  +----------------+      +-----------------------------+ |
|  | Market Data    |----->| Feature Engineering         | |
|  | Collector      |      | Indicators / Regime         | |
|  +----------------+      +-----------------------------+ |
|                                      |                   |
|                                      v                   |
|                         +---------------------------+    |
|                         | Strategy / Signal Engine  |    |
|                         +---------------------------+    |
|                                      |                   |
|                                      v                   |
|                         +---------------------------+    |
|                         | ML Opportunity Evaluator  |    |
|                         +---------------------------+    |
|                                      |                   |
|                                      v                   |
|                         +---------------------------+    |
|                         | Independent Risk Engine   |    |
|                         +---------------------------+    |
|                                      |                   |
|                                      v                   |
|                         +---------------------------+    |
|                         | Execution Manager         |----+----> MT5
|                         +---------------------------+    |
|                                                          |
|  +----------------+     +-----------------------------+  |
|  | Trade Observer |---->| Outcome Analysis            |  |
|  +----------------+     +-----------------------------+  |
|                                      |                   |
|                                      v                   |
|                         +---------------------------+    |
|                         | ML Training / Experiments |    |
|                         +---------------------------+    |
|                                      |                   |
|                                      v                   |
|                         +---------------------------+    |
|                         | Validation / Model Registry|   |
|                         +---------------------------+    |
+----------------------------------------------------------+
                              |
                              v
                       POSTGRESQL
                              |
                              v
                    API / MONITORING DASHBOARD
```

The learning path and live execution path are related but must remain
independently controlled.

## 4.1 Architectural boundaries

### Market Data Collector

Collects: - OHLC candles. - Tick data where required. - Bid and ask. -
Spread. - Tick volume. - Symbol specifications. - Trading session/time
information. - Account and position state when needed.

### Feature Engineering

Converts raw observations into model-usable features: - RSI. - MACD. -
EMA 20 and EMA 50 initially. - ATR. - ADX. - Spread and transaction-cost
features. - Candle body/range ratios. - Distance from moving averages. -
Session indicators. - Volatility measures. - Trend and regime features.

Feature calculations must be reproducible. Store or be able to
reconstruct the exact feature values used at each decision timestamp.

### Market Regime Classifier

Initial regimes: - Trending upward. - Trending downward. -
Ranging/sideways. - High volatility / abnormal conditions.

Regime classification is a feature for decision-making, not a guarantee
about future price direction.

### Strategy Engine

Generates candidate setups using explicit, testable rules. It should
produce BUY, SELL, or HOLD/no-trade outcomes.

Start with one simple baseline swing strategy. Do not add many
strategies before the data and execution foundation is reliable.

### ML Opportunity Evaluator

Evaluates candidate opportunities. It may estimate: - Probability of
target being reached before stop. - Expected net outcome after
transaction costs. - Suitability of the current market regime for the
strategy.

The strategy engine proposes opportunities; the ML layer evaluates them.
The ML model does not bypass risk controls.

### Risk Engine

Has final authority over trade authorization. It must be independent
from ML predictions and strategy signals.

### Execution Manager

Submits requests, checks responses, tracks order/deal/position
identifiers, reconciles broker state, handles failures, and recovers
after restarts.

### Learning Engine

Observes all decisions and outcomes, analyzes patterns, trains candidate
models, and manages model promotion.

### Monitoring/API

Provides system health, account/position visibility, trading metrics,
model information, logs, and an emergency stop control.

# 5. Technology Stack

  -----------------------------------------------------------------------
  Responsibility                      Technology
  ----------------------------------- -----------------------------------
  Trading platform                    MetaTrader 5

  Broker                              Exness

  MT5 adapter                         Official MetaTrader5 Python package
                                      on compatible Windows environment,
                                      or MQL5 EA bridge

  Core backend                        Python

  API                                 FastAPI

  Database                            PostgreSQL

  ORM                                 SQLAlchemy 2.x

  Migrations                          Alembic

  Data processing                     Pandas, NumPy

  Initial ML                          Scikit-learn

  Gradient boosting                   XGBoost

  Later deep learning                 PyTorch, if justified

  Experiment tracking                 MLflow

  Testing                             Pytest

  Linting/formatting                  Ruff

  Frontend later                      React + TypeScript

  Local database runtime              Docker Compose

  Later production terminal           Windows VPS
  -----------------------------------------------------------------------

Use Python for the first version. Do not introduce Go merely for the
sake of adding another service. The Python ecosystem is more suitable
for the project's initial ML and data-processing requirements.

# 6. Trading Requirements

## 6.1 Initial market scope

Start with: - Broker: Exness. - Platform: MT5. - Account: demo. -
Symbol: EURUSD, discovered and validated through the terminal. - Primary
analysis timeframe: H4. - Entry/confirmation timeframe: H1. - Style:
swing trading.

The broker may expose a symbol with a suffix or other variation. Do not
assume the exact symbol is always `EURUSD`. Discover available symbols
through MT5 and configure the selected broker symbol explicitly.

Expand to other major pairs only after EURUSD has passed defined
data-quality, execution, risk, and strategy-validation criteria.

## 6.2 Trading decision lifecycle

``` text
Market data received
        |
        v
Data quality validation
        |
        v
Feature calculation
        |
        v
Market regime classification
        |
        v
Strategy generates candidate
        |
        v
ML evaluates candidate
        |
        v
Risk engine authorizes/rejects
        |
        +---- Rejected ---> Record decision and reason
        |
        v
Execution manager validates request
        |
        v
MT5 order submission
        |
        v
Verify broker/terminal result
        |
        v
Monitor position
        |
        v
Close / stop / target / manual broker-side closure
        |
        v
Reconcile and record realized outcome
        |
        v
Learning and evaluation pipeline
```

## 6.3 Decision record

Every decision must be recorded, including HOLD and rejected
opportunities.

Illustrative decision:

``` json
{
  "symbol": "EURUSD",
  "direction": "BUY",
  "timeframe": "H1",
  "strategy": "trend_following",
  "entry_price": 1.08500,
  "stop_loss": 1.08200,
  "take_profit": 1.09100,
  "model_version": "v1.3",
  "decision": "ACCEPT"
}
```

The prices and model values above are examples only, not trading
recommendations or live signals.

Store: - Unique decision ID. - Timestamp in UTC. - Symbol and
timeframe. - Feature snapshot or immutable feature reference. - Strategy
and strategy version. - Proposed direction. - Proposed entry, stop, and
target. - ML model version and output. - Risk decision and reason. -
Execution outcome, if submitted. - Later realized outcome.

# 7. Risk Management Requirements

Risk management is a hard safety boundary, not a machine-learning
feature.

The initial `.env.example` values discussed were: -
`MAX_RISK_PER_TRADE=0.005` - `MAX_DAILY_LOSS=0.02` - `MAX_DRAWDOWN=0.05`

These are provisional engineering defaults for demo testing only. They
are not recommended investment allocations or proof that the system is
safe. They must be reviewed, tested, and made configurable before use.

The risk engine must check: 1. Account is the configured account. 2.
Account is a demo account during development. 3. Trading is enabled
explicitly. 4. Terminal is connected and trading is permitted. 5. Market
is tradable. 6. Symbol is selected and valid. 7. Bid/ask and spread are
available and within configured limits. 8. Stop-loss is valid and on the
correct side of entry. 9. Position size is calculated using broker
contract/tick specifications. 10. Free margin is sufficient. 11. Maximum
risk per trade is not exceeded. 12. Daily loss limit has not been
reached. 13. Maximum drawdown limit has not been reached. 14. Exposure
and correlated positions are within limits. 15. Duplicate or overlapping
positions are handled according to policy. 16. No stale or duplicate
execution request is being processed.

Required controls: - Maximum risk per trade. - Maximum daily loss. -
Maximum account drawdown. - Maximum open positions. - Maximum aggregate
exposure. - Maximum spread. - Maximum slippage where measurable. -
Emergency stop/circuit breaker. - Trading-disabled default. - Demo-only
enforcement during development. - Recovery and reconciliation after
connection loss.

The ML engine must never override the risk engine. If the risk engine is
unavailable or cannot establish account state, reject new trades.

# 8. Learning and Machine-Learning Architecture

## 8.1 Learning from wins and losses

A loss does not automatically mean the strategy was wrong. A good
strategy can have losing trades. A winning trade does not necessarily
mean the decision was good; it may be an outcome of chance or favourable
noise.

Evaluate both winning and losing trades in context.

For each completed trade, record: - Entry features. - Exit features
where useful. - Market regime. - Strategy and strategy version. - Model
version and prediction. - Planned risk and reward. - Actual entry and
exit. - Gross and net P&L. - Spread, commission, swap, and slippage
where available. - Holding duration. - Exit reason. - Whether the trade
followed the intended execution rules.

## 8.2 Learning pipeline

``` text
Trade/decision observations
          |
          v
Outcome calculation and reconciliation
          |
          v
Dataset construction
          |
          v
Pattern analysis and hypothesis generation
          |
          v
Candidate strategy/model training
          |
          v
Chronological validation
          |
          v
Backtest with realistic trading costs
          |
          v
Forward/demo evaluation
          |
          v
Compare with current champion
          |
     +----+----+
     |         |
   Fails     Passes
     |         |
  Archive   Approve promotion
               |
               v
        Versioned deployment
               |
               v
          Rollback path
```

## 8.3 Initial ML models

Start with: - Logistic Regression: interpretable baseline. - Random
Forest: baseline nonlinear classification. - XGBoost: candidate model
for tabular trading features. - Isolation Forest: optional anomaly
detection.

Do not begin with deep learning or reinforcement learning. Consider
LSTM, other neural models, or reinforcement learning only after simpler
models have been tested and shown limitations that justify the added
complexity.

## 8.4 Model targets

Potential initial model targets: 1. Probability that a candidate trade
reaches its target before its stop. 2. Expected net outcome after
transaction costs. 3. Suitability of the market regime for the strategy.

Do not use simple next-candle direction prediction as the sole
objective. A directional prediction can be correct and still produce a
losing trade after spread, slippage, stop distance, and reward/risk are
considered.

## 8.5 Validation requirements

-   Use chronological train/validation/test splits.
-   Never randomly shuffle time-series observations for ordinary
    train/test splitting.
-   Prevent future data leakage in features and labels.
-   Consider purging/embargo where labels overlap in time.
-   Include spread, commission, swap, and slippage assumptions.
-   Compare candidate models against a baseline/champion.
-   Use out-of-sample and forward/demo evaluation.
-   Track model versions, datasets, features, parameters, and metrics.
-   Keep a rollback mechanism.
-   Do not promote a model based only on win rate.

Useful reference: Scikit-learn `TimeSeriesSplit` documentation:
https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html

# 9. Performance Metrics

Measure the complete strategy and execution system.

  -----------------------------------------------------------------------
  Metric                              Definition / purpose
  ----------------------------------- -----------------------------------
  Win rate                            Share of closed trades with
                                      positive net outcome

  Profit factor                       Gross profit divided by gross loss

  Maximum drawdown                    Largest peak-to-trough decline

  Expectancy                          Average expected net result per
                                      trade

  Sharpe ratio                        Risk-adjusted performance measure

  Average R-multiple                  Average trade result relative to
                                      initial risk

  Slippage                            Difference between expected and
                                      actual execution

  Average holding time                Typical duration of positions

  Model calibration                   Whether predicted probabilities
                                      correspond to observed frequencies

  Trade frequency                     Number of trades over a period

  Exposure                            Current and aggregate position
                                      exposure

  Rejection rate                      Share of candidates rejected by
                                      risk or policy checks
  -----------------------------------------------------------------------

A higher win rate does not necessarily indicate a better strategy. A
model can win more often while losing substantially more on its losing
trades. Compare net expectancy, drawdown, tail losses, transaction
costs, and robustness.

# 10. Database Architecture

Use PostgreSQL as the persistent system of record.

Initial logical tables:

  Table                  Purpose
  ---------------------- --------------------------------------------
  `market_candles`       Historical OHLC candle data
  `market_ticks`         Tick observations where required
  `market_features`      Calculated features
  `market_regimes`       Regime classifications
  `trading_strategies`   Strategy definitions and versions
  `trading_decisions`    Every decision, including HOLD
  `trade_orders`         Submitted order requests and results
  `trade_positions`      Position lifecycle
  `trade_deals`          Actual execution/deal records
  `trade_outcomes`       Realized trade performance
  `trade_analysis`       Outcome analysis and observations
  `ml_models`            Model versions and metadata
  `ml_experiments`       Training/validation experiment records
  `risk_events`          Rejections, limits, circuit-breaker events
  `system_events`        Application and integration events

Important data requirements: - Use UTC timestamps. - Use appropriate
numeric precision for prices and monetary values. - Preserve broker
identifiers and internal IDs. - Use unique constraints for broker
order/deal identifiers where applicable. - Store model and strategy
versions. - Store transaction costs and realized net outcomes. - Make
ingestion and reconciliation idempotent. - Do not assume that one order
equals one deal or one position. - Design for partial fills, rejected
orders, position changes, and broker-side closures.

The `trading_decisions` table is especially important. Record rejected
and non-executed opportunities so that the system can later evaluate
what happened after it chose not to trade.

# 11. Initial Repository Structure

Start with a manageable modular monolith. Do not create unnecessary
microservices.

``` text
adaptive-forex-ai/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   └── logging.py
│   │
│   ├── mt5/
│   │   ├── __init__.py
│   │   ├── client.py
│   │   ├── connection.py
│   │   ├── market_data.py
│   │   └── account.py
│   │
│   ├── market/
│   │   ├── __init__.py
│   │   └── schemas.py
│   │
│   └── api/
│       ├── __init__.py
│       └── health.py
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── scripts/
│   └── check_mt5.py
│
├── migrations/
│
├── .env.example
├── .gitignore
├── pyproject.toml
├── README.md
└── docker-compose.yml
```

As the project grows, add: - `strategies/` - `risk/` - `execution/` -
`learning/` - `intelligence/` - `models/` - `api/routes/` -
`api/schemas/` - `services/` only where a clear service boundary is
useful.

# 12. Phase 1 Implementation Plan

Phase 1 is the foundation and MT5 integration phase. It does not
implement the full AI or autonomous strategy.

## Phase 1 objectives

By the end of Phase 1, the system should be able to: 1. Connect to an
Exness MT5 demo account. 2. Verify account identity and demo mode. 3.
Retrieve account balance, equity, margin, and permissions. 4. Discover
and validate the broker's EURUSD symbol. 5. Retrieve bid/ask ticks. 6.
Retrieve historical H1 and H4 candles. 7. Retrieve open positions and
relevant order/deal information. 8. Persist market data to PostgreSQL.
9. Validate an order request. 10. Perform an explicitly authorized demo
test order. 11. Verify the actual order/deal/position outcome. 12.
Disconnect safely and recover from connection failure.

## Milestone 1 --- Ubuntu repository foundation

Tasks: - Create Git repository. - Select Python 3.12 for the initial
environment. - Create virtual environment. - Install dependencies. -
Create initial repository structure. - Add `.env.example` and
`.gitignore`. - Start PostgreSQL through Docker Compose. - Configure
FastAPI health endpoint. - Add initial unit tests. - Add README with
setup instructions.

Acceptance criteria: - Application environment installs reproducibly. -
PostgreSQL container becomes healthy. - Database connection can be
tested. - FastAPI health endpoint responds. - Tests run. - No
credentials are committed.

## Milestone 2 --- MT5 connectivity

Tasks: - Install MT5 terminal in the compatible environment. -
Create/use Exness demo account. - Obtain MT5 login number, trading
password, and exact server name. - Install the official MetaTrader5
Python package if using the Windows Python adapter. - Implement terminal
initialization and shutdown. - Retrieve terminal information. - Retrieve
account information. - Verify the configured account and demo mode. -
Verify trading permissions. - Test reconnect and failure handling.

Acceptance criteria: - Only the configured demo account is accepted in
development. - Missing credentials produce a clear error. - Terminal
initialization failures are handled. - Account information is
verified. - Shutdown happens safely. - No trading order is submitted
automatically.

## Milestone 3 --- Market data

Tasks: - Discover available symbols. - Resolve the exact EURUSD broker
symbol. - Read symbol specifications. - Ensure symbol is
selected/visible if required. - Retrieve current tick. - Retrieve H1
candles. - Retrieve H4 candles. - Validate timestamp order and candle
completeness. - Handle missing/duplicate observations. - Store candle
history in PostgreSQL. - Add data-quality tests.

Acceptance criteria: - Valid bid/ask data is retrieved. - Historical
candles have correct timestamps and ordering. - The application handles
unavailable symbols and stale data. - Data can be persisted and
queried. - Repeated ingestion does not create unintended duplicates.

## Milestone 4 --- Demo execution readiness

Tasks: - Implement normalized order request schema. - Validate symbol,
volume, order type, stop-loss, and take-profit. - Calculate position
volume using broker symbol specifications and account currency. - Check
margin and trading permissions. - Use MT5 `order_check()` where using
the Python adapter. - Submit only an explicitly authorized demo test
order. - Verify response retcode and broker state. - Record order, deal,
and position identifiers. - Reconcile internal state with MT5. - Test
rejected requests and connection interruptions. - Verify safe shutdown.

Acceptance criteria: - No order is submitted unless a test flag and
explicit authorization are present. - Only demo account execution is
allowed in Phase 1. - The application verifies actual broker state after
submission. - Duplicate retries cannot create duplicate orders. -
Failure and recovery behaviour is tested.

# 13. Phase 1 Initial Dependencies

Use Python 3.12 initially for compatibility.

Install core development dependencies:

``` bash
pip install \
    fastapi \
    "uvicorn[standard]" \
    pydantic \
    pydantic-settings \
    sqlalchemy \
    "psycopg[binary]" \
    alembic \
    pandas \
    numpy \
    python-dotenv \
    pytest \
    pytest-asyncio \
    httpx \
    ruff
```

For the Windows Python MT5 adapter, install separately in the compatible
environment:

``` powershell
py -3.12 -m pip install MetaTrader5
```

Do not make `MetaTrader5` a mandatory import for the Ubuntu core
application. Use dependency injection and a mock implementation so core
tests run without MT5.

Pin and lock dependency versions once the initial environment is
verified.

# 14. Initial Configuration Files

## 14.1 `.env.example`

``` env
APP_NAME=Adaptive Forex AI
APP_ENV=development
DEBUG=true

DATABASE_URL=postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai

BROKER=EXNESS

MT5_LOGIN=
MT5_PASSWORD=
MT5_SERVER=

TRADING_MODE=demo
TRADING_ENABLED=false

TRADING_SYMBOL=EURUSD
PRIMARY_TIMEFRAME=H4
ENTRY_TIMEFRAME=H1

MAX_RISK_PER_TRADE=0.005
MAX_DAILY_LOSS=0.02
MAX_DRAWDOWN=0.05

LOG_LEVEL=INFO
```

These risk settings are provisional test configuration, not financial
advice or a guarantee of safety. Keep trading disabled by default. Never
commit the real `.env` file.

## 14.2 `.gitignore`

``` gitignore
# Python
__pycache__/
*.py[cod]
.venv/
venv/

# Environment
.env
.env.*

!.env.example

# IDE
.vscode/
.idea/

# Testing
.pytest_cache/
.coverage
htmlcov/

# Logs
logs/
*.log

# ML artifacts
models/artifacts/
mlruns/

# OS
.DS_Store
```

## 14.3 `pyproject.toml`

``` toml
[project]
name = "adaptive-forex-ai"
version = "0.1.0"
description = "Adaptive machine-learning-assisted Forex trading system"
requires-python = ">=3.12,<3.13"

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP"]
```

## 14.4 `docker-compose.yml`

``` yaml
services:
  database:
    image: postgres:16
    container_name: adaptive_forex_db
    restart: unless-stopped

    environment:
      POSTGRES_DB: forex_ai
      POSTGRES_USER: forex_user
      POSTGRES_PASSWORD: change_me

    ports:
      - "5435:5432"

    volumes:
      - forex_data:/var/lib/postgresql/data

    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U forex_user -d forex_ai"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  forex_data:
```

For real deployment, use secrets or protected environment configuration
rather than committing passwords. Do not reuse the example password.

## 14.5 `app/core/config.py`

``` python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Adaptive Forex AI"
    app_env: str = "development"

    database_url: str

    broker: str = "EXNESS"

    mt5_login: int | None = None
    mt5_password: str | None = None
    mt5_server: str | None = None

    trading_mode: str = "demo"
    trading_enabled: bool = False

    trading_symbol: str = "EURUSD"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()
```

## 14.6 `app/mt5/client.py`

Define an interface so the rest of the system does not depend directly
on the MetaTrader package.

``` python
from typing import Any, Protocol


class MT5Client(Protocol):

    def connect(self) -> bool:
        ...

    def disconnect(self) -> None:
        ...

    def get_account_info(self) -> Any:
        ...

    def get_symbol_info(self, symbol: str) -> Any:
        ...

    def get_market_tick(self, symbol: str) -> Any:
        ...

    def get_positions(self, symbol: str | None = None) -> Any:
        ...

    def get_historical_rates(
        self,
        symbol: str,
        timeframe: str,
        count: int,
    ) -> Any:
        ...
```

The final interface may be refined to use typed application schemas
rather than `Any`. The interface is illustrative and should be improved
during implementation.

Implement: - `MT5LiveClient`: real MT5 adapter. - `MT5MockClient`: test
adapter.

If using the MQL5 EA bridge instead of the Windows Python package,
implement a separate adapter that conforms to the same
application-facing interface.

## 14.7 `app/main.py`

``` python
from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.app_name,
        "environment": settings.app_env,
    }
```

Run locally:

``` bash
uvicorn app.main:app --reload
```

Initial URLs: - http://127.0.0.1:8000/health -
http://127.0.0.1:8000/docs

The health endpoint should later be extended to report dependency health
separately. A healthy HTTP process does not necessarily mean MT5 or
PostgreSQL is healthy.

## 14.8 Illustrative Windows MT5 connection

This code is for the Windows Python adapter path only. It must not be
imported unconditionally by the Ubuntu core application.

`app/mt5/connection.py`:

``` python
import MetaTrader5 as mt5

from app.core.config import settings


class MT5Connection:

    def connect(self) -> bool:
        if not all([
            settings.mt5_login,
            settings.mt5_password,
            settings.mt5_server,
        ]):
            raise ValueError("MT5 credentials are incomplete")

        initialized = mt5.initialize(
            login=settings.mt5_login,
            password=settings.mt5_password,
            server=settings.mt5_server,
            timeout=60000,
        )

        if not initialized:
            raise ConnectionError(
                f"MT5 initialization failed: {mt5.last_error()}"
            )

        account = mt5.account_info()

        if account is None:
            error = mt5.last_error()
            mt5.shutdown()
            raise ConnectionError(
                f"Unable to retrieve account: {error}"
            )

        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            mt5.shutdown()
            raise RuntimeError(
                "Only demo accounts are permitted in this environment"
            )

        return True

    def disconnect(self) -> None:
        mt5.shutdown()
```

This is a starting example, not a complete production adapter. Add
validation for: - Expected account login. - Expected broker server. -
Terminal trading permissions. - Account currency and leverage where
relevant. - Terminal state. - Connection health. - Safe cleanup after
exceptions. - Reconnection and reconciliation.

## 14.9 Illustrative MT5 diagnostic script

`scripts/check_mt5.py`:

``` python
import MetaTrader5 as mt5

from app.mt5.connection import MT5Connection


def main():
    connection = MT5Connection()

    try:
        connection.connect()

        print("MT5 connected successfully")

        print("\nTERMINAL")
        print(mt5.terminal_info())

        print("\nACCOUNT")
        print(mt5.account_info())

        print("\nEURUSD SYMBOL")
        print(mt5.symbol_info("EURUSD"))

        print("\nEURUSD TICK")
        print(mt5.symbol_info_tick("EURUSD"))

        print("\nOPEN POSITIONS")
        print(mt5.positions_get())

    finally:
        connection.disconnect()
        print("\nMT5 connection closed")


if __name__ == "__main__":
    main()
```

Run on the compatible Windows environment:

``` powershell
python -m scripts.check_mt5
```

The exact broker symbol must be discovered. If `EURUSD` is not available
under that exact name, inspect `mt5.symbols_get()` and configure the
actual symbol.

# 15. Later Phases After Phase 1

The following roadmap was discussed. Estimates are planning estimates
only; validation may take longer.

## Phase 2 --- Market Data Infrastructure

Estimated: 4--5 development days.

-   PostgreSQL schema and Alembic migrations.
-   Historical candle ingestion.
-   Continuous market data collection.
-   Duplicate and missing-data handling.
-   Indicator calculations.
-   Feature engineering.
-   Data-quality validation.

Deliverable: reliable Forex data pipeline.

## Phase 3 --- Initial Trading Strategy

Estimated: 5--7 development days.

-   One baseline swing strategy.
-   Candidate setup generation.
-   BUY/SELL/HOLD decisions.
-   Entry, stop-loss, and take-profit calculation.
-   Strategy versioning.
-   Decision logging.

Deliverable: testable strategy engine.

## Phase 4 --- Risk and Execution

Estimated: 5--7 development days.

-   Position sizing.
-   Exposure and correlation limits.
-   Daily loss and drawdown controls.
-   Order validation.
-   Demo order execution.
-   Order/deal/position reconciliation.
-   Restart and recovery testing.

Deliverable: autonomous demo execution capability, with trading disabled
unless explicitly authorized.

## Phase 5 --- Learning Infrastructure

Estimated: 5--7 development days.

-   Trade observer.
-   Win/loss outcome calculation.
-   Decision outcome analysis.
-   Historical training dataset construction.
-   Pattern analysis.
-   Initial ML models.

Deliverable: learning and evaluation pipeline.

## Phase 6 --- Model Training and Evaluation

Estimated: 5--7 development days.

-   Logistic Regression baseline.
-   Random Forest and XGBoost candidates.
-   Chronological validation.
-   Leakage checks.
-   Realistic transaction costs.
-   Experiment tracking.
-   Model registry.
-   Champion/challenger comparison.
-   Promotion and rollback.

Deliverable: controlled model improvement pipeline.

## Phase 7 --- Monitoring Dashboard

Estimated: 4--5 development days.

-   Trading system status.
-   Account balance/equity.
-   Open positions.
-   Trade history.
-   Win/loss and risk metrics.
-   Model performance.
-   Learning and experiment history.
-   Risk events.
-   Emergency stop.

Deliverable: monitoring and control interface.

## Phase 8 --- Demo Validation

Estimated: at least 4--8 weeks, potentially longer.

-   Continuous demo operation.
-   Operational reliability testing.
-   Performance across market regimes.
-   Strategy robustness evaluation.
-   Model candidate testing.
-   Risk-control testing.
-   Broker execution quality evaluation.
-   Degradation monitoring.

Deliverable: an evidence-based readiness assessment. Passing this phase
does not guarantee future profitability.

# 16. Operational Safety and Reliability

These requirements apply throughout development.

## 16.1 Default-safe behaviour

-   Trading disabled by default.
-   Demo account only in development.
-   No automatic live-account enablement.
-   No order execution when risk checks fail.
-   No new trades when account state is unknown.
-   No new trades on stale market data.
-   No trading when MT5 connectivity is uncertain.

## 16.2 Reconnection and reconciliation

After a connection failure: 1. Stop new trade submissions. 2. Reconnect
to the terminal. 3. Verify account identity and server. 4. Retrieve open
positions. 5. Retrieve relevant orders and deals. 6. Reconcile terminal
state with database state. 7. Resolve discrepancies. 8. Resume only when
state is verified and the system is explicitly allowed to trade.

Never assume an order failed simply because the client timed out. The
broker may have accepted it. Query broker state before retrying.

## 16.3 Idempotency

Every execution intent needs a unique internal ID and idempotency
policy. A retry must not accidentally submit a second order.

## 16.4 Observability

Record: - Structured application logs. - Connection state changes. -
Data collection errors. - Strategy decisions. - Risk
approvals/rejections. - Order requests and responses. - Reconciliation
differences. - Model training and promotion events. - Circuit-breaker
events.

Do not log passwords, account secrets, or other sensitive credentials.

## 16.5 Emergency stop

Provide a reliable mechanism to: - Disable new trading immediately. -
Prevent queued signals from being executed. - Preserve the state of
existing positions. - Optionally support a separately configured
emergency close policy.

Disabling new trades and closing existing positions are distinct
actions. Do not automatically liquidate positions just because the
application shuts down unless an explicit, tested policy requires it.

# 17. Development and Deployment Strategy

## Local development on Ubuntu

Use Ubuntu for: - Core Python development. - Database. - API. - Feature
engineering. - Strategy logic. - ML training. - Unit tests. - Mock MT5
integration. - Dashboard.

Initial commands:

``` bash
mkdir adaptive-forex-ai
cd adaptive-forex-ai

git init

python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
```

Install core dependencies as documented in Section 13.

Start PostgreSQL:

``` bash
docker compose up -d
docker compose ps
```

Run API:

``` bash
uvicorn app.main:app --reload
```

Run tests:

``` bash
pytest
```

Run lint:

``` bash
ruff check .
```

## MT5 integration

Choose one route after a small technical proof: 1. Windows MT5
terminal + Python MT5 package. 2. MT5 terminal + MQL5 EA bridge + Python
service.

Do not couple business logic to either route.

## Later VPS deployment

The straightforward planned deployment is a Windows VPS running: - MT5
terminal. - MT5 adapter/EA. - Trading application or connector. -
Monitoring and recovery processes.

PostgreSQL may run locally on the VPS or on a secured separate host. Do
not expose the database publicly. Restrict access and use protected
secrets.

# 18. Coding-Agent Handoff Instructions

The coding agent receiving this document must treat it as the project
specification.

## 18.1 General instructions

-   Read this entire document before coding.
-   Do not attempt to implement the whole trading system in one pass.
-   Work milestone by milestone.
-   Start with Phase 1, Milestone 1.
-   Do not implement an autonomous trading strategy before the data,
    risk, and execution foundations exist.
-   Do not enable live trading.
-   Do not invent broker credentials, symbol names, or account settings.
-   Ask for missing environment-specific values when necessary.
-   Keep MT5-specific dependencies isolated.
-   Keep the application testable on Ubuntu without an MT5 terminal.
-   Prefer clear, standard Python architecture over unnecessary
    abstractions.
-   Use type hints and Pydantic schemas for application boundaries.
-   Use SQLAlchemy and Alembic for persistent data.
-   Write tests for important business and safety logic.
-   Never silently swallow exceptions.
-   Never claim a broker order was filled without verifying the
    broker/terminal result.
-   Document any deviations from this specification.

## 18.2 Required working method

For every task: 1. State the milestone and task being implemented. 2.
Inspect the existing repository before changing files. 3. Identify
relevant files and current architecture. 4. Implement only the agreed
scope. 5. Add/update tests. 6. Run tests and lint. 7. Report changed
files. 8. Report commands run and their results. 9. Identify known
limitations and next task. 10. Do not move to the next milestone without
confirming the current acceptance criteria.

## 18.3 First task for the coding agent

**Implement Phase 1, Milestone 1: Ubuntu repository foundation.**

Expected work: - Inspect the current working directory. - Create the
repository structure from Section 11. - Set up Python 3.12 environment
instructions. - Create `pyproject.toml`. - Create `.gitignore`. - Create
`.env.example`. - Create `docker-compose.yml`. - Implement
`app/core/config.py`. - Implement `app/main.py`. - Add a health
endpoint. - Add a minimal test for the health endpoint. - Add a README
with setup and run instructions. - Start PostgreSQL and verify health if
Docker is available. - Run tests and Ruff.

Do not implement the real MT5 adapter in this first task. Do not place
broker credentials in files. Do not create an order or execute a trade.

## 18.4 First task acceptance criteria

-   Project structure exists.
-   Python project configuration is valid.
-   Environment variables load correctly.
-   Empty optional MT5 variables do not cause validation failure.
-   `.env` is ignored by Git.
-   PostgreSQL starts and becomes healthy.
-   FastAPI `/health` endpoint works.
-   Tests pass.
-   Ruff passes.
-   README explains how to reproduce the setup.

## 18.5 Suggested initial Git commits

``` text
chore: initialize adaptive forex ai project
build: add python project configuration
build: add local postgres environment
feat: add application configuration
feat: add health endpoint
test: add health endpoint tests
docs: add local development instructions
```

# 19. Official Documentation and References

Use official documentation as the source of truth when implementing
integrations. Check current compatibility and API details rather than
assuming examples remain unchanged.

-   MetaTrader 5 Python integration:
    https://www.mql5.com/en/docs/python_metatrader5
-   MetaTrader 5 Python `initialize`:
    https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py
-   MetaTrader 5 Python `copy_rates_from_pos`:
    https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrompos_py
-   MetaTrader 5 Python `order_check`:
    https://www.mql5.com/en/docs/python_metatrader5/mt5ordercheck_py
-   MetaTrader 5 Python `order_send`:
    https://www.mql5.com/en/docs/python_metatrader5/mt5ordersend_py
-   MQL5 documentation: https://www.mql5.com/en/docs
-   Exness demo account: https://www.exness.com/
-   Scikit-learn TimeSeriesSplit:
    https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html
-   FastAPI: https://fastapi.tiangolo.com/
-   SQLAlchemy: https://docs.sqlalchemy.org/
-   Alembic: https://alembic.sqlalchemy.org/
-   MLflow: https://mlflow.org/docs/latest/index.html

------------------------------------------------------------------------

# 20. Final Project Principles

1.  Build a reliable system before trying to make it intelligent.
2.  Start with EURUSD; expand only after validation.
3.  Use H1 and H4 as the initial swing-trading timeframes.
4.  Learn from wins and losses, not losses alone.
5.  Record every decision, including HOLD and rejected trades.
6.  Keep strategy generation, ML evaluation, risk authorization, and
    execution separate.
7.  Never let the ML model bypass risk controls.
8.  Never modify live strategy behaviour in response to a single loss.
9.  Use chronological validation and guard against data leakage.
10. Include realistic spread, commission, swap, and slippage
    assumptions.
11. Reconcile MT5 state before retrying uncertain orders.
12. Keep demo trading as the initial execution environment.
13. Make the MT5 adapter replaceable so Ubuntu development is not
    blocked by terminal-specific dependencies.
14. Promote models only after measurable validation.
15. Maintain model versioning and rollback.
16. Do not assume that a backtest or demo result guarantees live
    profitability.

**Immediate next action: Implement Phase 1, Milestone 1 only.**

The first deliverable is a clean, tested Ubuntu development environment
with FastAPI, PostgreSQL, configuration management, and a working health
endpoint. Once that is verified, proceed to the MT5 connectivity proof
of concept.
