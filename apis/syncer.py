from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed

from apis.base import SyncResult, BaseHealthAPI
from apis.apple_health import AppleHealthAPI
from apis.google_fit import GoogleFitAPI
from auth.models import ApiCredential, SyncLog
from auth.service import UserService
from data.database import DatabaseManager, get_db_manager
from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, WeightRecord
)
from config.constants import SyncStatus
from core.exceptions import SyncError, APIError
from core.logger import get_logger
from core.validators import (
    validate_sleep_record,
    validate_activity_record,
    validate_heart_rate_record,
    validate_weight_record
)


@dataclass
class SyncProgress:
    total_records: int = 0
    processed_records: int = 0
    failed_records: int = 0
    errors: List[str] = field(default_factory=list)
    current_provider: Optional[str] = None


class DataSyncer:
    def __init__(
        self,
        user_id: int,
        db_manager: Optional[DatabaseManager] = None
    ):
        self.user_id = user_id
        self.db_manager = db_manager or get_db_manager()
        self.logger = get_logger()
        self.progress = SyncProgress()
    
    def get_available_providers(self) -> List[str]:
        return [AppleHealthAPI.PROVIDER_NAME, GoogleFitAPI.PROVIDER_NAME]
    
    def get_connected_providers(self) -> List[str]:
        connected = []
        
        for provider in self.get_available_providers():
            cred = self.db_manager.get_api_credential(self.user_id, provider)
            if cred and cred.is_active:
                connected.append(provider)
        
        return connected
    
    def sync_provider(
        self,
        provider: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        use_simulation: bool = True
    ) -> SyncResult:
        self.progress.current_provider = provider
        self.logger.info(f"Starting sync for provider: {provider}")
        
        sync_log = SyncLog(
            user_id=self.user_id,
            provider=provider,
            sync_type="manual",
            status=SyncStatus.IN_PROGRESS.value,
            started_at=datetime.now()
        )
        
        try:
            if start_date is None:
                start_date = date.today() - timedelta(days=30)
            if end_date is None:
                end_date = date.today()
            
            api_instance = self._create_api_instance(provider, use_simulation)
            
            result = api_instance.sync_all(start_date, end_date)
            
            if result.status == SyncStatus.COMPLETED.value:
                records_added, records_updated, records_failed = self._save_sync_data(
                    result.metadata,
                    provider
                )
                
                result.records_added = records_added
                result.records_updated = records_updated
                result.records_failed = records_failed
                
                sync_log.records_processed = result.records_processed
                sync_log.records_added = records_added
                sync_log.records_updated = records_updated
                sync_log.records_failed = records_failed
                sync_log.status = SyncStatus.COMPLETED.value
                sync_log.completed_at = datetime.now()
                
                self.progress.processed_records += result.records_processed
                self.progress.failed_records += records_failed
                
                self.logger.info(
                    f"Sync completed for {provider}: "
                    f"added={records_added}, updated={records_updated}, failed={records_failed}"
                )
            else:
                sync_log.status = SyncStatus.FAILED.value
                sync_log.error_message = result.error_message
                sync_log.completed_at = datetime.now()
                
                self.progress.failed_records += result.records_failed
                self.progress.errors.append(f"{provider}: {result.error_message}")
        
        except Exception as e:
            self.logger.log_exception(f"Sync failed for {provider}", e)
            
            sync_log.status = SyncStatus.FAILED.value
            sync_log.error_message = str(e)
            sync_log.completed_at = datetime.now()
            
            result = SyncResult(
                provider=provider,
                status=SyncStatus.FAILED.value,
                error_message=str(e)
            )
        
        return result
    
    def sync_all(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        use_simulation: bool = True,
        parallel: bool = False
    ) -> Dict[str, SyncResult]:
        providers = self.get_connected_providers()
        
        if not providers:
            self.logger.info("No connected providers to sync")
            return {}
        
        self.logger.info(f"Starting sync for {len(providers)} providers: {providers}")
        
        results = {}
        
        if parallel:
            with ThreadPoolExecutor(max_workers=2) as executor:
                future_to_provider = {
                    executor.submit(
                        self.sync_provider,
                        provider,
                        start_date,
                        end_date,
                        use_simulation
                    ): provider
                    for provider in providers
                }
                
                for future in as_completed(future_to_provider):
                    provider = future_to_provider[future]
                    try:
                        results[provider] = future.result()
                    except Exception as e:
                        self.logger.error(f"Sync error for {provider}: {e}")
                        results[provider] = SyncResult(
                            provider=provider,
                            status=SyncStatus.FAILED.value,
                            error_message=str(e)
                        )
        else:
            for provider in providers:
                results[provider] = self.sync_provider(
                    provider,
                    start_date,
                    end_date,
                    use_simulation
                )
        
        return results
    
    def _create_api_instance(
        self,
        provider: str,
        use_simulation: bool
    ) -> BaseHealthAPI:
        credential = self.db_manager.get_api_credential(self.user_id, provider)
        
        access_token = credential.access_token if credential else None
        refresh_token = credential.refresh_token if credential else None
        
        if provider == AppleHealthAPI.PROVIDER_NAME:
            return AppleHealthAPI(
                access_token=access_token,
                refresh_token=refresh_token,
                use_simulation=use_simulation
            )
        elif provider == GoogleFitAPI.PROVIDER_NAME:
            return GoogleFitAPI(
                access_token=access_token,
                refresh_token=refresh_token,
                use_simulation=use_simulation
            )
        else:
            raise SyncError(
                message=f"Unknown provider: {provider}",
                provider=provider
            )
    
    def _save_sync_data(
        self,
        metadata: Optional[Dict[str, Any]],
        provider: str
    ) -> tuple:
        if not metadata:
            return 0, 0, 0
        
        added = 0
        updated = 0
        failed = 0
        
        sleep_data = metadata.get('sleep_data', [])
        for item in sleep_data:
            try:
                result = self._save_sleep_record(item, provider)
                if result == 'added':
                    added += 1
                else:
                    updated += 1
            except Exception as e:
                self.logger.warning(f"Failed to save sleep record: {e}")
                failed += 1
        
        activity_data = metadata.get('activity_data', [])
        for item in activity_data:
            try:
                result = self._save_activity_record(item, provider)
                if result == 'added':
                    added += 1
                else:
                    updated += 1
            except Exception as e:
                self.logger.warning(f"Failed to save activity record: {e}")
                failed += 1
        
        heart_rate_data = metadata.get('heart_rate_data', [])
        for item in heart_rate_data:
            try:
                result = self._save_heart_rate_record(item, provider)
                if result == 'added':
                    added += 1
                else:
                    updated += 1
            except Exception as e:
                self.logger.warning(f"Failed to save heart rate record: {e}")
                failed += 1
        
        weight_data = metadata.get('weight_data', [])
        for item in weight_data:
            try:
                result = self._save_weight_record(item, provider)
                if result == 'added':
                    added += 1
                else:
                    updated += 1
            except Exception as e:
                self.logger.warning(f"Failed to save weight record: {e}")
                failed += 1
        
        return added, updated, failed
    
    def _save_sleep_record(self, item: Dict[str, Any], source: str) -> str:
        record_date = self._parse_date(item.get('date'))
        
        existing = self.db_manager.get_sleep_records(
            start_date=record_date,
            end_date=record_date,
            user_id=self.user_id
        )
        
        record = SleepRecord(
            record_date=record_date,
            total_minutes=item.get('total_minutes'),
            deep_minutes=item.get('deep_minutes'),
            rem_minutes=item.get('rem_minutes'),
            light_minutes=item.get('light_minutes'),
            awake_minutes=item.get('awake_minutes'),
            sleep_efficiency=item.get('sleep_efficiency'),
            source=source
        )
        
        validate_sleep_record(record, raise_error=True)
        
        self.db_manager.save_sleep_record(record, user_id=self.user_id)
        
        return 'updated' if existing else 'added'
    
    def _save_activity_record(self, item: Dict[str, Any], source: str) -> str:
        record_date = self._parse_date(item.get('date'))
        
        existing = self.db_manager.get_activity_records(
            start_date=record_date,
            end_date=record_date,
            user_id=self.user_id
        )
        
        record = ActivityRecord(
            record_date=record_date,
            steps=item.get('steps'),
            active_minutes=item.get('active_minutes'),
            calories_burned=item.get('calories_burned'),
            distance_km=item.get('distance_km'),
            floors_climbed=item.get('floors_climbed'),
            source=source
        )
        
        validate_activity_record(record, raise_error=True)
        
        self.db_manager.save_activity_record(record, user_id=self.user_id)
        
        return 'updated' if existing else 'added'
    
    def _save_heart_rate_record(self, item: Dict[str, Any], source: str) -> str:
        record_date = self._parse_date(item.get('date'))
        
        existing = self.db_manager.get_heart_rate_records(
            start_date=record_date,
            end_date=record_date,
            user_id=self.user_id
        )
        
        record = HeartRateRecord(
            record_date=record_date,
            resting_hr=item.get('resting_hr'),
            avg_hr=item.get('avg_hr'),
            max_hr=item.get('max_hr'),
            min_hr=item.get('min_hr'),
            hr_variability=item.get('hr_variability'),
            source=source
        )
        
        validate_heart_rate_record(record, raise_error=True)
        
        self.db_manager.save_heart_rate_record(record, user_id=self.user_id)
        
        return 'updated' if existing else 'added'
    
    def _save_weight_record(self, item: Dict[str, Any], source: str) -> str:
        record_date = self._parse_date(item.get('date'))
        
        existing = self.db_manager.get_weight_records(
            start_date=record_date,
            end_date=record_date,
            user_id=self.user_id
        )
        
        record = WeightRecord(
            record_date=record_date,
            weight_kg=item.get('weight_kg'),
            body_fat_percent=item.get('body_fat_percent'),
            bmi=item.get('bmi'),
            muscle_mass_kg=item.get('muscle_mass_kg'),
            source=source
        )
        
        validate_weight_record(record, raise_error=True)
        
        self.db_manager.save_weight_record(record, user_id=self.user_id)
        
        return 'updated' if existing else 'added'
    
    def _parse_date(self, date_value) -> date:
        if isinstance(date_value, date):
            return date_value
        if isinstance(date_value, datetime):
            return date_value.date()
        if isinstance(date_value, str):
            try:
                return date.fromisoformat(date_value.split('T')[0])
            except ValueError:
                return date.today()
        return date.today()
    
    def get_sync_history(self, limit: int = 20) -> List[SyncLog]:
        return []


def sync_all_sources(
    user_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    use_simulation: bool = True
) -> Dict[str, SyncResult]:
    syncer = DataSyncer(user_id)
    return syncer.sync_all(
        start_date=start_date,
        end_date=end_date,
        use_simulation=use_simulation
    )
