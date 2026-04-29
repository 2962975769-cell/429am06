import json
import random
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from abc import ABC, abstractmethod

from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, 
    WeightRecord
)
from database import DatabaseManager


class DataSource(ABC):
    @abstractmethod
    def get_name(self) -> str:
        pass
    
    @abstractmethod
    def fetch_data(self, start_date: date, end_date: date) -> Dict[str, List[Any]]:
        pass


class ManualInputSource(DataSource):
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
    
    def get_name(self) -> str:
        return "manual"
    
    def add_sleep_data(self, record: SleepRecord) -> None:
        self.db_manager.save_sleep_record(record)
    
    def add_activity_data(self, record: ActivityRecord) -> None:
        self.db_manager.save_activity_record(record)
    
    def add_heart_rate_data(self, record: HeartRateRecord) -> None:
        self.db_manager.save_heart_rate_record(record)
    
    def add_weight_data(self, record: WeightRecord) -> None:
        self.db_manager.save_weight_record(record)
    
    def fetch_data(self, start_date: date, end_date: date) -> Dict[str, List[Any]]:
        return {
            "sleep": self.db_manager.get_sleep_records(start_date, end_date),
            "activity": self.db_manager.get_activity_records(start_date, end_date),
            "heart_rate": self.db_manager.get_heart_rate_records(start_date, end_date),
            "weight": self.db_manager.get_weight_records(start_date, end_date)
        }


class AppleHealthSimulator(DataSource):
    def __init__(self):
        self.seed = hash(datetime.now().date())
        random.seed(self.seed)
    
    def get_name(self) -> str:
        return "apple_health_simulated"
    
    def _generate_sleep_record(self, record_date: date) -> SleepRecord:
        avg_sleep_minutes = 420
        variation = random.randint(-60, 90)
        total_minutes = avg_sleep_minutes + variation
        
        deep_ratio = random.uniform(0.15, 0.25)
        rem_ratio = random.uniform(0.20, 0.25)
        light_ratio = random.uniform(0.45, 0.55)
        awake_ratio = 1 - deep_ratio - rem_ratio - light_ratio
        
        bed_hour = random.randint(22, 23) + random.random()
        bed_time = datetime.combine(record_date, datetime.min.time()) + timedelta(hours=bed_hour)
        
        wake_time = bed_time + timedelta(minutes=total_minutes)
        
        sleep_efficiency = random.uniform(75, 95)
        
        return SleepRecord(
            record_date=record_date,
            bed_time=bed_time,
            wake_time=wake_time,
            total_minutes=total_minutes,
            deep_minutes=round(total_minutes * deep_ratio, 1),
            rem_minutes=round(total_minutes * rem_ratio, 1),
            light_minutes=round(total_minutes * light_ratio, 1),
            awake_minutes=round(total_minutes * max(awake_ratio, 0), 1),
            sleep_efficiency=round(sleep_efficiency, 1),
            source=self.get_name()
        )
    
    def _generate_activity_record(self, record_date: date) -> ActivityRecord:
        weekday = record_date.weekday()
        
        if weekday < 5:
            base_steps = 6000
            variation = random.randint(-2000, 4000)
        else:
            base_steps = 8000
            variation = random.randint(-3000, 7000)
        
        steps = max(0, base_steps + variation)
        active_minutes = round(steps * 0.08 + random.randint(-10, 20), 1)
        calories_burned = round(1800 + steps * 0.15 + random.randint(-100, 200), 1)
        distance_km = round(steps * 0.00075, 2)
        floors_climbed = random.randint(5, 20) if steps > 4000 else random.randint(0, 5)
        
        activity_type = None
        if random.random() > 0.6:
            activities = ["walking", "running", "cycling", "strength_training", "yoga"]
            activity_type = random.choice(activities)
        
        return ActivityRecord(
            record_date=record_date,
            steps=steps,
            active_minutes=max(0, active_minutes),
            calories_burned=calories_burned,
            distance_km=distance_km,
            floors_climbed=floors_climbed,
            activity_type=activity_type,
            source=self.get_name()
        )
    
    def _generate_heart_rate_record(self, record_date: date) -> HeartRateRecord:
        base_resting = 62
        variation = random.randint(-8, 12)
        resting_hr = max(50, min(85, base_resting + variation))
        
        avg_hr = resting_hr + random.randint(10, 25)
        max_hr = avg_hr + random.randint(20, 50)
        min_hr = max(45, resting_hr - random.randint(2, 8))
        hr_variability = round(random.uniform(25, 60), 1)
        
        return HeartRateRecord(
            record_date=record_date,
            resting_hr=resting_hr,
            avg_hr=avg_hr,
            max_hr=max_hr,
            min_hr=min_hr,
            hr_variability=hr_variability,
            source=self.get_name()
        )
    
    def _generate_weight_record(self, record_date: date) -> WeightRecord:
        base_weight = 70.0
        day_variation = (record_date - date(2020, 1, 1)).days * 0.002
        random_variation = random.uniform(-0.8, 0.8)
        
        weight_kg = round(base_weight + day_variation + random_variation, 1)
        body_fat = round(random.uniform(18, 24), 1)
        bmi = round(weight_kg / 1.75 ** 2, 1)
        muscle_mass = round(weight_kg * (1 - body_fat / 100), 1)
        
        return WeightRecord(
            record_date=record_date,
            weight_kg=weight_kg,
            body_fat_percent=body_fat,
            bmi=bmi,
            muscle_mass_kg=muscle_mass,
            source=self.get_name()
        )
    
    def fetch_data(self, start_date: date, end_date: date) -> Dict[str, List[Any]]:
        sleep_records = []
        activity_records = []
        heart_rate_records = []
        weight_records = []
        
        current_date = start_date
        while current_date <= end_date:
            sleep_records.append(self._generate_sleep_record(current_date))
            activity_records.append(self._generate_activity_record(current_date))
            heart_rate_records.append(self._generate_heart_rate_record(current_date))
            
            if current_date.day % 3 == 0 or current_date == end_date:
                weight_records.append(self._generate_weight_record(current_date))
            
            current_date += timedelta(days=1)
        
        return {
            "sleep": sleep_records,
            "activity": activity_records,
            "heart_rate": heart_rate_records,
            "weight": weight_records
        }


