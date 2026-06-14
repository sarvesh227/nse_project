import pandas as pd
import numpy as np

def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Early-Detection Feature Engineering.
    Focuses on Compression, Volatility Contraction, and Accumulation.
    """
    df = df.copy()
    
    # 1. Moving Averages & Distances
    df['SMA_20'] = df['Close'].rolling(window=20).mean()
    df['SMA_50'] = df['Close'].rolling(window=50).mean()
    df['SMA_200'] = df['Close'].rolling(window=200).mean()
    
    df['Dist_SMA_20'] = (df['Close'] / df['SMA_20']) - 1.0
    df['Dist_SMA_50'] = (df['Close'] / df['SMA_50']) - 1.0
    
    # 2. RSI (14-day)
    delta = df['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df['RSI_14'] = 100 - (100 / (1 + rs))
    
    # 3. Compression (Range coiling)
    high_20 = df['High'].rolling(20).max()
    low_20 = df['Low'].rolling(20).min()
    df['Compression_20'] = (high_20 - low_20) / df['Close']
    
    # 4. Volatility Contraction
    df['Std_20'] = df['Close'].pct_change().rolling(20).std()
    df['Std_60'] = df['Close'].pct_change().rolling(60).std()
    df['Vol_Contraction'] = df['Std_20'] / df['Std_60']
    
    # 5. Breakout Proximity
    df['Max_60'] = df['High'].rolling(60).max()
    df['Dist_High_60'] = df['Close'] / df['Max_60']
    
    # 6. Volume Buildup
    df['Vol_5'] = df['Volume'].rolling(5).mean()
    df['Vol_20'] = df['Volume'].rolling(20).mean()
    df['Vol_Ratio'] = df['Vol_5'] / df['Vol_20']
    
    # 6. Momentum
    df['Ret_5d'] = df['Close'].pct_change(5)
    df['Ret_10d'] = df['Close'].pct_change(10)
    df['Ret_20d'] = df['Close'].pct_change(20)
    df['Ret_60d'] = df['Close'].pct_change(60)

    # 7. ATR (Required for Stop Loss calculation)
    high_low = df['High'] - df['Low']
    high_close = np.abs(df['High'] - df['Close'].shift())
    low_close = np.abs(df['Low'] - df['Close'].shift())
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df['ATR_14'] = tr.rolling(window=14).mean()
    
    return df

def generate_labels(df: pd.DataFrame, days_ahead: int = 60, threshold_pct: float = 15.0) -> pd.DataFrame:
    """
    Target: 1 if future return > 15% AND it hasn't already moved > 10% recently.
    This trains the model to find the START of moves, not the middle.
    """
    # Max price in the next 'days_ahead'
    future_max = df['High'].shift(-days_ahead).rolling(days_ahead, min_periods=1).max()
    future_return = (future_max / df['Close']) - 1.0
    
    # Condition 1: Future Winner
    is_winner = future_return >= (threshold_pct / 100.0)
    
    # Condition 2: Not Already Overextended (Early Entry)
    # If the stock already moved > 10% in last 10 days, we don't want it as a positive sample
    is_early = df['Ret_10d'] < 0.10
    
    df['Target'] = (is_winner & is_early).astype(int)
    df['Future_Ret'] = future_return
    
    return df

def prepare_dataset(df: pd.DataFrame, days_ahead: int = 60, threshold_pct: float = 15.0) -> pd.DataFrame:
    df = compute_features(df)
    df = generate_labels(df, days_ahead=days_ahead, threshold_pct=threshold_pct)
    df = df.dropna()
    return df

# Updated Feature Set
FEATURES = [
    'Ret_5d', 'Ret_10d', 'Ret_20d', 'Ret_60d',
    'Dist_SMA_20', 'Dist_SMA_50',
    'RSI_14',
    'Compression_20',
    'Vol_Contraction',
    'Dist_High_60',
    'Vol_Ratio'
]
