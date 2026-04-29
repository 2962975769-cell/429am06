from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional, Dict, Any
from enum import Enum


class SleepStage(Enum):
    AWAKE = "awake"
    REM = "rem"
    LIGHT = "light"
    DEEP = "deep"


@dataclass
class SleepRecord:
    record_date: date
    bed_time: Optional[datetime] = None
    wake_time: Optional[datetime] = None
    total_minutes: Optional[float] = None
    deep_minutes: Optional[float] = None
    rem_minutes: Optional[float] = None
    light_minutes: Optional[float] = None
    awake_minutes: Optional[float] = None
    sleep_efficiency: Optional[float] = None
    source: str = "manual"
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class ActivityRecord:
    record_date: date
    steps: Optional[int] = None
    active_minutes: Optional[float] = None
    calories_burned: Optional[float] = None
    distance_km: Optional[float] = None
    floors_climbed: Optional[int] = None
    activity_type: Optional[str] = None
    source: str = "manual"
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class HeartRateRecord:
    record_date: date
    resting_hr: Optional[int] = None
    avg_hr: Optional[int] = None
    max_hr: Optional[int] = None
    min_hr: Optional[int] = None
    hr_variability: Optional[float] = None
    source: str = "manual"
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class WeightRecord:
    record_date: date
    weight_kg: Optional[float] = None
    body_fat_percent: Optional[float] = None
    bmi: Optional[float] = None
    muscle_mass_kg: Optional[float] = None
    source: str = "manual"
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class HealthInsight:
    insight_date: date
    category: str
    title: str
    description: str
    related_metrics: list
    correlation_score: Optional[float] = None
    trend: str
    source: str = "analysis"
    created_at: datetime = None


@dataclass
class WeeklyReport:
    report_id: str
    start_date: date
    end_date: date
    generated_at: datetime
    summary: Dict[str, Any]
    trends: Dict[str, Any]
    correlations: list
    recommendations: list
    raw_data_summary: Optional[Dict[str, Any]] = None