class GoogleFitSimulator(AppleHealthSimulator):
    def __init__(self):
        super().__init__()
        self.seed = hash(datetime.now().date()) + 1000
        random.seed(self.seed)
    
    def get_name(self) -> str:
        return "google_fit_simulated"


class DataCollector:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.sources: Dict[str, DataSource] = {
            "manual": ManualInputSource(db_manager),
            "apple_health": AppleHealthSimulator(),
            "google_fit": GoogleFitSimulator()
        }
    
    def get_available_sources(self) -> List[str]:
        return list(self.sources.keys())
    
    def import_from_source(self, source_name: str, 
                           start_date: date, 
                           end_date: date,
                           save_to_db: bool = True) -> Dict[str, List[Any]]:
        if source_name not in self.sources:
            raise ValueError(f"Unknown data source: {source_name}")
        
        source = self.sources[source_name]
        data = source.fetch_data(start_date, end_date)
        
        if save_to_db and source_name != "manual":
            for record in data.get("sleep", []):
                self.db_manager.save_sleep_record(record)
            for record in data.get("activity", []):
                self.db_manager.save_activity_record(record)
            for record in data.get("heart_rate", []):
                self.db_manager.save_heart_rate_record(record)
            for record in data.get("weight", []):
                self.db_manager.save_weight_record(record)
        
        return data
    
    def add_manual_record(self, record_type: str, **kwargs) -> None:
        manual_source = self.sources["manual"]
        
        if record_type == "sleep":
            record = SleepRecord(source="manual", **kwargs)
            manual_source.add_sleep_data(record)
        elif record_type == "activity":
            record = ActivityRecord(source="manual", **kwargs)
            manual_source.add_activity_data(record)
        elif record_type == "heart_rate":
            record = HeartRateRecord(source="manual", **kwargs)
            manual_source.add_heart_rate_data(record)
        elif record_type == "weight":
            record = WeightRecord(source="manual", **kwargs)
            manual_source.add_weight_data(record)
        else:
            raise ValueError(f"Unknown record type: {record_type}")
    
    def load_sample_data(self, days: int = 30) -> None:
        end_date = date.today()
        start_date = end_date - timedelta(days=days - 1)
        
        self.import_from_source(
            source_name="apple_health",
            start_date=start_date,
            end_date=end_date,
            save_to_db=True
        )
