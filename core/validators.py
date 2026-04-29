from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple, TypeVar
from dataclasses import dataclass
import re

from config.constants import VALIDATION_RANGES, ACTIVITY_TYPES, DATA_SOURCES
from core.exceptions import ValidationError
from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, WeightRecord
)


T = TypeVar('T')


@dataclass
class ValidationResult:
    valid: bool
    errors: List[str]
    warnings: List[str]
    cleaned_data: Optional[Dict[str, Any]] = None
    
    def __bool__(self) -> bool:
        return self.valid
    
    @property
    def success(self) -> bool:
        return self.valid


class DataValidator:
    def __init__(self):
        self.validation_rules = VALIDATION_RANGES
    
    def validate_range(
        self,
        value: Any,
        min_val: Any,
        max_val: Any,
        field_name: str,
        nullable: bool = True
    ) -> ValidationResult:
        if value is None:
            if nullable:
                return ValidationResult(valid=True, errors=[], warnings=[])
            else:
                return ValidationResult(
                    valid=False,
                    errors=[f"{field_name} 不能为空"],
                    warnings=[]
                )
        
        try:
            value = float(value)
        except (TypeError, ValueError):
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 必须是数值类型"],
                warnings=[]
            )
        
        if value < min_val or value > max_val:
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 必须在 [{min_val}, {max_val}] 范围内，当前值: {value}"],
                warnings=[]
            )
        
        return ValidationResult(valid=True, errors=[], warnings=[])
    
    def validate_date(
        self,
        value: Any,
        field_name: str,
        min_date: Optional[date] = None,
        max_date: Optional[date] = None,
        nullable: bool = True
    ) -> ValidationResult:
        if value is None:
            if nullable:
                return ValidationResult(valid=True, errors=[], warnings=[])
            else:
                return ValidationResult(
                    valid=False,
                    errors=[f"{field_name} 不能为空"],
                    warnings=[]
                )
        
        if isinstance(value, str):
            try:
                if len(value) == 10:
                    value = datetime.strptime(value, "%Y-%m-%d").date()
                else:
                    value = datetime.fromisoformat(value).date()
            except ValueError:
                return ValidationResult(
                    valid=False,
                    errors=[f"{field_name} 日期格式无效，应为 YYYY-MM-DD"],
                    warnings=[]
                )
        
        if not isinstance(value, date):
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 必须是日期类型"],
                warnings=[]
            )
        
        if min_date and value < min_date:
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 不能早于 {min_date}"],
                warnings=[]
            )
        
        if max_date and value > max_date:
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 不能晚于 {max_date}"],
                warnings=[]
            )
        
        return ValidationResult(valid=True, errors=[], warnings=[])
    
    def validate_enum(
        self,
        value: Any,
        allowed_values: List[Any],
        field_name: str,
        nullable: bool = True
    ) -> ValidationResult:
        if value is None:
            if nullable:
                return ValidationResult(valid=True, errors=[], warnings=[])
            else:
                return ValidationResult(
                    valid=False,
                    errors=[f"{field_name} 不能为空"],
                    warnings=[]
                )
        
        if value not in allowed_values:
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 必须是以下值之一: {allowed_values}，当前值: {value}"],
                warnings=[]
            )
        
        return ValidationResult(valid=True, errors=[], warnings=[])
    
    def validate_string(
        self,
        value: Any,
        field_name: str,
        min_length: int = 0,
        max_length: int = 255,
        pattern: Optional[str] = None,
        nullable: bool = True
    ) -> ValidationResult:
        if value is None:
            if nullable:
                return ValidationResult(valid=True, errors=[], warnings=[])
            else:
                return ValidationResult(
                    valid=False,
                    errors=[f"{field_name} 不能为空"],
                    warnings=[]
                )
        
        if not isinstance(value, str):
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 必须是字符串类型"],
                warnings=[]
            )
        
        if len(value) < min_length:
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 长度不能少于 {min_length} 个字符"],
                warnings=[]
            )
        
        if len(value) > max_length:
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 长度不能超过 {max_length} 个字符"],
                warnings=[]
            )
        
        if pattern and not re.match(pattern, value):
            return ValidationResult(
                valid=False,
                errors=[f"{field_name} 格式不符合要求"],
                warnings=[]
            )
        
        return ValidationResult(valid=True, errors=[], warnings=[])


_sleep_validator = DataValidator()
_activity_validator = DataValidator()
_hr_validator = DataValidator()
_weight_validator = DataValidator()


