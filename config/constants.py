from datetime import date
from enum import Enum

APP_NAME = "个人健康数据仪表盘"
APP_VERSION = "2.0.0"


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


class ReportPriority(Enum):
    HIGH = "高优先级"
    MEDIUM = "中优先级"
    LOW = "低优先级"


class SleepStage(Enum):
    AWAKE = "awake"
    REM = "rem"
    LIGHT = "light"
    DEEP = "deep"


class UserRole(Enum):
    ADMIN = "admin"
    USER = "user"
    GUEST = "guest"


class SyncStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


SLEEP_GUIDELINES = {
    "optimal_hours": 7.0,
    "min_hours": 6.0,
    "max_hours": 9.0,
    "optimal_efficiency": 85.0,
    "deep_sleep_ratio_min": 0.15,
    "deep_sleep_ratio_max": 0.25,
    "min_minutes_per_night": 180,
    "max_minutes_per_night": 720
}

ACTIVITY_GUIDELINES = {
    "daily_steps_goal": 8000,
    "active_minutes_goal": 30,
    "weekly_activity_days": 5,
    "min_steps_per_day": 0,
    "max_steps_per_day": 50000,
    "min_active_minutes": 0,
    "max_active_minutes": 480
}

HR_GUIDELINES = {
    "resting_hr_optimal_min": 50,
    "resting_hr_optimal_max": 70,
    "resting_hr_warning_high": 85,
    "resting_hr_critical_high": 100,
    "resting_hr_warning_low": 45,
    "hrv_optimal_min": 30,
    "hrv_optimal_max": 100,
    "min_hr": 30,
    "max_hr": 220
}

WEIGHT_GUIDELINES = {
    "min_weight_kg": 30.0,
    "max_weight_kg": 200.0,
    "min_height_m": 1.0,
    "max_height_m": 2.5,
    "min_body_fat_percent": 5.0,
    "max_body_fat_percent": 60.0,
    "bmi_underweight": 18.5,
    "bmi_normal": 24.9,
    "bmi_overweight": 29.9
}

VALIDATION_RANGES = {
    "sleep": {
        "total_minutes": (0, 720),
        "deep_minutes": (0, 360),
        "rem_minutes": (0, 240),
        "light_minutes": (0, 480),
        "awake_minutes": (0, 180),
        "sleep_efficiency": (0, 100)
    },
    "activity": {
        "steps": (0, 50000),
        "active_minutes": (0, 480),
        "calories_burned": (0, 5000),
        "distance_km": (0, 100),
        "floors_climbed": (0, 200)
    },
    "heart_rate": {
        "resting_hr": (30, 150),
        "avg_hr": (40, 180),
        "max_hr": (50, 220),
        "min_hr": (30, 150),
        "hr_variability": (0, 150)
    },
    "weight": {
        "weight_kg": (30.0, 200.0),
        "body_fat_percent": (5.0, 60.0),
        "bmi": (10.0, 50.0),
        "muscle_mass_kg": (10.0, 100.0)
    }
}

CORRELATION_PAIRS = [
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

METRIC_DISPLAY_NAMES = {
    "sleep_total_minutes": "总睡眠时长",
    "sleep_deep_minutes": "深度睡眠",
    "sleep_rem_minutes": "REM睡眠",
    "sleep_efficiency": "睡眠效率",
    "activity_steps": "每日步数",
    "activity_active_minutes": "活动分钟数",
    "activity_calories": "消耗卡路里",
    "activity_distance": "活动距离",
    "hr_resting": "静息心率",
    "hr_average": "平均心率",
    "hr_variability": "心率变异性",
    "weight_kg": "体重",
    "body_fat": "体脂率",
    "bmi": "BMI"
}

ACTIVITY_TYPES = [
    "walking",
    "running",
    "cycling",
    "swimming",
    "strength_training",
    "yoga",
    "pilates",
    "hiking",
    "dancing",
    "other"
]

DATA_SOURCES = [
    "manual",
    "apple_health",
    "google_fit",
    "fitbit",
    "mi_band",
    "garmin",
    "imported"
]
