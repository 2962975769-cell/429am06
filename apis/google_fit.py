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
from core.exceptions import SyncError
from core.logger import get_logger


GOOGLE_FIT_SCOPES = [
    'https://www.googleapis.com/auth/fitness.activity.read',
    'https://www.googleapis.com/auth/fitness.blood_pressure.read',
    'https://www.googleapis.com/auth/fitness.body.read',
    'https://www.googleapis.com/auth/fitness.heart_rate.read',
    'https://www.googleapis.com/auth/fitness.location.read',
    'https://www.googleapis.com/auth/fitness.nutrition.read',
    'https://www.googleapis.com/auth/fitness.sleep.read'
]


class GoogleFitAPI(BaseHealthAPI):
    PROVIDER_NAME = "google_fit"
    
    def __init__(
        self,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        use_simulation: bool = True
    ):
        config = APIConfig(
            provider_name=self.PROVIDER_NAME,
            auth_method=AuthMethod.OAUTH2,
            base_url="https://www.googleapis.com/fitness/v1/users/me",
            scopes=GOOGLE_FIT_SCOPES,
            timeout=30,
            max_retries=3,
            rate_limit_per_minute=60
        )
        
        super().__init__(config, access_token, refresh_token)
        
        self.use_simulation = use_simulation
        self._simulation_seed = hash(datetime.now().date()) + 500
    
    def get_name(self) -> str:
        return self.PROVIDER_NAME
    
    def _get_token_url(self) -> Optional[str]:
        return "https://oauth2.googleapis.com/token"
    
    def get_auth_url(self, redirect_uri: str, state: Optional[str] = None) -> str:
        params = {
            'response_type': 'code',
            'client_id': self.config.client_id,
            'redirect_uri': redirect_uri,
            'scope': ' '.join(self.config.scopes),
            'access_type': 'offline',
            'prompt': 'consent'
        }
        
        if state:
            params['state'] = state
        
        query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        return f"https://accounts.google.com/o/oauth2/v2/auth?{query_string}"
    
    def get_sleep_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        if self.use_simulation:
            return self._simulate_sleep_data(start_date, end_date)
        
        try:
            start_time = int(datetime.combine(start_date, datetime.min.time()).timestamp() * 1000000000)
            end_time = int((datetime.combine(end_date + timedelta(days=1), datetime.min.time()) - timedelta(seconds=1)).timestamp() * 1000000000)
            
            response = self._make_request(
                'GET',
                f'/dataSources/derived:com.google.sleep.segment:com.google.android.gms:merge_segments/datasets/{start_time}-{end_time}'
            )
            
            return self._parse_sleep_response(response, start_date, end_date)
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
            start_time = int(datetime.combine(start_date, datetime.min.time()).timestamp() * 1000000000)
            end_time = int((datetime.combine(end_date + timedelta(days=1), datetime.min.time()) - timedelta(seconds=1)).timestamp() * 1000000000)
            
            steps_response = self._make_request(
                'GET',
                f'/dataSources/derived:com.google.step_count.delta:com.google.android.gms:estimated_steps/datasets/{start_time}-{end_time}'
            )
            
            calories_response = self._make_request(
                'GET',
                f'/dataSources/derived:com.google.calories.expended:com.google.android.gms:aggregated/datasets/{start_time}-{end_time}'
            )
            
            return self._parse_activity_response(steps_response, calories_response, start_date, end_date)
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
            start_time = int(datetime.combine(start_date, datetime.min.time()).timestamp() * 1000000000)
            end_time = int((datetime.combine(end_date + timedelta(days=1), datetime.min.time()) - timedelta(seconds=1)).timestamp() * 1000000000)
            
            response = self._make_request(
                'GET',
                f'/dataSources/derived:com.google.heart_rate.bpm:com.google.android.gms:merge_heart_rate_bpm/datasets/{start_time}-{end_time}'
            )
            
            return self._parse_heart_rate_response(response, start_date, end_date)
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
            start_time = int(datetime.combine(start_date, datetime.min.time()).timestamp() * 1000000000)
            end_time = int((datetime.combine(end_date + timedelta(days=1), datetime.min.time()) - timedelta(seconds=1)).timestamp() * 1000000000)
            
            weight_response = self._make_request(
                'GET',
                f'/dataSources/derived:com.google.weight:com.google.android.gms:merge_weight/datasets/{start_time}-{end_time}'
            )
            
            body_fat_response = self._make_request(
                'GET',
                f'/dataSources/derived:com.google.body.fat.percentage:com.google.android.gms:merge_body_fat_percentage/datasets/{start_time}-{end_time}'
            )
            
            return self._parse_weight_response(weight_response, body_fat_response, start_date, end_date)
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
            self.logger.info(f"Starting Google Fit sync: {start_date} to {end_date}")
            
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
            
            self.logger.info(f"Google Fit sync completed: {result.records_processed} records")
            
        except Exception as e:
            result.status = SyncStatus.FAILED.value
            result.error_message = str(e)
            result.completed_at = datetime.now()
            self.logger.log_exception(f"Google Fit sync failed", e)
        
        return result
    
    def _parse_sleep_response(
        self,
        response: Dict[str, Any],
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        points = response.get('point', [])
        daily_sleep = {}
        
        for point in points:
            start_time_ns = int(point.get('startTimeNanos', 0))
            end_time_ns = int(point.get('endTimeNanos', 0))
            
            start_time = datetime.fromtimestamp(start_time_ns / 1e9)
            record_date = start_time.date()
            
            if start_date <= record_date <= end_date:
                duration_minutes = (end_time_ns - start_time_ns) / 1e9 / 60
                
                if record_date not in daily_sleep:
                    daily_sleep[record_date] = {
                        'date': record_date.isoformat(),
                        'total_minutes': 0,
                        'deep_minutes': 0,
                        'rem_minutes': 0,
                        'light_minutes': 0,
                        'source': self.PROVIDER_NAME
                    }
                
                values = point.get('value', [])
                if values:
                    sleep_type = values[0].get('intVal', 4)
                    
                    if sleep_type in [1, 2]:
                        daily_sleep[record_date]['deep_minutes'] += duration_minutes
                    elif sleep_type == 4:
                        daily_sleep[record_date]['rem_minutes'] += duration_minutes
                    elif sleep_type == 3:
                        daily_sleep[record_date]['light_minutes'] += duration_minutes
                    
                    daily_sleep[record_date]['total_minutes'] += duration_minutes
        
        return list(daily_sleep.values())
    
    def _parse_activity_response(
        self,
        steps_response: Dict[str, Any],
        calories_response: Dict[str, Any],
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        daily_data = {}
        
        current_date = start_date
        while current_date <= end_date:
            daily_data[current_date] = {
                'date': current_date.isoformat(),
                'steps': 0,
                'calories_burned': 0,
                'active_minutes': 0,
                'distance_km': 0,
                'source': self.PROVIDER_NAME
            }
            current_date += timedelta(days=1)
        
        for point in steps_response.get('point', []):
            start_time_ns = int(point.get('startTimeNanos', 0))
            start_time = datetime.fromtimestamp(start_time_ns / 1e9)
            record_date = start_time.date()
            
            if record_date in daily_data:
                values = point.get('value', [])
                if values:
                    daily_data[record_date]['steps'] += values[0].get('intVal', 0)
        
        for point in calories_response.get('point', []):
            start_time_ns = int(point.get('startTimeNanos', 0))
            start_time = datetime.fromtimestamp(start_time_ns / 1e9)
            record_date = start_time.date()
            
            if record_date in daily_data:
                values = point.get('value', [])
                if values:
                    daily_data[record_date]['calories_burned'] += values[0].get('fpVal', 0)
        
        for date_key in daily_data:
            steps = daily_data[date_key]['steps']
            daily_data[date_key]['active_minutes'] = round(steps * 0.08, 1)
            daily_data[date_key]['distance_km'] = round(steps * 0.00075, 2)
        
        return list(daily_data.values())
    
    def _parse_heart_rate_response(
        self,
        response: Dict[str, Any],
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        daily_hr = {}
        
        for point in response.get('point', []):
            start_time_ns = int(point.get('startTimeNanos', 0))
            start_time = datetime.fromtimestamp(start_time_ns / 1e9)
            record_date = start_time.date()
            
            if start_date <= record_date <= end_date:
                values = point.get('value', [])
                if values:
                    bpm = values[0].get('fpVal', 0) or values[0].get('intVal', 0)
                    bpm = float(bpm)
                    
                    if record_date not in daily_hr:
                        daily_hr[record_date] = {
                            'date': record_date.isoformat(),
                            'hr_values': [],
                            'source': self.PROVIDER_NAME
                        }
                    
                    daily_hr[record_date]['hr_values'].append(bpm)
        
        records = []
        for record_date, data in daily_hr.items():
            hr_values = data['hr_values']
            if hr_values:
                records.append({
                    'date': data['date'],
                    'avg_hr': round(sum(hr_values) / len(hr_values)),
                    'max_hr': round(max(hr_values)),
                    'min_hr': round(min(hr_values)),
                    'resting_hr': round(min(hr_values) * 0.95),
                    'source': self.PROVIDER_NAME
                })
        
        return records
    
    def _parse_weight_response(
        self,
        weight_response: Dict[str, Any],
        body_fat_response: Dict[str, Any],
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        records = []
        
        weight_points = weight_response.get('point', [])
        body_fat_points = body_fat_response.get('point', [])
        
        weight_map = {}
        for point in weight_points:
            start_time_ns = int(point.get('startTimeNanos', 0))
            start_time = datetime.fromtimestamp(start_time_ns / 1e9)
            record_date = start_time.date()
            
            values = point.get('value', [])
            if values and start_date <= record_date <= end_date:
                weight = values[0].get('fpVal', 0)
                weight_map[record_date] = weight
        
        body_fat_map = {}
        for point in body_fat_points:
            start_time_ns = int(point.get('startTimeNanos', 0))
            start_time = datetime.fromtimestamp(start_time_ns / 1e9)
            record_date = start_time.date()
            
            values = point.get('value', [])
            if values and start_date <= record_date <= end_date:
                body_fat = values[0].get('fpVal', 0)
                body_fat_map[record_date] = body_fat
        
        all_dates = set(weight_map.keys()) | set(body_fat_map.keys())
        
        for record_date in sorted(all_dates):
            record = {
                'date': record_date.isoformat(),
                'source': self.PROVIDER_NAME
            }
            
            if record_date in weight_map:
                record['weight_kg'] = round(weight_map[record_date], 1)
            
            if record_date in body_fat_map:
                record['body_fat_percent'] = round(body_fat_map[record_date], 1)
            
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
            avg_sleep_minutes = 410
            variation = random.randint(-50, 80)
            total_minutes = avg_sleep_minutes + variation
            
            deep_ratio = random.uniform(0.18, 0.28)
            rem_ratio = random.uniform(0.18, 0.23)
            light_ratio = random.uniform(0.40, 0.50)
            
            record = {
                'date': current_date.isoformat(),
                'total_minutes': total_minutes,
                'deep_minutes': round(total_minutes * deep_ratio, 1),
                'rem_minutes': round(total_minutes * rem_ratio, 1),
                'light_minutes': round(total_minutes * light_ratio, 1),
                'awake_minutes': round(total_minutes * max(1 - deep_ratio - rem_ratio - light_ratio, 0), 1),
                'sleep_efficiency': round(random.uniform(78, 94), 1),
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
                base_steps = 5500
                variation = random.randint(-1500, 3500)
            else:
                base_steps = 7500
                variation = random.randint(-2500, 6000)
            
            steps = max(0, base_steps + variation)
            active_minutes = round(steps * 0.075 + random.randint(-8, 18), 1)
            calories_burned = round(1850 + steps * 0.14 + random.randint(-80, 180), 1)
            distance_km = round(steps * 0.00072, 2)
            floors_climbed = random.randint(4, 18) if steps > 3500 else random.randint(0, 4)
            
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
            base_resting = 64
            variation = random.randint(-7, 14)
            resting_hr = max(52, min(82, base_resting + variation))
            
            avg_hr = resting_hr + random.randint(8, 22)
            max_hr = avg_hr + random.randint(18, 45)
            min_hr = max(48, resting_hr - random.randint(2, 7))
            hr_variability = round(random.uniform(22, 58), 1)
            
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
        
        base_weight = 71.5
        
        while current_date <= end_date:
            if current_date.day % 3 == 0 or current_date == end_date:
                day_variation = (current_date - date(2020, 1, 1)).days * 0.0015
                random_variation = random.uniform(-0.7, 0.7)
                
                weight_kg = round(base_weight + day_variation + random_variation, 1)
                body_fat = round(random.uniform(19, 25), 1)
                bmi = round(weight_kg / 1.74 ** 2, 1)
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
