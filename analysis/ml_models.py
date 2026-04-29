import os
import pickle
import json
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from enum import Enum

import numpy as np
import pandas as pd

from config.settings import Settings, get_settings
from config.constants import (
    SLEEP_GUIDELINES,
    ACTIVITY_GUIDELINES,
    HR_GUIDELINES
)
from data.database import DatabaseManager, get_db_manager
from core.exceptions import PredictionError, DataNotFoundError
from core.logger import get_logger

try:
    from sklearn.linear_model import (
        LinearRegression, LogisticRegression, Ridge
    )
    from sklearn.ensemble import (
        RandomForestRegressor, RandomForestClassifier,
        GradientBoostingRegressor
    )
    from sklearn.preprocessing import (
        StandardScaler, MinMaxScaler
    )
    from sklearn.model_selection import (
        train_test_split, TimeSeriesSplit
    )
    from sklearn.metrics import (
        mean_squared_error, mean_absolute_error,
        r2_score, accuracy_score, classification_report
    )
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


try:
    import statsmodels.api as sm
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False


class PredictionType(Enum):
    REGRESSION = "regression"
    CLASSIFICATION = "classification"
    TREND = "trend"
    ANOMALY = "anomaly"


@dataclass
class PredictionResult:
    value: Any
    confidence: float
    prediction_type: str
    timestamp: datetime
    features_used: List[str]
    model_info: Dict[str, Any]
    uncertainty: Optional[Dict[str, float]] = None
    historical_data: Optional[pd.DataFrame] = None


@dataclass
class AnomalyReport:
    metric: str
    value: float
    expected_value: float
    deviation_percent: float
    severity: str
    timestamp: date
    context: Dict[str, Any]
    recommendations: List[str]


class BaseHealthPredictor:
    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        self.db_manager = db_manager or get_db_manager()
        self.logger = get_logger()
        self.settings = get_settings()
        self.model_dir = self.settings.ml_model_path
        self._ensure_model_dir()
        
        self.scaler = StandardScaler()
        self.model = None
        self.is_trained = False
    
    def _ensure_model_dir(self):
        os.makedirs(self.model_dir, exist_ok=True)
    
    def _save_model(self, model_name: str, model_obj: Any, scaler_obj: Any = None):
        model_path = os.path.join(self.model_dir, f"{model_name}.pkl")
        with open(model_path, 'wb') as f:
            pickle.dump({
                'model': model_obj,
                'scaler': scaler_obj,
                'saved_at': datetime.now().isoformat(),
                'version': '1.0'
            }, f)
        self.logger.info(f"Model saved: {model_path}")
    
    def _load_model(self, model_name: str) -> Tuple[Any, Any]:
        model_path = os.path.join(self.model_dir, f"{model_name}.pkl")
        if not os.path.exists(model_path):
            return None, None
        
        with open(model_path, 'rb') as f:
            data = pickle.load(f)
            self.logger.info(f"Model loaded: {model_path}")
            return data.get('model'), data.get('scaler')
    
    def _validate_data(self, df: pd.DataFrame, min_rows: int = 10) -> bool:
        if df.empty:
            raise DataNotFoundError(message="没有可用数据进行预测")
        
        if len(df) < min_rows:
            self.logger.warning(f"数据量不足: {len(df)} 行，建议至少 {min_rows} 行")
            return False
        
        return True
    
    def _prepare_features(
        self,
        df: pd.DataFrame,
        target_col: str,
        feature_cols: Optional[List[str]] = None,
        lags: int = 7
    ) -> Tuple[np.ndarray, np.ndarray, List[str]]:
        df = df.copy()
        
        if feature_cols is None:
            feature_cols = [col for col in df.columns if col != target_col and col != 'date']
        
        used_features = feature_cols.copy()
        
        for col in feature_cols:
            for lag in range(1, lags + 1):
                lag_col = f"{col}_lag_{lag}"
                df[lag_col] = df[col].shift(lag)
                used_features.append(lag_col)
        
        df['day_of_week'] = df['date'].dt.dayofweek if 'date' in df.columns else 0
        used_features.append('day_of_week')
        
        df['is_weekend'] = df['day_of_week'].isin([5, 6]).astype(int)
        used_features.append('is_weekend')
        
        df = df.dropna()
        
        if df.empty:
            raise PredictionError(message="数据预处理后为空，请检查输入数据")
        
        X = df[used_features].values
        y = df[target_col].values
        
        return X, y, used_features
    
    def _calculate_metrics(
        self,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        prediction_type: str
    ) -> Dict[str, float]:
        metrics = {}
        
        if prediction_type == "regression":
            metrics['mse'] = mean_squared_error(y_true, y_pred)
            metrics['rmse'] = np.sqrt(metrics['mse'])
            metrics['mae'] = mean_absolute_error(y_true, y_pred)
            metrics['r2'] = r2_score(y_true, y_pred)
            
            y_mean = np.mean(y_true)
            metrics['mape'] = np.mean(np.abs((y_true - y_pred) / np.maximum(y_mean, 1))) * 100
        
        elif prediction_type == "classification":
            metrics['accuracy'] = accuracy_score(y_true, y_pred)
        
        return metrics


