import os
import sys
import pandas as pd
import numpy as np
import joblib
import warnings
from datetime import datetime

# Ignore some warnings from XGBoost/Sklearn
warnings.filterwarnings('ignore')

# Add parent directory to path so we can import from core app
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from universe import BASE_UNIVERSE
from data_feed import get_historical_daily_data
from ml.dataset import prepare_dataset, FEATURES

from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, precision_score
from xgboost import XGBClassifier

from display import console

def fetch_all_raw_data() -> dict:
    console.print(f"[bold cyan]Fetching 5-year history for {len(BASE_UNIVERSE)} symbols...[/]")
    raw_data = {}
    for i, symbol in enumerate(BASE_UNIVERSE):
        if i % 10 == 0:
            console.print(f"  Progress: {i}/{len(BASE_UNIVERSE)} symbols")
        df = get_historical_daily_data(symbol, period="5y", use_cache=True)
        if not df.empty and len(df) > 200:
            raw_data[symbol] = df
    return raw_data

def build_dataset_for_horizon(raw_data: dict, days_ahead: int, threshold_pct: float) -> pd.DataFrame:
    all_data = []
    for symbol, df in raw_data.items():
        df_ml = prepare_dataset(df, days_ahead=days_ahead, threshold_pct=threshold_pct)
        if not df_ml.empty:
            df_ml['Symbol'] = symbol
            all_data.append(df_ml)
    if not all_data:
        return pd.DataFrame()
    return pd.concat(all_data)

def train_model():
    console.rule("[bold cyan]Multi-Horizon XGBoost ML Engine Training[/]")
    
    # 1. Load Raw Data Once
    raw_data = fetch_all_raw_data()
    if not raw_data:
        console.print("[bold red]No data available to train![/]")
        return
        
    horizons = [
        {"name": "intraday", "days_ahead": 1, "threshold_pct": 1.5},
        {"name": "swing", "days_ahead": 5, "threshold_pct": 4.0},
        {"name": "invest", "days_ahead": 60, "threshold_pct": 15.0}, # Updated to 15% as per new logic
    ]
    
    for h in horizons:
        name = h["name"]
        console.rule(f"[bold magenta]Training {name.upper()} Model ({h['days_ahead']} days, >{h['threshold_pct']}%)")
        
        df = build_dataset_for_horizon(raw_data, h["days_ahead"], h["threshold_pct"])
        if df.empty:
            continue
            
        target_counts = df['Target'].value_counts(normalize=True) * 100
        console.print(f"Class Balance: {target_counts.to_dict()}")
        
        df = df.sort_index()
        split_idx = int(len(df) * 0.8)
        train_df = df.iloc[:split_idx]
        test_df = df.iloc[split_idx:]
        
        X_train, y_train = train_df[FEATURES], train_df['Target']
        X_test, y_test = test_df[FEATURES], test_df['Target']
        
        neg_count = (y_train == 0).sum()
        pos_count = (y_train == 1).sum()
        scale_pos_weight = neg_count / pos_count if pos_count > 0 else 1.0
        
        from sklearn.model_selection import GridSearchCV
        
        console.print(f"  [yellow]Optimizing hyperparameters for {name}...[/]")
        param_grid = {
            'max_depth': [4, 6, 8],
            'learning_rate': [0.01, 0.05, 0.1],
            'n_estimators': [200, 400]
        }
        
        grid_search = GridSearchCV(
            estimator=XGBClassifier(scale_pos_weight=scale_pos_weight, random_state=42, n_jobs=-1, eval_metric='logloss'),
            param_grid=param_grid,
            scoring='precision',
            cv=3,
            n_jobs=-1
        )
        
        grid_search.fit(X_train, y_train)
        model = grid_search.best_estimator_
        console.print(f"  Best Params: {grid_search.best_params_}")
        
        y_pred = model.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        
        console.print(f"  Accuracy : {acc*100:.1f}%")
        console.print(f"  Precision: [bold cyan]{prec*100:.1f}%[/]")
        
        model_path = os.path.join(os.path.dirname(__file__), f"xgboost_{name}.joblib")
        joblib.dump(model, model_path)
        console.print(f"[bold green]Saved to {model_path}[/]\n")


if __name__ == "__main__":
    train_model()
