"""
FastAPI Server for Simulator
Exposes endpoints to hit the time-based simulation engine.
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
import uvicorn
import sys
import os

# Ensure the root of the project is in the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.simulator import run_simulation, get_future_data

app = FastAPI(
    title="NSE Scanner Simulation API",
    description="API for time-based backtesting and simulation of trading strategies.",
    version="1.0.0"
)

# Allow CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.responses import HTMLResponse

@app.get("/", response_class=HTMLResponse)
def read_root():
    try:
        html_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
        with open(html_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"<html><body><h1>Dashboard Error</h1><p>{e}</p></body></html>"

@app.get("/simulate")
def simulate(
    symbol: str = Query(..., description="Stock symbol (e.g., RELIANCE.NS)"),
    datetime: str = Query(..., description="Cutoff datetime in ISO format (e.g., 2024-04-15T09:30:00)"),
    strategy: str = Query("orb", description="Strategy name: orb, swing, or invest")
):
    """
    Run a simulation for a symbol exactly up to a specific point in time.
    Returns the past candles, the strategy signal, and metadata.
    """
    try:
        result = run_simulation(symbol=symbol, datetime_cutoff=datetime, strategy_name=strategy)
        
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
            
        return result
        
    except HTTPException:
        raise
    except ValueError as e:
        # Catches unknown strategy or bad datetime parse
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")


@app.get("/future")
def get_future(
    symbol: str = Query(..., description="Stock symbol (e.g., RELIANCE.NS)"),
    datetime: str = Query(..., description="Cutoff datetime in ISO format (e.g., 2024-04-15T09:30:00)"),
    strategy: str = Query("orb", description="Strategy name to determine data timeframe (1m vs 1d)")
):
    """
    Fetch future data starting immediately *after* the cutoff datetime.
    Used by the frontend to show whether the simulated trade succeeded.
    """
    try:
        result = get_future_data(symbol=symbol, datetime_cutoff=datetime, strategy_name=strategy)
        
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
            
        return result
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

if __name__ == "__main__":
    uvicorn.run("api.server:app", host="0.0.0.0", port=8000, reload=True)