class SleepPredictor(BaseHealthPredictor):
    MODEL_NAME = "sleep_predictor"
    
    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        super().__init__(db_manager)
        self.model, self.scaler = self._load_model(self.MODEL_NAME)
        self.is_trained = self.model is not None
    
    def _get_training_data(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> pd.DataFrame:
        sleep_records = self.db_manager.get_sleep_records(start_date, end_date)
        activity_records = self.db_manager.get_activity_records(start_date, end_date)
        hr_records = self.db_manager.get_heart_rate_records(start_date, end_date)
        
        dfs = []
        
        if sleep_records:
            sleep_df = pd.DataFrame([{
                'date': r.record_date,
                'sleep_total_minutes': r.total_minutes,
                'sleep_deep_minutes': r.deep_minutes,
                'sleep_efficiency': r.sleep_efficiency
            } for r in sleep_records])
            dfs.append(sleep_df)
        
        if activity_records:
            activity_df = pd.DataFrame([{
                'date': r.record_date,
                'activity_steps': r.steps,
                'activity_active_minutes': r.active_minutes,
                'activity_calories': r.calories_burned
            } for r in activity_records])
            dfs.append(activity_df)
        
        if hr_records:
            hr_df = pd.DataFrame([{
                'date': r.record_date,
                'hr_resting': r.resting_hr,
                'hr_variability': r.hr_variability
            } for r in hr_records])
            dfs.append(hr_df)
        
        if not dfs:
            return pd.DataFrame()
        
        result = dfs[0]
        for df in dfs[1:]:
            result = pd.merge(result, df, on='date', how='outer')
        
        result['date'] = pd.to_datetime(result['date'])
        result = result.sort_values('date').reset_index(drop=True)
        
        return result
    
    def train(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        test_size: float = 0.2
    ) -> Dict[str, Any]:
        if not HAS_SKLEARN:
            raise PredictionError(message="scikit-learn 未安装，无法进行模型训练")
        
        df = self._get_training_data(start_date, end_date)
        
        if not self._validate_data(df, min_rows=20):
            return {'success': False, 'message': '数据量不足'}
        
        target_col = 'sleep_total_minutes'
        
        if target_col not in df.columns:
            raise PredictionError(message="缺少目标变量: sleep_total_minutes")
        
        feature_cols = [
            'activity_steps', 'activity_active_minutes',
            'hr_resting', 'hr_variability'
        ]
        feature_cols = [c for c in feature_cols if c in df.columns]
        
        if not feature_cols:
            feature_cols = [col for col in df.columns 
                          if col not in [target_col, 'date', 'sleep_deep_minutes', 'sleep_efficiency']]
        
        try:
            X, y, used_features = self._prepare_features(
                df, target_col, feature_cols, lags=7
            )
            
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=test_size, shuffle=False
            )
            
            self.scaler = StandardScaler()
            X_train_scaled = self.scaler.fit_transform(X_train)
            X_test_scaled = self.scaler.transform(X_test)
            
            self.model = GradientBoostingRegressor(
                n_estimators=100,
                max_depth=3,
                learning_rate=0.1,
                random_state=42
            )
            
            self.model.fit(X_train_scaled, y_train)
            
            y_pred = self.model.predict(X_test_scaled)
            
            metrics = self._calculate_metrics(y_test, y_pred, "regression")
            
            self._save_model(self.MODEL_NAME, self.model, self.scaler)
            self.is_trained = True
            
            self.logger.info(f"Sleep predictor trained successfully. R2: {metrics.get('r2', 0):.3f}")
            
            return {
                'success': True,
                'metrics': metrics,
                'features_used': used_features,
                'train_samples': len(X_train),
                'test_samples': len(X_test)
            }
            
        except Exception as e:
            self.logger.log_exception("Sleep predictor training failed", e)
            raise PredictionError(
                message=f"模型训练失败: {str(e)}",
                model_name=self.MODEL_NAME,
                original_error=e
            )
    
    def predict_next_sleep(
        self,
        days_ahead: int = 1,
        confidence_level: float = 0.95
    ) -> PredictionResult:
        if not self.is_trained:
            self.train()
        
        df = self._get_training_data()
        
        if df.empty:
            raise DataNotFoundError(message="没有可用的历史数据进行预测")
        
        latest_data = df.iloc[-14:]
        
        if not HAS_SKLEARN or self.model is None:
            avg_sleep = df['sleep_total_minutes'].mean()
            std_sleep = df['sleep_total_minutes'].std()
            
            return PredictionResult(
                value=round(avg_sleep / 60, 1),
                confidence=0.7,
                prediction_type="regression",
                timestamp=datetime.now(),
                features_used=['historical_average'],
                model_info={'type': 'fallback_average'},
                uncertainty={
                    'lower': round((avg_sleep - std_sleep) / 60, 1),
                    'upper': round((avg_sleep + std_sleep) / 60, 1)
                },
                historical_data=df.tail(30)
            )
        
        feature_cols = [
            'activity_steps', 'activity_active_minutes',
            'hr_resting', 'hr_variability'
        ]
        feature_cols = [c for c in feature_cols if c in latest_data.columns]
        
        if feature_cols:
            latest_features = latest_data[feature_cols].tail(1).values
        else:
            latest_features = np.array([[latest_data['sleep_total_minutes'].iloc[-1]]])
        
        try:
            X_scaled = self.scaler.transform(latest_features)
            predicted_minutes = self.model.predict(X_scaled)[0]
            
            historical = df['sleep_total_minutes'].tail(30)
            prediction_error = historical.std() * 0.5
            
            return PredictionResult(
                value=round(predicted_minutes / 60, 1),
                confidence=0.85,
                prediction_type="regression",
                timestamp=datetime.now(),
                features_used=feature_cols,
                model_info={
                    'type': 'GradientBoostingRegressor',
                    'is_trained': self.is_trained
                },
                uncertainty={
                    'lower': round((predicted_minutes - prediction_error) / 60, 1),
                    'upper': round((predicted_minutes + prediction_error) / 60, 1)
                },
                historical_data=df.tail(30)
            )
            
        except Exception as e:
            self.logger.warning(f"Prediction error, using fallback: {e}")
            avg_sleep = df['sleep_total_minutes'].mean()
            return PredictionResult(
                value=round(avg_sleep / 60, 1),
                confidence=0.6,
                prediction_type="regression",
                timestamp=datetime.now(),
                features_used=['fallback_average'],
                model_info={'type': 'fallback_average', 'error': str(e)}
            )
    
    def detect_sleep_anomalies(
        self,
        threshold_std: float = 2.0
    ) -> List[AnomalyReport]:
        df = self._get_training_data()
        
        if df.empty or 'sleep_total_minutes' not in df.columns:
            return []
        
        anomalies = []
        
        sleep_series = df['sleep_total_minutes'].dropna()
        
        if len(sleep_series) < 7:
            return []
        
        rolling_mean = sleep_series.rolling(window=7, min_periods=3).mean()
        rolling_std = sleep_series.rolling(window=7, min_periods=3).std()
        
        for i in range(len(df)):
            value = sleep_series.iloc[i]
            mean = rolling_mean.iloc[i]
            std = rolling_std.iloc[i]
            
            if pd.isna(value) or pd.isna(mean) or pd.isna(std):
                continue
            
            deviation = abs(value - mean)
            
            if deviation > threshold_std * max(std, 30):
                deviation_percent = (deviation / mean * 100) if mean > 0 else 0
                
                if deviation_percent > 30:
                    severity = "high"
                elif deviation_percent > 20:
                    severity = "medium"
                else:
                    severity = "low"
                
                is_low = value < mean
                
                recommendations = []
                if is_low:
                    recommendations.extend([
                        "检查是否有压力或其他因素影响睡眠",
                        "考虑建立更规律的睡眠作息",
                        "限制咖啡因和酒精摄入"
                    ])
                else:
                    recommendations.extend([
                        "过长睡眠可能影响日间精力",
                        "检查是否有睡眠质量问题",
                        "考虑增加日间活动"
                    ])
                
                anomaly = AnomalyReport(
                    metric="sleep_duration",
                    value=round(value / 60, 1),
                    expected_value=round(mean / 60, 1),
                    deviation_percent=round(deviation_percent, 1),
                    severity=severity,
                    timestamp=df['date'].iloc[i].date() if hasattr(df['date'].iloc[i], 'date') else df['date'].iloc[i],
                    context={
                        'is_low': is_low,
                        'std_deviations': round(deviation / std, 2) if std > 0 else 0
                    },
                    recommendations=recommendations
                )
                anomalies.append(anomaly)
        
        return sorted(anomalies, key=lambda x: x.deviation_percent, reverse=True)