def validate_sleep_record(
    record: SleepRecord,
    raise_error: bool = True
) -> ValidationResult:
    errors = []
    warnings = []
    cleaned_data = {}
    
    date_result = _sleep_validator.validate_date(
        record.record_date,
        "记录日期",
        max_date=date.today(),
        nullable=False
    )
    if not date_result:
        errors.extend(date_result.errors)
    
    if record.total_minutes is not None:
        result = _sleep_validator.validate_range(
            record.total_minutes,
            *VALIDATION_RANGES["sleep"]["total_minutes"],
            "总睡眠时长",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        cleaned_data["total_minutes"] = float(record.total_minutes)
    
    if record.deep_minutes is not None:
        result = _sleep_validator.validate_range(
            record.deep_minutes,
            *VALIDATION_RANGES["sleep"]["deep_minutes"],
            "深度睡眠时长",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.total_minutes and record.deep_minutes > record.total_minutes:
            errors.append("深度睡眠时长不能超过总睡眠时长")
        cleaned_data["deep_minutes"] = float(record.deep_minutes)
    
    if record.rem_minutes is not None:
        result = _sleep_validator.validate_range(
            record.rem_minutes,
            *VALIDATION_RANGES["sleep"]["rem_minutes"],
            "REM睡眠时长",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.total_minutes and record.rem_minutes > record.total_minutes:
            errors.append("REM睡眠时长不能超过总睡眠时长")
        cleaned_data["rem_minutes"] = float(record.rem_minutes)
    
    if record.sleep_efficiency is not None:
        result = _sleep_validator.validate_range(
            record.sleep_efficiency,
            *VALIDATION_RANGES["sleep"]["sleep_efficiency"],
            "睡眠效率",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.sleep_efficiency > 100:
            warnings.append("睡眠效率超过100%，可能存在数据错误")
        cleaned_data["sleep_efficiency"] = float(record.sleep_efficiency)
    
    if record.source:
        result = _sleep_validator.validate_enum(
            record.source,
            DATA_SOURCES,
            "数据来源",
            nullable=True
        )
        if not result:
            warnings.append(f"数据来源 '{record.source}' 不是标准值")
    
    if record.bed_time and record.wake_time:
        if record.wake_time < record.bed_time:
            warnings.append("起床时间早于上床时间，可能跨天睡眠")
    
    valid = len(errors) == 0
    
    result = ValidationResult(
        valid=valid,
        errors=errors,
        warnings=warnings,
        cleaned_data=cleaned_data
    )
    
    if raise_error and not valid:
        raise ValidationError(
            message="睡眠记录验证失败",
            details={"errors": errors, "warnings": warnings}
        )
    
    return result


def validate_activity_record(
    record: ActivityRecord,
    raise_error: bool = True
) -> ValidationResult:
    errors = []
    warnings = []
    cleaned_data = {}
    
    date_result = _activity_validator.validate_date(
        record.record_date,
        "记录日期",
        max_date=date.today(),
        nullable=False
    )
    if not date_result:
        errors.extend(date_result.errors)
    
    if record.steps is not None:
        result = _activity_validator.validate_range(
            record.steps,
            *VALIDATION_RANGES["activity"]["steps"],
            "步数",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.steps < 0:
            errors.append("步数不能为负数")
        cleaned_data["steps"] = int(record.steps)
    
    if record.active_minutes is not None:
        result = _activity_validator.validate_range(
            record.active_minutes,
            *VALIDATION_RANGES["activity"]["active_minutes"],
            "活动分钟数",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        cleaned_data["active_minutes"] = float(record.active_minutes)
    
    if record.calories_burned is not None:
        result = _activity_validator.validate_range(
            record.calories_burned,
            *VALIDATION_RANGES["activity"]["calories_burned"],
            "消耗卡路里",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.calories_burned < 0:
            errors.append("消耗卡路里不能为负数")
        cleaned_data["calories_burned"] = float(record.calories_burned)
    
    if record.distance_km is not None:
        result = _activity_validator.validate_range(
            record.distance_km,
            *VALIDATION_RANGES["activity"]["distance_km"],
            "距离",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.distance_km < 0:
            errors.append("距离不能为负数")
        cleaned_data["distance_km"] = float(record.distance_km)
    
    if record.floors_climbed is not None:
        result = _activity_validator.validate_range(
            record.floors_climbed,
            *VALIDATION_RANGES["activity"]["floors_climbed"],
            "爬楼层数",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.floors_climbed < 0:
            errors.append("爬楼层数不能为负数")
        cleaned_data["floors_climbed"] = int(record.floors_climbed)
    
    if record.activity_type:
        result = _activity_validator.validate_enum(
            record.activity_type,
            ACTIVITY_TYPES,
            "活动类型",
            nullable=True
        )
        if not result:
            warnings.append(f"活动类型 '{record.activity_type}' 不是标准值")
    
    if record.source:
        result = _activity_validator.validate_enum(
            record.source,
            DATA_SOURCES,
            "数据来源",
            nullable=True
        )
        if not result:
            warnings.append(f"数据来源 '{record.source}' 不是标准值")
    
    valid = len(errors) == 0
    
    result = ValidationResult(
        valid=valid,
        errors=errors,
        warnings=warnings,
        cleaned_data=cleaned_data
    )
    
    if raise_error and not valid:
        raise ValidationError(
            message="活动记录验证失败",
            details={"errors": errors, "warnings": warnings}
        )
    
    return result


def validate_heart_rate_record(
    record: HeartRateRecord,
    raise_error: bool = True
) -> ValidationResult:
    errors = []
    warnings = []
    cleaned_data = {}
    
    date_result = _hr_validator.validate_date(
        record.record_date,
        "记录日期",
        max_date=date.today(),
        nullable=False
    )
    if not date_result:
        errors.extend(date_result.errors)
    
    if record.resting_hr is not None:
        result = _hr_validator.validate_range(
            record.resting_hr,
            *VALIDATION_RANGES["heart_rate"]["resting_hr"],
            "静息心率",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.resting_hr < 30:
            warnings.append("静息心率偏低，请确认数据准确性")
        elif record.resting_hr > 100:
            warnings.append("静息心率偏高，建议关注健康状况")
        cleaned_data["resting_hr"] = int(record.resting_hr)
    
    if record.avg_hr is not None:
        result = _hr_validator.validate_range(
            record.avg_hr,
            *VALIDATION_RANGES["heart_rate"]["avg_hr"],
            "平均心率",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        cleaned_data["avg_hr"] = int(record.avg_hr)
    
    if record.max_hr is not None:
        result = _hr_validator.validate_range(
            record.max_hr,
            *VALIDATION_RANGES["heart_rate"]["max_hr"],
            "最高心率",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.avg_hr and record.max_hr < record.avg_hr:
            errors.append("最高心率不能低于平均心率")
        cleaned_data["max_hr"] = int(record.max_hr)
    
    if record.min_hr is not None:
        result = _hr_validator.validate_range(
            record.min_hr,
            *VALIDATION_RANGES["heart_rate"]["min_hr"],
            "最低心率",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.avg_hr and record.min_hr > record.avg_hr:
            errors.append("最低心率不能高于平均心率")
        cleaned_data["min_hr"] = int(record.min_hr)
    
    if record.hr_variability is not None:
        result = _hr_validator.validate_range(
            record.hr_variability,
            *VALIDATION_RANGES["heart_rate"]["hr_variability"],
            "心率变异性",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        cleaned_data["hr_variability"] = float(record.hr_variability)
    
    if record.resting_hr and record.avg_hr:
        if record.resting_hr > record.avg_hr:
            warnings.append("静息心率高于平均心率，可能存在数据异常")
    
    if record.source:
        result = _hr_validator.validate_enum(
            record.source,
            DATA_SOURCES,
            "数据来源",
            nullable=True
        )
        if not result:
            warnings.append(f"数据来源 '{record.source}' 不是标准值")
    
    valid = len(errors) == 0
    
    result = ValidationResult(
        valid=valid,
        errors=errors,
        warnings=warnings,
        cleaned_data=cleaned_data
    )
    
    if raise_error and not valid:
        raise ValidationError(
            message="心率记录验证失败",
            details={"errors": errors, "warnings": warnings}
        )
    
    return result


def validate_weight_record(
    record: WeightRecord,
    raise_error: bool = True
) -> ValidationResult:
    errors = []
    warnings = []
    cleaned_data = {}
    
    date_result = _weight_validator.validate_date(
        record.record_date,
        "记录日期",
        max_date=date.today(),
        nullable=False
    )
    if not date_result:
        errors.extend(date_result.errors)
    
    if record.weight_kg is not None:
        result = _weight_validator.validate_range(
            record.weight_kg,
            *VALIDATION_RANGES["weight"]["weight_kg"],
            "体重",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        cleaned_data["weight_kg"] = float(record.weight_kg)
    
    if record.body_fat_percent is not None:
        result = _weight_validator.validate_range(
            record.body_fat_percent,
            *VALIDATION_RANGES["weight"]["body_fat_percent"],
            "体脂率",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        cleaned_data["body_fat_percent"] = float(record.body_fat_percent)
    
    if record.bmi is not None:
        result = _weight_validator.validate_range(
            record.bmi,
            *VALIDATION_RANGES["weight"]["bmi"],
            "BMI",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.bmi < 16:
            warnings.append("BMI 严重偏低，建议关注营养状况")
        elif record.bmi > 35:
            warnings.append("BMI 偏高，建议关注体重管理")
        cleaned_data["bmi"] = float(record.bmi)
    
    if record.muscle_mass_kg is not None:
        result = _weight_validator.validate_range(
            record.muscle_mass_kg,
            *VALIDATION_RANGES["weight"]["muscle_mass_kg"],
            "肌肉量",
            nullable=True
        )
        if not result:
            errors.extend(result.errors)
        
        if record.weight_kg and record.muscle_mass_kg > record.weight_kg:
            errors.append("肌肉量不能超过总体重")
        cleaned_data["muscle_mass_kg"] = float(record.muscle_mass_kg)
    
    if record.weight_kg and record.body_fat_percent:
        fat_mass = record.weight_kg * (record.body_fat_percent / 100)
        if record.muscle_mass_kg and fat_mass + record.muscle_mass_kg > record.weight_kg:
            warnings.append("脂肪量 + 肌肉量超过总体重，可能存在数据异常")
    
    if record.source:
        result = _weight_validator.validate_enum(
            record.source,
            DATA_SOURCES,
            "数据来源",
            nullable=True
        )
        if not result:
            warnings.append(f"数据来源 '{record.source}' 不是标准值")
    
    valid = len(errors) == 0
    
    result = ValidationResult(
        valid=valid,
        errors=errors,
        warnings=warnings,
        cleaned_data=cleaned_data
    )
    
    if raise_error and not valid:
        raise ValidationError(
            message="体重记录验证失败",
            details={"errors": errors, "warnings": warnings}
        )
    
    return result


def validate_date_range(
    start_date: date,
    end_date: date,
    max_days: int = 365,
    raise_error: bool = True
) -> ValidationResult:
    errors = []
    warnings = []
    
    if start_date > end_date:
        errors.append("开始日期不能晚于结束日期")
    
    if end_date > date.today():
        errors.append("结束日期不能晚于今天")
    
    days_diff = (end_date - start_date).days
    if days_diff > max_days:
        errors.append(f"日期范围不能超过 {max_days} 天，当前为 {days_diff} 天")
    
    if days_diff < 0:
        errors.append("日期范围无效")
    
    valid = len(errors) == 0
    
    result = ValidationResult(
        valid=valid,
        errors=errors,
        warnings=warnings
    )
    
    if raise_error and not valid:
        raise ValidationError(
            message="日期范围验证失败",
            details={"errors": errors}
        )
    
    return result


def validate_metric_value(
    metric_name: str,
    value: Any,
    raise_error: bool = True
) -> ValidationResult:
    validator = DataValidator()
    
    metric_ranges = {
        "sleep_total_minutes": VALIDATION_RANGES["sleep"]["total_minutes"],
        "sleep_deep_minutes": VALIDATION_RANGES["sleep"]["deep_minutes"],
        "sleep_rem_minutes": VALIDATION_RANGES["sleep"]["rem_minutes"],
        "sleep_efficiency": VALIDATION_RANGES["sleep"]["sleep_efficiency"],
        "activity_steps": VALIDATION_RANGES["activity"]["steps"],
        "activity_active_minutes": VALIDATION_RANGES["activity"]["active_minutes"],
        "activity_calories": VALIDATION_RANGES["activity"]["calories_burned"],
        "activity_distance": VALIDATION_RANGES["activity"]["distance_km"],
        "hr_resting": VALIDATION_RANGES["heart_rate"]["resting_hr"],
        "hr_avg": VALIDATION_RANGES["heart_rate"]["avg_hr"],
        "hr_max": VALIDATION_RANGES["heart_rate"]["max_hr"],
        "hr_variability": VALIDATION_RANGES["heart_rate"]["hr_variability"],
        "weight_kg": VALIDATION_RANGES["weight"]["weight_kg"],
        "body_fat": VALIDATION_RANGES["weight"]["body_fat_percent"],
        "bmi": VALIDATION_RANGES["weight"]["bmi"],
        "muscle_mass": VALIDATION_RANGES["weight"]["muscle_mass_kg"]
    }
    
    if metric_name not in metric_ranges:
        result = ValidationResult(
            valid=False,
            errors=[f"未知的指标名称: {metric_name}"],
            warnings=[]
        )
    else:
        min_val, max_val = metric_ranges[metric_name]
        result = validator.validate_range(
            value,
            min_val,
            max_val,
            metric_name,
            nullable=True
        )
    
    if raise_error and not result:
        raise ValidationError(
            message=f"指标 {metric_name} 验证失败",
            details={"errors": result.errors}
        )
    
    return result
