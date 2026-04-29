from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional, Dict, Any, List
from enum import Enum

from config.constants import UserRole


@dataclass
class User:
    id: Optional[int] = None
    username: str = ""
    email: str = ""
    password_hash: str = ""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: str = UserRole.USER.value
    is_active: bool = True
    is_verified: bool = False
    last_login_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: Optional[Dict[str, Any]] = None
    preferences: Optional[Dict[str, Any]] = None
    
    def get_full_name(self) -> str:
        parts = []
        if self.first_name:
            parts.append(self.first_name)
        if self.last_name:
            parts.append(self.last_name)
        if parts:
            return " ".join(parts)
        return self.username
    
    def has_role(self, required_role: str) -> bool:
        if self.role == UserRole.ADMIN.value:
            return True
        return self.role == required_role
    
    def to_dict(self, include_sensitive: bool = False) -> Dict[str, Any]:
        data = {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "role": self.role,
            "is_active": self.is_active,
            "is_verified": self.is_verified,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "preferences": self.preferences
        }
        if include_sensitive:
            data["password_hash"] = self.password_hash
            data["metadata"] = self.metadata
        return data


@dataclass
class UserToken:
    id: Optional[int] = None
    user_id: int = 0
    token_type: str = "access"
    token: str = ""
    is_valid: bool = True
    expires_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)
    revoked_at: Optional[datetime] = None
    device_info: Optional[Dict[str, Any]] = None


@dataclass
class ApiCredential:
    id: Optional[int] = None
    user_id: int = 0
    provider: str = ""
    access_token: str = ""
    refresh_token: Optional[str] = None
    token_type: str = "Bearer"
    scope: Optional[str] = None
    expires_at: Optional[datetime] = None
    is_active: bool = True
    last_sync_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: Optional[Dict[str, Any]] = None
    
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now() > self.expires_at


@dataclass
class SyncLog:
    id: Optional[int] = None
    user_id: int = 0
    provider: str = ""
    sync_type: str = ""
    status: str = "pending"
    records_processed: int = 0
    records_added: int = 0
    records_updated: int = 0
    records_failed: int = 0
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class UserProfile:
    id: Optional[int] = None
    user_id: int = 0
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    height_cm: Optional[float] = None
    target_weight_kg: Optional[float] = None
    target_sleep_hours: Optional[float] = None
    target_steps: Optional[int] = None
    medical_conditions: Optional[List[str]] = None
    allergies: Optional[List[str]] = None
    medications: Optional[List[str]] = None
    activity_level: str = "moderate"
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    notes: Optional[str] = None
    
    def get_age(self) -> Optional[int]:
        if self.date_of_birth is None:
            return None
        today = date.today()
        age = today.year - self.date_of_birth.year
        if (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day):
            age -= 1
        return age
    
    def calculate_bmi(self, weight_kg: float) -> Optional[float]:
        if self.height_cm is None or self.height_cm <= 0:
            return None
        height_m = self.height_cm / 100
        return round(weight_kg / (height_m * height_m), 1)
