from typing import Optional, Any, Dict


class HealthDashboardError(Exception):
    message: str
    code: str
    details: Optional[Dict[str, Any]]
    
    def __init__(
        self,
        message: str,
        code: str = "UNKNOWN_ERROR",
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(self.message)
    
    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


class ValidationError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        value: Optional[Any] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if field:
            full_details["field"] = field
        if value is not None:
            full_details["value"] = value
        
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details=full_details
        )


class DatabaseError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        operation: Optional[str] = None,
        original_error: Optional[Exception] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if operation:
            full_details["operation"] = operation
        if original_error:
            full_details["original_error"] = str(original_error)
        
        super().__init__(
            message=message,
            code="DATABASE_ERROR",
            details=full_details
        )


class AuthenticationError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        user_id: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if user_id:
            full_details["user_id"] = user_id
        
        super().__init__(
            message=message,
            code="AUTHENTICATION_ERROR",
            details=full_details
        )


class AuthorizationError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        required_role: Optional[str] = None,
        user_role: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if required_role:
            full_details["required_role"] = required_role
        if user_role:
            full_details["user_role"] = user_role
        
        super().__init__(
            message=message,
            code="AUTHORIZATION_ERROR",
            details=full_details
        )


class APIError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        api_name: Optional[str] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Exception] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if api_name:
            full_details["api_name"] = api_name
        if status_code:
            full_details["status_code"] = status_code
        if original_error:
            full_details["original_error"] = str(original_error)
        
        super().__init__(
            message=message,
            code="API_ERROR",
            details=full_details
        )


class SyncError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        source: Optional[str] = None,
        sync_id: Optional[str] = None,
        original_error: Optional[Exception] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if source:
            full_details["source"] = source
        if sync_id:
            full_details["sync_id"] = sync_id
        if original_error:
            full_details["original_error"] = str(original_error)
        
        super().__init__(
            message=message,
            code="SYNC_ERROR",
            details=full_details
        )


class PredictionError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        model_name: Optional[str] = None,
        original_error: Optional[Exception] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if model_name:
            full_details["model_name"] = model_name
        if original_error:
            full_details["original_error"] = str(original_error)
        
        super().__init__(
            message=message,
            code="PREDICTION_ERROR",
            details=full_details
        )


class DataNotFoundError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        data_type: Optional[str] = None,
        identifier: Optional[Any] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if data_type:
            full_details["data_type"] = data_type
        if identifier is not None:
            full_details["identifier"] = identifier
        
        super().__init__(
            message=message,
            code="DATA_NOT_FOUND",
            details=full_details
        )


class ConflictError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        conflict_type: Optional[str] = None,
        existing_record: Optional[Any] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if conflict_type:
            full_details["conflict_type"] = conflict_type
        
        super().__init__(
            message=message,
            code="CONFLICT_ERROR",
            details=full_details
        )


class RateLimitError(HealthDashboardError):
    def __init__(
        self,
        message: str,
        api_name: Optional[str] = None,
        retry_after: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        full_details = details or {}
        if api_name:
            full_details["api_name"] = api_name
        if retry_after:
            full_details["retry_after"] = retry_after
        
        super().__init__(
            message=message,
            code="RATE_LIMIT_ERROR",
            details=full_details
        )
