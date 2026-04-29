import json
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
import random

from apis.base import (
    BaseHealthAPI,
    APIConfig,
    SyncResult,
    AuthMethod
)
from config.constants import SyncStatus
from core.exceptions import APIError, SyncError
from core.logger import get_logger


APPLE_HEALTH_SCOPES = [
    'sleep',
    'step_count',
    'heart_rate',
    'distance_walking_running',
    'active_energy_burned',
    'body_mass',
    'body_fat_percentage',
    'heart_rate_variability'
]


class AppleHealthAPI(BaseHealthAPI):
    PROVIDER_NAME = "apple_health"
    
    def __init__(
        self,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        use_simulation: bool = True
    ):
        config = APIConfig(
            provider_name=self.PROVIDER_NAME,
            auth_method=AuthMethod.OAUTH2,
            base_url="https://applehealthkit.example.com/api/v1",
            scopes=APPLE_HEALTH_SCOPES,
            timeout=30,
            max_retries=3,
            rate_limit_per_minute=100
        )
        
        super().__init__(config, access_token, refresh_token)
        
        self.use_simulation = use_simulation
        self._simulation_seed = hash(datetime.now().date())
    
    def get_name(self) -> str:
        return self.PROVIDER_NAME
    
    def _get_token_url(self) -> Optional[str]:
        return "https://appleid.apple.com/auth/token"
    
    def get_auth_url(self, redirect_uri: str, state: Optional[str] = None) -> str:
        params = {
            'response_type': 'code',
            'client_id': self.config.client_id,
            'redirect_uri': redirect_uri,
            'scope': ' '.join(self.config.scopes),
            'response_mode': 'form_post'
        }
        
        if state:
            params['state'] = state
        
        query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        return f"https://appleid.apple.com/auth/authorize?{query_string}"
    
    def get_sleep_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        if self.use_simulation:
            return self._simulate_sleep_data(start_date, end_date)
        
        try:
            response = self._make_request(
                'GET',
                '/sleep',
                params={
                    'startDate': start_date.isoformat(),
                    'endDate': end_date.isoformat()
                }
            )
            
            return self._parse_sleep_response(response)
        except Exception as e:
            raise SyncError(
                message=f"获取睡眠数据失败: {str(e)}",
                provider=self.PROVIDER_NAME,
                original_error=e
            )
    
    def get_activity_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        if self.use_simulation:
            return self._simulate_activity_data(start_date, end_date)
        
        try:
            response = self._make_request(
                'GET',
                '/activity',
                params={
                    'startDate': start_date.isoformat(),
                    'endDate': end_date.isoformat()
                }
            )
            
            return self._parse_activity_response(response)
        except Exception as e:
            raise SyncError(
                message=f"获取活动数据失败: {str(e)}",
                provider=self.PROVIDER_NAME,
                original_error=e
            )
    
    def get_heart_rate_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        if self.use_simulation:
            return self._simulate_heart_rate_data(start_date, end_date)
        
        try:
            response = self._make_request(
                'GET',
                '/heartRate',
                params={
                    'startDate': start_date.isoformat(),
                    'endDate': end_date.isoformat()
                }
            )
            
            return self._parse_heart_rate_response(response)
        except Exception as e:
            raise SyncError(
                message=f"获取心率数据失败: {str(e)}",
                provider=self.PROVIDER_NAME,
                original_error=e
            )
    
    def get_weight_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        if self.use_simulation:
            return self._simulate_weight_data(start_date, end_date)
        
        try:
            response = self._make_request(
                'GET',
                '/bodyMass',
                params={
                    'startDate': start_date.isoformat(),
                    'endDate': end_date.isoformat()
                }
            )
            
            return self._parse_weight_response(response)
        except Exception as e:
            raise SyncError(
                message=f"获取体重数据失败: {str(e)}",
                provider=self.PROVIDER_NAME,
                original_error=e
            )
    
    def sync_all(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> SyncResult:
        start_date, end_date = self.validate_date_range(start_date, end_date)
        
        result = SyncResult(
            provider=self.PROVIDER_NAME,
            status=SyncStatus.IN_PROGRESS.value,
            started_at=datetime.now()
        )
        
        try:
            self.logger.info(f"Starting Apple Health sync: {start_date} to {end_date}")
            
            sleep_data = self.get_sleep_data(start_date, end_date)
            activity_data = self.get_activity_data(start_date, end_date)
            heart_rate_data = self.get_heart_rate_data(start_date, end_date)
            weight_data = self.get_weight_data(start_date, end_date)
            
            result.records_processed = (
                len(sleep_data) + len(activity_data) +
                len(heart_rate_data) + len(weight_data)
            )
            
            result.metadata = {
                'sleep_count': len(sleep_data),
                'activity_count': len(activity_data),
                'heart_rate_count': len(heart_rate_data),
                'weight_count': len(weight_data),
                'sleep_data': sleep_data,
                'activity_data': activity_data,
                'heart_rate_data': heart_rate_data,
                'weight_data': weight_data
            }
            
            result.status = SyncStatus.COMPLETED.value
            result.completed_at = datetime.now()
            
            self.logger.info(f"Apple Health sync completed: {result.records_processed} records")
            
        except Exception as e:
            result.status = SyncStatus.FAILED.value
            result.error_message = str(e)
            result.completed_at = datetime.now()
            self.logger.log_exception(f"Apple Health sync failed", e)
        
        return result
    
    def _parse_sleep_response(self, response: Dict[str, Any]) -> List[Dict[str, Any]]:
        data = response.get('data', [])
        records = []
        
        for item in data:
            record = {
                'date': item.get('date'),
                'total_minutes': item.get('sleepMinutes'),
                'deep_minutes': item.get('deepSleepMinutes'),
                'rem_minutes': item.get('remSleepMinutes'),
                'light_minutes': item.get('lightSleepMinutes'),
                'awake_minutes': item.get('awakeMinutes'),
                'sleep_efficiency': item.get('sleepEfficiency'),
                'bed_time': item.get('bedTime'),
                'wake_time': item.get('wakeTime'),
                'source': self.PROVIDER_NAME
            }
            records.append(record)
        
        return records
    
    def _parse_activity_response(self, response: Dict[str, Any]) -> List[Dict[str, Any]]:
        data = response.get('data', [])
        records = []
        
        for item in data:
            record = {
                'date': item.get('date'),
                'steps': item.get('stepCount'),
                'active_minutes': item.get('activeMinutes'),
                'calories_burned': item.get('activeEnergyBurned'),
                'distance_km': item.get('distanceWalkingRunning', 0) / 1000,
                'floors_climbed': item.get('flightsClimbed'),
                'source': self.PROVIDER_NAME
            }
            records.append(record)
        
        return records
    
    def _parse_heart_rate_response(self, response: Dict[str, Any]) -> List[Dict[str, Any]]:
        data = response.get('data', [])
        records = []
        
        for item in data:
            record = {
                'date': item.get('date'),
                'resting_hr': item.get('restingHeartRate'),
                'avg_hr': item.get('averageHeartRate'),
                'max_hr': item.get('maxHeartRate'),
                'min_hr': item.get('minHeartRate'),
                'hr_variability': item.get('heartRateVariability'),
                'source': self.PROVIDER_NAME
            }
            records.append(record)
        
        return records
    
    def _parse_weight_response(self, response: Dict[str, Any]) -> List[Dict[str, Any]]:
        data = response.get('data', [])
        records = []
        
        for item in data:
            record = {
                'date': item.get('date'),
                'weight_kg': item.get('bodyMass'),
                'body_fat_percent': item.get('bodyFatPercentage'),
                'bmi': item.get('bodyMassIndex'),
                'muscle_mass_kg': item.get('leanBodyMass'),
                'source': self.PROVIDER_NAME
            }
            records.append(record)
        
        return records
    
    def _simulate_sleep_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        records = []
        current_date = start_date
        
        random.seed(self._simulation_seed + hash(start_date))
        
        while current_date <= end_date:
            avg_sleep_minutes = 420
            variation = random.randint(-60, 90)
            total_minutes = avg_sleep_minutes + variation
            
            deep_ratio = random.uniform(0.15, 0.25)
            rem_ratio = random.uniform(0.20, 0.25)
            light_ratio = random.uniform(0.45, 0.55)
            
            sleep_efficiency = random.uniform(75, 95)
            
            record = {
                'date': current_date.isoformat(),
                'total_minutes': total_minutes,
                'deep_minutes': round(total_minutes * deep_ratio, 1),
                'rem_minutes': round(total_minutes * rem_ratio, 1),
                'light_minutes': round(total_minutes * light_ratio, 1),
                'awake_minutes': round(total_minutes * max(1 - deep_ratio - rem_ratio - light_ratio, 0), 1),
                'sleep_efficiency': round(sleep_efficiency, 1),
                'source': self.PROVIDER_NAME
            }
            records.append(record)
            
            current_date += timedelta(days=1)
        
        return records
    
    def _simulate_activity_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        records = []
        current_date = start_date
        
        random.seed(self._simulation_seed + hash(start_date) + 1)
        
        while current_date <= end_date:
            weekday = current_date.weekday()
            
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
            
            record = {
                'date': current_date.isoformat(),
                'steps': steps,
                'active_minutes': max(0, active_minutes),
                'calories_burned': calories_burned,
                'distance_km': distance_km,
                'floors_climbed': floors_climbed,
                'source': self.PROVIDER_NAME
            }
            records.append(record)
            
            current_date += timedelta(days=1)
        
        return records
    
    def _simulate_heart_rate_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        records = []
        current_date = start_date
        
        random.seed(self._simulation_seed + hash(start_date) + 2)
        
        while current_date <= end_date:
            base_resting = 62
            variation = random.randint(-8, 12)
            resting_hr = max(50, min(85, base_resting + variation))
            
            avg_hr = resting_hr + random.randint(10, 25)
            max_hr = avg_hr + random.randint(20, 50)
            min_hr = max(45, resting_hr - random.randint(2, 8))
            hr_variability = round(random.uniform(25, 60), 1)
            
            record = {
                'date': current_date.isoformat(),
                'resting_hr': resting_hr,
                'avg_hr': avg_hr,
                'max_hr': max_hr,
                'min_hr': min_hr,
                'hr_variability': hr_variability,
                'source': self.PROVIDER_NAME
            }
            records.append(record)
            
            current_date += timedelta(days=1)
        
        return records
    
    def _simulate_weight_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        records = []
        current_date = start_date
        
        random.seed(self._simulation_seed + hash(start_date) + 3)
        
        base_weight = 70.0
        
        while current_date <= end_date:
            if current_date.day % 3 == 0 or current_date == end_date:
                day_variation = (current_date - date(2020, 1, 1)).days * 0.002
                random_variation = random.uniform(-0.8, 0.8)
                
                weight_kg = round(base_weight + day_variation + random_variation, 1)
                body_fat = round(random.uniform(18, 24), 1)
                bmi = round(weight_kg / 1.75 ** 2, 1)
                muscle_mass = round(weight_kg * (1 - body_fat / 100), 1)
                
                record = {
                    'date': current_date.isoformat(),
                    'weight_kg': weight_kg,
                    'body_fat_percent': body_fat,
                    'bmi': bmi,
                    'muscle_mass_kg': muscle_mass,
                    'source': self.PROVIDER_NAME
                }
                records.append(record)
            
            current_date += timedelta(days=1)
        
        return records
