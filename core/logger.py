import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from functools import wraps
import traceback

from config.settings import Settings, get_settings


class HealthLogger:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._logger: Optional[logging.Logger] = None
    
    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger("health_dashboard")
        logger.setLevel(getattr(logging, self.settings.log_level.upper(), logging.INFO))
        logger.handlers.clear()
        
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
        
        if self.settings.log_file:
            log_path = Path(self.settings.log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            
            file_handler = logging.FileHandler(log_path, encoding="utf-8")
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        
        return logger
    
    @property
    def logger(self) -> logging.Logger:
        if self._logger is None:
            self._logger = self._setup_logger()
        return self._logger
    
    def debug(self, message: str, extra: Optional[Dict[str, Any]] = None):
        self.logger.debug(self._format_message(message, extra))
    
    def info(self, message: str, extra: Optional[Dict[str, Any]] = None):
        self.logger.info(self._format_message(message, extra))
    
    def warning(self, message: str, extra: Optional[Dict[str, Any]] = None):
        self.logger.warning(self._format_message(message, extra))
    
    def error(self, message: str, extra: Optional[Dict[str, Any]] = None, exc_info: bool = False):
        self.logger.error(self._format_message(message, extra), exc_info=exc_info)
    
    def critical(self, message: str, extra: Optional[Dict[str, Any]] = None, exc_info: bool = False):
        self.logger.critical(self._format_message(message, extra), exc_info=exc_info)
    
    def _format_message(self, message: str, extra: Optional[Dict[str, Any]] = None) -> str:
        if extra:
            extra_str = " | ".join(f"{k}={v}" for k, v in extra.items())
            return f"{message} | {extra_str}"
        return message
    
    def log_exception(self, message: str, exception: Exception, extra: Optional[Dict[str, Any]] = None):
        exception_info = {
            "exception_type": type(exception).__name__,
            "exception_message": str(exception),
            "traceback": traceback.format_exc()
        }
        full_extra = {**(extra or {}), **exception_info}
        self.error(message, full_extra, exc_info=True)


_logger_instance: Optional[HealthLogger] = None


def setup_logger(settings: Optional[Settings] = None) -> HealthLogger:
    global _logger_instance
    if _logger_instance is None:
        _logger_instance = HealthLogger(settings or get_settings())
    return _logger_instance


def get_logger() -> HealthLogger:
    return setup_logger()


def log_operation(logger: Optional[HealthLogger] = None, level: str = "info"):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            _logger = logger or get_logger()
            log_method = getattr(_logger, level, _logger.info)
            
            log_method(
                f"Starting operation: {func.__name__}",
                {"module": func.__module__}
            )
            
            try:
                result = func(*args, **kwargs)
                log_method(
                    f"Completed operation: {func.__name__}",
                    {"module": func.__module__, "success": True}
                )
                return result
            except Exception as e:
                _logger.log_exception(
                    f"Operation failed: {func.__name__}",
                    e,
                    {"module": func.__module__}
                )
                raise
        
        return wrapper
    return decorator


def log_database_operation(operation: str):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger()
            logger.debug(
                f"Database operation: {operation}",
                {"operation": operation}
            )
            
            try:
                result = func(*args, **kwargs)
                logger.debug(
                    f"Database operation completed: {operation}",
                    {"operation": operation, "success": True}
                )
                return result
            except Exception as e:
                logger.log_exception(
                    f"Database operation failed: {operation}",
                    e,
                    {"operation": operation}
                )
                raise
        
        return wrapper
    return decorator


def log_api_call(api_name: str):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger()
            logger.info(
                f"API call started: {api_name}",
                {"api_name": api_name}
            )
            
            try:
                result = func(*args, **kwargs)
                logger.info(
                    f"API call completed: {api_name}",
                    {"api_name": api_name, "success": True}
                )
                return result
            except Exception as e:
                logger.log_exception(
                    f"API call failed: {api_name}",
                    e,
                    {"api_name": api_name}
                )
                raise
        
        return wrapper
    return decorator
