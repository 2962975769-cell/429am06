import pandas as pd
import numpy as np
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from scipy import stats
from scipy.stats import pearsonr, spearmanr, linregress
from enum import Enum

from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, 
    WeightRecord, HealthInsight
)
from database import DatabaseManager


class CorrelationStrength(Enum):
    VERY_STRONG_NEG = "极强负相关"
    STRONG_NEG = "强负相关"
    MODERATE_NEG = "中等负相关"
    WEAK_NEG = "弱负相关"
    NEGLIGIBLE = "几乎无相关"
    WEAK_POS = "弱正相关"
    MODERATE_POS = "中等正相关"
    STRONG_POS = "强正相关"
    VERY_STRONG_POS = "极强正相关"


class TrendDirection(Enum):
    UP = "上升"
    DOWN = "下降"
    STABLE = "稳定"


class HealthAnalyzer:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
    
    def _records_to_dataframe(self, records: List[Any], metric_columns: List[str]) -> pd.DataFrame:
        if not records:
            return pd.DataFrame()
        
        data = []
        for record in records:
            row = {"date": record.record_date}
            for col in metric_columns:
                if hasattr(record, col):
                    row[col] = getattr(record, col)
            data.append(row)
        
        df = pd.DataFrame(data)
        if not df.empty:
            df = df.sort_values("date").reset_index(drop=True)
        
        return df
    
    def get_combined_metrics(self, start_date: Optional[date] = None,
                             end_date: Optional[date] = None) -> pd.DataFrame:
        sleep_records = self.db_manager.get_sleep_records(start_date, end_date)
        activity_records = self.db_manager.get_activity_records(start_date, end_date)
        hr_records = self.db_manager.get_heart_rate_records(start_date, end_date)
        weight_records = self.db_manager.get_weight_records(start_date, end_date)
        
        sleep_df = self._records_to_dataframe(
            sleep_records, 
            ["total_minutes", "deep_minutes", "rem_minutes", "sleep_efficiency"]
        )
        sleep_df = sleep_df.rename(columns={
            "total_minutes": "sleep_total_minutes",
            "deep_minutes": "sleep_deep_minutes",
            "rem_minutes": "sleep_rem_minutes",
            "sleep_efficiency": "sleep_efficiency"
        })
        
        activity_df = self._records_to_dataframe(
            activity_records,
            ["steps", "active_minutes", "calories_burned", "distance_km"]
        )
        activity_df = activity_df.rename(columns={
            "steps": "activity_steps",
            "active_minutes": "activity_active_minutes",
            "calories_burned": "activity_calories",
            "distance_km": "activity_distance"
        })
        
        hr_df = self._records_to_dataframe(
            hr_records,
            ["resting_hr", "avg_hr", "hr_variability"]
        )
        hr_df = hr_df.rename(columns={
            "resting_hr": "hr_resting",
            "avg_hr": "hr_average",
            "hr_variability": "hr_variability"
        })
        
        weight_df = self._records_to_dataframe(
            weight_records,
            ["weight_kg", "body_fat_percent", "bmi"]
        )
        weight_df = weight_df.rename(columns={
            "weight_kg": "weight_kg",
            "body_fat_percent": "body_fat",
            "bmi": "bmi"
        })
        
        combined_df = sleep_df
        for df in [activity_df, hr_df, weight_df]:
            if not df.empty:
                combined_df = pd.merge(combined_df, df, on="date", how="outer")
        
        return combined_df
    
    def calculate_correlation(self, metric1: str, metric2: str,
                              start_date: Optional[date] = None,
                              end_date: Optional[date] = None,
                              lag_days: int = 0) -> Dict[str, Any]:
        df = self.get_combined_metrics(start_date, end_date)
        
        if df.empty or metric1 not in df.columns or metric2 not in df.columns:
            return {
                "metric1": metric1,
                "metric2": metric2,
                "correlation": None,
                "p_value": None,
                "sample_size": 0,
                "strength": CorrelationStrength.NEGLIGIBLE.value,
                "significant": False
            }
        
        df = df.dropna(subset=[metric1, metric2])
        
        if lag_days != 0:
            df[metric2] = df[metric2].shift(lag_days)
            df = df.dropna()
        
        if len(df) < 5:
            return {
                "metric1": metric1,
                "metric2": metric2,
                "correlation": None,
                "p_value": None,
                "sample_size": len(df),
                "strength": CorrelationStrength.NEGLIGIBLE.value,
                "significant": False,
                "lag_days": lag_days
            }
        
        try:
            corr, p_value = pearsonr(df[metric1], df[metric2])
            spearman_corr, _ = spearmanr(df[metric1], df[metric2])
        except Exception:
            return {
                "metric1": metric1,
                "metric2": metric2,
                "correlation": None,
                "p_value": None,
                "sample_size": len(df),
                "strength": CorrelationStrength.NEGLIGIBLE.value,
                "significant": False,
                "lag_days": lag_days
            }
        
        strength = self._interpret_correlation(corr)
        significant = p_value < 0.05
        
        return {
            "metric1": metric1,
            "metric2": metric2,
            "correlation": round(corr, 3),
            "spearman_correlation": round(spearman_corr, 3),
            "p_value": round(p_value, 4),
            "sample_size": len(df),
            "strength": strength.value,
            "significant": significant,
            "lag_days": lag_days
        }
    
    def _interpret_correlation(self, r: float) -> CorrelationStrength:
        abs_r = abs(r)
        
        if abs_r >= 0.9:
            return CorrelationStrength.VERY_STRONG_POS if r > 0 else CorrelationStrength.VERY_STRONG_NEG
        elif abs_r >= 0.7:
            return CorrelationStrength.STRONG_POS if r > 0 else CorrelationStrength.STRONG_NEG
        elif abs_r >= 0.5:
            return CorrelationStrength.MODERATE_POS if r > 0 else CorrelationStrength.MODERATE_NEG
        elif abs_r >= 0.3:
            return CorrelationStrength.WEAK_POS if r > 0 else CorrelationStrength.WEAK_NEG
        else:
            return CorrelationStrength.NEGLIGIBLE
    
    def analyze_trend(self, metric: str,
                      start_date: Optional[date] = None,
                      end_date: Optional[date] = None) -> Dict[str, Any]:
        df = self.get_combined_metrics(start_date, end_date)
        
        if df.empty or metric not in df.columns:
            return {
                "metric": metric,
                "direction": TrendDirection.STABLE.value,
                "slope": 0,
                "p_value": None,
                "r_squared": 0,
                "change_percent": 0
            }
        
        df = df.dropna(subset=[metric])
        if len(df) < 3:
            return {
                "metric": metric,
                "direction": TrendDirection.STABLE.value,
                "slope": 0,
                "p_value": None,
                "r_squared": 0,
                "change_percent": 0,
                "sample_size": len(df)
            }
        
        x = np.arange(len(df))
        y = df[metric].values
        
        try:
            slope, intercept, r_value, p_value, std_err = linregress(x, y)
            r_squared = r_value ** 2
        except Exception:
            return {
                "metric": metric,
                "direction": TrendDirection.STABLE.value,
                "slope": 0,
                "p_value": None,
                "r_squared": 0,
                "change_percent": 0,
                "sample_size": len(df)
            }
        
        if abs(slope) < 0.001:
            direction = TrendDirection.STABLE
        elif slope > 0:
            direction = TrendDirection.UP
        else:
            direction = TrendDirection.DOWN
        
        first_value = df[metric].iloc[0]
        last_value = df[metric].iloc[-1]
        change_percent = ((last_value - first_value) / first_value * 100) if first_value != 0 else 0
        
        return {
            "metric": metric,
            "direction": direction.value,
            "slope": round(slope, 4),
            "p_value": round(p_value, 4) if p_value is not None else None,
            "r_squared": round(r_squared, 3),
            "change_percent": round(change_percent, 2),
            "first_value": round(first_value, 2),
            "last_value": round(last_value, 2),
            "sample_size": len(df)
        }
    
    def calculate_all_correlations(self, start_date: Optional[date] = None,
                                    end_date: Optional[date] = None,
                                    include_lag_analysis: bool = True) -> List[Dict[str, Any]]:
        metric_pairs = [
            ("sleep_total_minutes", "hr_resting"),
            ("sleep_total_minutes", "activity_steps"),
            ("sleep_deep_minutes", "hr_resting"),
            ("sleep_efficiency", "hr_resting"),
            ("activity_steps", "hr_resting"),
            ("activity_active_minutes", "sleep_total_minutes"),
            ("activity_calories", "weight_kg"),
            ("sleep_total_minutes", "hr_variability"),
            ("activity_steps", "hr_variability"),
            ("sleep_deep_minutes", "hr_variability"),
        ]
        
        results = []
        
        for metric1, metric2 in metric_pairs:
            corr_result = self.calculate_correlation(
                metric1, metric2, start_date, end_date, lag_days=0
            )
            if corr_result["significant"] or abs(corr_result.get("correlation", 0) or 0) >= 0.3:
                results.append({
                    **corr_result,
                    "analysis_type": "同期"
                })
            
            if include_lag_analysis:
                lag_result = self.calculate_correlation(
                    metric1, metric2, start_date, end_date, lag_days=1
                )
                if lag_result["significant"] or abs(lag_result.get("correlation", 0) or 0) >= 0.3:
                    results.append({
                        **lag_result,
                        "analysis_type": "滞后1天"
                    })
        
        return sorted(
            results,
            key=lambda x: abs(x.get("correlation", 0) or 0),
            reverse=True
        )
    
    def generate_insights(self, start_date: Optional[date] = None,
                          end_date: Optional[date] = None) -> List[HealthInsight]:
        insights = []
        correlations = self.calculate_all_correlations(start_date, end_date)
        
        significant_corrs = [c for c in correlations if c["significant"]]
        
        for corr in significant_corrs[:5]:
            insight = self._create_correlation_insight(corr)
            if insight:
                insights.append(insight)
        
        trend_metrics = [
            "sleep_total_minutes", "sleep_efficiency",
            "activity_steps", "activity_active_minutes",
            "hr_resting", "weight_kg"
        ]
        
        for metric in trend_metrics:
            trend = self.analyze_trend(metric, start_date, end_date)
            if trend["direction"] != TrendDirection.STABLE.value and abs(trend["change_percent"]) > 5:
                insight = self._create_trend_insight(trend)
                if insight:
                    insights.append(insight)
        
        return insights
    
    def _create_correlation_insight(self, corr: Dict[str, Any]) -> Optional[HealthInsight]:
        metric_names = {
            "sleep_total_minutes": "总睡眠时长",
            "sleep_deep_minutes": "深度睡眠时长",
            "sleep_efficiency": "睡眠效率",
            "hr_resting": "静息心率",
            "hr_variability": "心率变异性",
            "activity_steps": "步数",
            "activity_active_minutes": "活动分钟数",
            "activity_calories": "消耗卡路里",
            "weight_kg": "体重"
        }
        
        m1_name = metric_names.get(corr["metric1"], corr["metric1"])
        m2_name = metric_names.get(corr["metric2"], corr["metric2"])
        
        corr_value = corr.get("correlation")
        if corr_value is None:
            return None
        
        is_positive = corr_value > 0
        
        if corr["analysis_type"] == "滞后1天":
            if is_positive:
                description = f"数据显示，当{m1_name}增加时，次日{m2_name}倾向于上升（相关系数: {corr_value}）。"
            else:
                description = f"数据显示，当{m1_name}增加时，次日{m2_name}倾向于下降（相关系数: {corr_value}）。"
        else:
            if is_positive:
                description = f"数据显示，{m1_name}与{m2_name}存在正相关关系（相关系数: {corr_value}）。"
            else:
                description = f"数据显示，{m1_name}与{m2_name}存在负相关关系（相关系数: {corr_value}）。"
        
        return HealthInsight(
            insight_date=date.today(),
            category="相关性分析",
            title=f"{m1_name}与{m2_name}的关系发现",
            description=description,
            related_metrics=[corr["metric1"], corr["metric2"]],
            correlation_score=corr_value,
            trend="上升" if is_positive else "下降",
            source="analysis"
        )
    
    def _create_trend_insight(self, trend: Dict[str, Any]) -> Optional[HealthInsight]:
        metric_names = {
            "sleep_total_minutes": "总睡眠时长（分钟）",
            "sleep_efficiency": "睡眠效率（%）",
            "activity_steps": "每日步数",
            "activity_active_minutes": "活动分钟数",
            "hr_resting": "静息心率（BPM）",
            "weight_kg": "体重（kg）"
        }
        
        metric_name = metric_names.get(trend["metric"], trend["metric"])
        
        direction = trend["direction"]
        change_pct = trend["change_percent"]
        
        if direction == TrendDirection.UP.value:
            description = f"{metric_name}呈现上升趋势，期间变化率为{change_pct}%。当前值为{trend['last_value']}。"
        else:
            description = f"{metric_name}呈现下降趋势，期间变化率为{change_pct}%。当前值为{trend['last_value']}。"
        
        return HealthInsight(
            insight_date=date.today(),
            category="趋势分析",
            title=f"{metric_name}趋势变化",
            description=description,
            related_metrics=[trend["metric"]],
            correlation_score=None,
            trend=direction,
            source="analysis"
        )
    
    def get_metric_statistics(self, metric: str,
                               start_date: Optional[date] = None,
                               end_date: Optional[date] = None) -> Dict[str, Any]:
        df = self.get_combined_metrics(start_date, end_date)
        
        if df.empty or metric not in df.columns:
            return {}
        
        series = df[metric].dropna()
        
        if series.empty:
            return {}
        
        return {
            "metric": metric,
            "count": len(series),
            "mean": round(series.mean(), 2),
            "median": round(series.median(), 2),
            "std": round(series.std(), 2) if len(series) > 1 else None,
            "min": round(series.min(), 2),
            "max": round(series.max(), 2),
            "q25": round(series.quantile(0.25), 2),
            "q75": round(series.quantile(0.75), 2)
        }