class HeartRatePredictor(BaseHealthPredictor):
    MODEL_NAME = "heart_rate_predictor"
    
    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        super().__init__(db_manager)
        self.model, self.scaler = self._load_model(self.MODEL_NAME)
        self.is_trained = self.model is not None
    
    def _get_training_data(self) -> pd.DataFrame:
        sleep_records = self.db_manager.get_sleep_records()
        activity_records = self.db_manager.get_activity_records()
        hr_records = self.db_manager.get_heart_rate_records()
        
        dfs = []
        
        if hr_records:
            hr_df = pd.DataFrame([{
                'date': r.record_date,
                'hr_resting': r.resting_hr,
                'hr_variability': r.hr_variability
            } for r in hr_records])
            dfs.append(hr_df)
        
        if sleep_records:
            sleep_df = pd.DataFrame([{
                'date': r.record_date,
                'sleep_total_minutes': r.total_minutes,
                'sleep_efficiency': r.sleep_efficiency
            } for r in sleep_records])
            dfs.append(sleep_df)
        
        if activity_records:
            activity_df = pd.DataFrame([{
                'date': r.record_date,
                'activity_steps': r.steps,
                'activity_active_minutes': r.active_minutes
            } for r in activity_records])
            dfs.append(activity_df)
        
        if not dfs:
            return pd.DataFrame()
        
        result = dfs[0]
        for df in dfs[1:]:
            result = pd.merge(result, df, on='date', how='outer')
        
        result['date'] = pd.to_datetime(result['date'])
        result = result.sort_values('date').reset_index(drop=True)
        
        return result
    
    def predict_hr_based_on_lifestyle(
        self,
        sleep_hours: float,
        steps: int,
        current_hr: Optional[int] = None
    ) -> PredictionResult:
        df = self._get_training_data()
        
        if df.empty:
            baseline_hr = 65
            return PredictionResult(
                value=baseline_hr,
                confidence=0.5,
                prediction_type="regression",
                timestamp=datetime.now(),
                features_used=['baseline'],
                model_info={'type': 'baseline'}
            )
        
        sleep_minutes = sleep_hours * 60
        
        if current_hr:
            df['hr_deviation'] = df['hr_resting'] - df['hr_resting'].mean()
        else:
            current_hr = int(df['hr_resting'].mean())
        
        effect_estimates = {}
        
        if 'sleep_total_minutes' in df.columns and 'hr_resting' in df.columns:
            sleep_corr = df[['sleep_total_minutes', 'hr_resting']].corr().iloc[0, 1]
            if not pd.isna(sleep_corr):
                avg_sleep = df['sleep_total_minutes'].mean()
                sleep_diff = sleep_minutes - avg_sleep
                if sleep_corr < 0:
                    effect_estimates['sleep'] = sleep_diff * 0.05
                else:
                    effect_estimates['sleep'] = -sleep_diff * 0.03
        
        if 'activity_steps' in df.columns and 'hr_resting' in df.columns:
            activity_corr = df[['activity_steps', 'hr_resting']].corr().iloc[0, 1]
            if not pd.isna(activity_corr):
                avg_steps = df['activity_steps'].mean()
                steps_diff = steps - avg_steps
                if activity_corr < 0:
                    effect_estimates['activity'] = steps_diff * 0.001
                else:
                    effect_estimates['activity'] = -steps_diff * 0.0005
        
        total_effect = sum(effect_estimates.values())
        predicted_hr = current_hr + total_effect
        
        predicted_hr = max(40, min(100, predicted_hr))
        
        return PredictionResult(
            value=round(predicted_hr),
            confidence=0.75,
            prediction_type="regression",
            timestamp=datetime.now(),
            features_used=list(effect_estimates.keys()),
            model_info={
                'type': 'correlation_based',
                'correlations': {
                    'sleep_hr_corr': round(effect_estimates.get('sleep', 0), 3),
                    'activity_hr_corr': round(effect_estimates.get('activity', 0), 3)
                }
            },
            uncertainty={
                'lower': round(predicted_hr - 5),
                'upper': round(predicted_hr + 5)
            }
        )


