import abc
import time
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum

from config.settings import Settings, get_settings
from config.constants import SyncStatus
from core.exceptions import (
    APIError,
    RateLimitError,
    SyncError,
    ValidationError
)
from core.logger import get_logger, log_api_call

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


class AuthMethod(Enum):
    OAUTH2 = "oauth2"
    API_KEY = "api_key"
    BEARER_TOKEN = "bearer_token"
    CERTIFICATE = "certificate"


@dataclass
class SyncResult:
    provider: str
    status: str
    records_processed: int = 0
    records_added: int = 0
    records_updated: int = 0
    records_failed: int = 0
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'provider': self.provider,
            'status': self.status,
            'records_processed': self.records_processed,
            'records_added': self.records_added,
            'records_updated': self.records_updated,
            'records_failed': self.records_failed,
            'error_message': self.error_message,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'metadata': self.metadata
        }


@dataclass
class APIConfig:
    provider_name: str
    auth_method: AuthMethod
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    api_key: Optional[str] = None
    base_url: str = ""
    scopes: List[str] = None
    timeout: int = 30
    max_retries: int = 3
    retry_delay: int = 1
    rate_limit_per_minute: int = 60
    
    def __post_init__(self):
        if self.scopes is None:
            self.scopes = []


class BaseHealthAPI(abc.ABC):
    def __init__(
        self,
        config: APIConfig,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None
    ):
        self.config = config
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.logger = get_logger()
        self.settings = get_settings()
        
        self._last_request_time = 0
        self._request_count = 0
    
    @abc.abstractmethod
    def get_name(self) -> str:
        pass
    
    @abc.abstractmethod
    def get_sleep_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        pass
    
    @abc.abstractmethod
    def get_activity_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        pass
    
    @abc.abstractmethod
    def get_heart_rate_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        pass
    
    @abc.abstractmethod
    def get_weight_data(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict[str, Any]]:
        pass
    
    @abc.abstractmethod
    def sync_all(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> SyncResult:
        pass
    
    def _apply_rate_limit(self):
        if self.config.rate_limit_per_minute <= 0:
            return
        
        now = time.time()
        time_window = 60
        
        if now - self._last_request_time > time_window:
            self._request_count = 0
        
        if self._request_count >= self.config.rate_limit_per_minute:
            wait_time = time_window - (now - self._last_request_time)
            if wait_time > 0:
                self.logger.warning(f"Rate limit reached, waiting {wait_time:.1f} seconds")
                time.sleep(wait_time)
                self._request_count = 0
        
        self._request_count += 1
        self._last_request_time = time.time()
    
    def _make_request(
        self,
        method: str,
        endpoint: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        retry_count: int = 0
    ) -> Dict[str, Any]:
        if not HAS_REQUESTS:
            raise APIError(
                message="requests 库未安装，无法进行API调用",
                api_name=self.get_name()
            )
        
        url = f"{self.config.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        
        request_headers = headers or {}
        
        if self.access_token:
            if self.config.auth_method == AuthMethod.BEARER_TOKEN:
                request_headers['Authorization'] = f"Bearer {self.access_token}"
            elif self.config.auth_method == AuthMethod.OAUTH2:
                request_headers['Authorization'] = f"Bearer {self.access_token}"
        
        if self.config.api_key:
            if 'x-api-key' not in request_headers:
                request_headers['x-api-key'] = self.config.api_key
        
        self._apply_rate_limit()
        
        try:
            response = requests.request(
                method=method,
                url=url,
                headers=request_headers,
                params=params,
                data=data,
                json=json_data,
                timeout=self.config.timeout
            )
            
            if response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 60))
                raise RateLimitError(
                    message=f"Rate limited by {self.get_name()} API",
                    api_name=self.get_name(),
                    retry_after=retry_after
                )
            
            if response.status_code == 401:
                if self.refresh_token and retry_count < self.config.max_retries:
                    self.logger.info("Access token expired, attempting refresh")
                    if self._refresh_token():
                        return self._make_request(
                            method, endpoint, headers, params, data, json_data,
                            retry_count=retry_count + 1
                        )
                raise APIError(
                    message=f"Authentication failed for {self.get_name()}",
                    api_name=self.get_name(),
                    status_code=response.status_code
                )
            
            if response.status_code >= 400:
                error_detail = response.text[:500] if response.text else "Unknown error"
                raise APIError(
                    message=f"API request failed: {response.status_code}",
                    api_name=self.get_name(),
                    status_code=response.status_code,
                    details={'error': error_detail}
                )
            
            try:
                return response.json()
            except ValueError:
                return {'raw_text': response.text}
        
        except requests.exceptions.Timeout:
            if retry_count < self.config.max_retries:
                self.logger.warning(f"Request timeout, retry {retry_count + 1}/{self.config.max_retries}")
                time.sleep(self.config.retry_delay * (2 ** retry_count))
                return self._make_request(
                    method, endpoint, headers, params, data, json_data,
                    retry_count=retry_count + 1
                )
            raise APIError(
                message=f"Request timeout after {self.config.max_retries} retries",
                api_name=self.get_name()
            )
        
        except requests.exceptions.RequestException as e:
            raise APIError(
                message=f"Request failed: {str(e)}",
                api_name=self.get_name(),
                original_error=e
            )
    
    def _refresh_token(self) -> bool:
        if not self.refresh_token:
            return False
        
        if self.config.auth_method == AuthMethod.OAUTH2:
            self.logger.info(f"Refreshing token for {self.get_name()}")
            token_url = self._get_token_url()
            
            if not token_url:
                return False
            
            try:
                response = requests.post(
                    token_url,
                    data={
                        'grant_type': 'refresh_token',
                        'refresh_token': self.refresh_token,
                        'client_id': self.config.client_id,
                        'client_secret': self.config.client_secret
                    },
                    timeout=self.config.timeout
                )
                
                if response.status_code == 200:
                    token_data = response.json()
                    self.access_token = token_data.get('access_token')
                    if 'refresh_token' in token_data:
                        self.refresh_token = token_data.get('refresh_token')
                    self.logger.info("Token refreshed successfully")
                    return True
            except Exception as e:
                self.logger.warning(f"Token refresh failed: {e}")
        
        return False
    
    def _get_token_url(self) -> Optional[str]:
        return None
    
    def get_auth_url(self, redirect_uri: str, state: Optional[str] = None) -> str:
        raise NotImplementedError(
            f"get_auth_url not implemented for {self.get_name()}"
        )
    
    def exchange_code_for_token(self, code: str, redirect_uri: str) -> Dict[str, Any]:
        raise NotImplementedError(
            f"exchange_code_for_token not implemented for {self.get_name()}"
        )
    
    def is_connected(self) -> bool:
        return self.access_token is not None
    
    def get_default_date_range(self) -> Tuple[date, date]:
        end_date = date.today()
        start_date = end_date - timedelta(days=30)
        return start_date, end_date
    
    def validate_date_range(
        self,
        start_date: Optional[date],
        end_date: Optional[date]
    ) -> Tuple[date, date]:
        if start_date is None or end_date is None:
            return self.get_default_date_range()
        
        if start_date > end_date:
            raise ValidationError(
                message="开始日期不能晚于结束日期",
                field="date_range"
            )
        
        max_range_days = 90
        if (end_date - start_date).days > max_range_days:
            self.logger.warning(f"Date range exceeds {max_range_days} days, may require multiple requests")
        
        return start_date, end_date