class TrendPredictor(BaseHealthPredictor):
    MODEL_NAME = "trend_predictor"
    
    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        super().__init__(db_manager)
    
    def predict_trend(
        self,
        metric: str,
        days_ahead: int = 7,
        method: str = "auto"
    ) -> Dict[str, Any]:
        df = self._get_metric_data(metric)
        
        if df.empty:
            raise DataNotFoundError(message=f"没有 {metric} 的历史数据")
        
        series = df['value'].dropna()
        
        if len(series) < 14:
            self.logger.warning(f"数据量不足 ({len(series)} 条)，使用简单预测")
            return self._simple_prediction(series, days_ahead, metric)
        
        if HAS_STATSMODELS and method in ["auto", "arima"]:
            try:
                return self._arima_prediction(series, days_ahead, metric)
            except Exception as e:
                self.logger.warning(f"ARIMA预测失败，使用简单方法: {e}")
        
        return self._simple_prediction(series, days_ahead, metric)
    
    def _get_metric_data(self, metric: str) -> pd.DataFrame:
        metric_map = {
            'sleep': self.db_manager.get_sleep_records,
            'activity': self.db_manager.get_activity_records,
            'heart_rate': self.db_manager.get_heart_rate_records,
            'weight': self.db_manager.get_weight_records
        }
        
        value_map = {
            'sleep': 'total_minutes',
            'activity': 'steps',
            'heart_rate': 'resting_hr',
            'weight': 'weight_kg'
        }
        
        metric_category = None
        for cat in metric_map.keys():
            if cat in metric.lower():
                metric_category = cat
                break
        
        if metric_category is None:
            return pd.DataFrame()
        
        records = metric_map[metric_category]()
        value_attr = value_map[metric_category]
        
        data = []
        for r in records:
            if hasattr(r, value_attr):
                value = getattr(r, value_attr)
                if value is not None:
                    data.append({
                        'date': r.record_date,
                        'value': value
                    })
        
        if not data:
            return pd.DataFrame()
        
        df = pd.DataFrame(data)
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values('date').reset_index(drop=True)
        
        return df
    
    def _simple_prediction(
        self,
        series: pd.Series,
        days_ahead: int,
        metric: str
    ) -> Dict[str, Any]:
        recent = series.tail(14)
        trend = recent.diff().mean()
        
        last_value = recent.iloc[-1]
        
        predictions = []
        for i in range(1, days_ahead + 1):
            pred = last_value + (trend * i)
            predictions.append(pred)
        
        std = recent.std()
        
        return {
            'metric': metric,
            'prediction_type': 'simple_trend',
            'last_value': round(last_value, 2),
            'predicted_values': [round(p, 2) for p in predictions],
            'trend_direction': '上升' if trend > 0 else '下降' if trend < 0 else '稳定',
            'trend_slope': round(trend, 4),
            'confidence_interval': {
                'lower': [round(p - std, 2) for p in predictions],
                'upper': [round(p + std, 2) for p in predictions]
            },
            'historical_data': {
                'dates': [d.isoformat() for d in recent.index] if hasattr(recent.index, 'isoformat') else list(recent.index),
                'values': list(recent.values)
            }
        }
    
    def _arima_prediction(
        self,
        series: pd.Series,
        days_ahead: int,
        metric: str
    ) -> Dict[str, Any]:
        from statsmodels.tsa.arima.model import ARIMA
        
        try:
            model = ARIMA(series, order=(1, 1, 1))
            fitted = model.fit()
            
            forecast = fitted.get_forecast(steps=days_ahead)
            predictions = forecast.predicted_mean
            conf_int = forecast.conf_int(alpha=0.05)
            
            return {
                'metric': metric,
                'prediction_type': 'ARIMA',
                'last_value': round(series.iloc[-1], 2),
                'predicted_values': [round(p, 2) for p in predictions.values],
                'confidence_interval': {
                    'lower': [round(v, 2) for v in conf_int.iloc[:, 0].values],
                    'upper': [round(v, 2) for v in conf_int.iloc[:, 1].values]
                },
                'model_summary': {
                    'order': (1, 1, 1),
                    'aic': round(fitted.aic, 2) if hasattr(fitted, 'aic') else None
                }
            }
        except Exception as e:
            raise PredictionError(
                message=f"ARIMA预测失败: {str(e)}",
                model_name="ARIMA",
                original_error=e
            )


class HealthPredictor:
    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        self.db_manager = db_manager or get_db_manager()
        self.logger = get_logger()
        
        self.sleep_predictor = SleepPredictor(self.db_manager)
        self.hr_predictor = HeartRatePredictor(self.db_manager)
        self.trend_predictor = TrendPredictor(self.db_manager)
    
    def predict_next_day_sleep(self) -> PredictionResult:
        return self.sleep_predictor.predict_next_sleep()
    
    def predict_hr_effect(self, sleep_hours: float, steps: int) -> PredictionResult:
        return self.hr_predictor.predict_hr_based_on_lifestyle(sleep_hours, steps)
    
    def predict_metric_trend(self, metric: str, days_ahead: int = 7) -> Dict[str, Any]:
        return self.trend_predictor.predict_trend(metric, days_ahead)
    
    def detect_anomalies(self) -> Dict[str, List[AnomalyReport]]:
        return {
            'sleep': self.sleep_predictor.detect_sleep_anomalies()
        }
    
    def get_health_forecast(self) -> Dict[str, Any]:
        forecast = {
            'timestamp': datetime.now().isoformat(),
            'predictions': {},
            'trends': {},
            'anomalies': {}
        }
        
        try:
            sleep_pred = self.predict_next_day_sleep()
            forecast['predictions']['sleep'] = {
                'value': sleep_pred.value,
                'unit': 'hours',
                'confidence': sleep_pred.confidence
            }
        except Exception as e:
            self.logger.warning(f"Sleep prediction failed: {e}")
        
        try:
            anomalies = self.detect_anomalies()
            forecast['anomalies'] = {
                k: [a.__dict__ for a in v] for k, v in anomalies.items() if v
            }
        except Exception as e:
            self.logger.warning(f"Anomaly detection failed: {e}")
        
        return forecast


def train_models(
    db_manager: Optional[DatabaseManager] = None,
    force_retrain: bool = False
) -> Dict[str, Any]:
    logger = get_logger()
    logger.info("Starting model training...")
    
    results = {}
    
    sleep_predictor = SleepPredictor(db_manager)
    
    if force_retrain or not sleep_predictor.is_trained:
        try:
            result = sleep_predictor.train()
            results['sleep_predictor'] = result
            logger.info(f"Sleep predictor training result: {result}")
        except Exception as e:
            logger.log_exception("Sleep predictor training failed", e)
            results['sleep_predictor'] = {'success': False, 'error': str(e)}
    
    return results
