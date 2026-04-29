from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from contextlib import contextmanager
import re

from auth.crypto import (
    hash_password,
    verify_password,
    generate_token,
    decode_token
)
from auth.models import User, UserToken, ApiCredential, UserProfile
from config.constants import UserRole
from core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ValidationError,
    ConflictError,
    DataNotFoundError
)
from core.logger import get_logger
from core.validators import DataValidator


class UserService:
    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.logger = get_logger()
        self.validator = DataValidator()
    
    def register_user(
        self,
        username: str,
        email: str,
        password: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None
    ) -> User:
        self.logger.info(f"Attempting to register user: {username}")
        
        if not username or len(username.strip()) < 3:
            raise ValidationError(
                message="用户名至少需要3个字符",
                field="username"
            )
        
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            raise ValidationError(
                message="用户名只能包含字母、数字和下划线",
                field="username"
            )
        
        if not email or '@' not in email:
            raise ValidationError(
                message="请输入有效的邮箱地址",
                field="email"
            )
        
        existing_user = self.db_manager.get_user_by_username(username)
        if existing_user:
            raise ConflictError(
                message=f"用户名 '{username}' 已存在",
                conflict_type="username"
            )
        
        existing_email = self.db_manager.get_user_by_email(email)
        if existing_email:
            raise ConflictError(
                message=f"邮箱 '{email}' 已被注册",
                conflict_type="email"
            )
        
        password_hash = hash_password(password)
        
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            first_name=first_name,
            last_name=last_name,
            role=UserRole.USER.value,
            is_active=True,
            is_verified=False,
            preferences={
                "notifications": True,
                "weekly_report": True,
                "language": "zh-CN"
            }
        )
        
        user_id = self.db_manager.create_user(user)
        user.id = user_id
        
        profile = UserProfile(
            user_id=user_id,
            activity_level="moderate"
        )
        self.db_manager.create_user_profile(profile)
        
        self.logger.info(f"User registered successfully: {username} (ID: {user_id})")
        
        return user
    
    def authenticate_user(self, username: str, password: str) -> Dict[str, Any]:
        self.logger.info(f"Authentication attempt for user: {username}")
        
        user = self.db_manager.get_user_by_username(username)
        
        if not user:
            user = self.db_manager.get_user_by_email(username)
        
        if not user:
            raise AuthenticationError(
                message="用户名或密码错误",
                details={"username": username}
            )
        
        if not user.is_active:
            raise AuthenticationError(
                message="账户已被禁用",
                user_id=user.id
            )
        
        if not verify_password(password, user.password_hash):
            raise AuthenticationError(
                message="用户名或密码错误",
                user_id=user.id
            )
        
        self.db_manager.update_user_login_time(user.id)
        
        access_token = generate_token(
            user_id=user.id,
            username=user.username,
            role=user.role
        )
        
        refresh_token = generate_token(
            user_id=user.id,
            username=user.username,
            role=user.role,
            expires_delta=timedelta(days=7)
        )
        
        user_token = UserToken(
            user_id=user.id,
            token_type="access",
            token=access_token,
            expires_at=datetime.utcnow() + timedelta(hours=24 * 7)
        )
        self.db_manager.create_user_token(user_token)
        
        self.logger.info(f"User authenticated successfully: {username} (ID: {user.id})")
        
        return {
            "user": user.to_dict(include_sensitive=False),
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer"
        }
    
    def get_user_by_token(self, token: str) -> Optional[User]:
        payload = decode_token(token)
        
        if not payload:
            return None
        
        user_id_str = payload.get("sub")
        if not user_id_str:
            return None
        
        try:
            user_id = int(user_id_str)
        except ValueError:
            return None
        
        stored_token = self.db_manager.get_user_token_by_token(token)
        if not stored_token or not stored_token.is_valid:
            return None
        
        user = self.db_manager.get_user_by_id(user_id)
        
        if not user or not user.is_active:
            return None
        
        return user
    
    def change_password(
        self,
        user_id: int,
        old_password: str,
        new_password: str
    ) -> bool:
        user = self.db_manager.get_user_by_id(user_id)
        
        if not user:
            raise DataNotFoundError(
                message="用户不存在",
                data_type="user",
                identifier=user_id
            )
        
        if not verify_password(old_password, user.password_hash):
            raise AuthenticationError(
                message="原密码错误",
                user_id=user_id
            )
        
        if len(new_password) < 8:
            raise ValidationError(
                message="新密码长度至少为8个字符",
                field="new_password"
            )
        
        new_password_hash = hash_password(new_password)
        
        user.password_hash = new_password_hash
        self.db_manager.update_user(user)
        
        self.db_manager.revoke_all_user_tokens(user_id)
        
        self.logger.info(f"Password changed for user ID: {user_id}")
        
        return True
    
    def update_user_profile(
        self,
        user_id: int,
        **kwargs
    ) -> User:
        user = self.db_manager.get_user_by_id(user_id)
        
        if not user:
            raise DataNotFoundError(
                message="用户不存在",
                data_type="user",
                identifier=user_id
            )
        
        allowed_fields = [
            "first_name", "last_name", "email", "preferences"
        ]
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                if key == "email" and value != user.email:
                    existing = self.db_manager.get_user_by_email(value)
                    if existing and existing.id != user_id:
                        raise ConflictError(
                            message=f"邮箱 '{value}' 已被使用",
                            conflict_type="email"
                        )
                
                setattr(user, key, value)
        
        self.db_manager.update_user(user)
        
        self.logger.info(f"User profile updated: ID {user_id}")
        
        return user
    
    def update_health_profile(
        self,
        user_id: int,
        **kwargs
    ) -> UserProfile:
        profile = self.db_manager.get_user_profile(user_id)
        
        if not profile:
            profile = UserProfile(user_id=user_id)
        
        allowed_fields = [
            "date_of_birth", "gender", "height_cm",
            "target_weight_kg", "target_sleep_hours", "target_steps",
            "medical_conditions", "allergies", "medications",
            "activity_level", "notes"
        ]
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                if key == "height_cm" and value is not None:
                    if value < 50 or value > 250:
                        raise ValidationError(
                            message="身高范围应该在50-250厘米之间",
                            field="height_cm",
                            value=value
                        )
                
                setattr(profile, key, value)
        
        if profile.id:
            self.db_manager.update_user_profile(profile)
        else:
            profile_id = self.db_manager.create_user_profile(profile)
            profile.id = profile_id
        
        self.logger.info(f"Health profile updated for user ID: {user_id}")
        
        return profile
    
    def save_api_credential(
        self,
        user_id: int,
        provider: str,
        access_token: str,
        refresh_token: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        scope: Optional[str] = None
    ) -> ApiCredential:
        credential = ApiCredential(
            user_id=user_id,
            provider=provider,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            scope=scope,
            is_active=True
        )
        
        existing = self.db_manager.get_api_credential(user_id, provider)
        if existing:
            existing.access_token = access_token
            existing.refresh_token = refresh_token
            existing.expires_at = expires_at
            existing.scope = scope
            existing.is_active = True
            self.db_manager.update_api_credential(existing)
            credential = existing
        else:
            cred_id = self.db_manager.create_api_credential(credential)
            credential.id = cred_id
        
        self.logger.info(f"API credential saved: {provider} for user ID: {user_id}")
        
        return credential
    
    def get_api_credential(self, user_id: int, provider: str) -> Optional[ApiCredential]:
        return self.db_manager.get_api_credential(user_id, provider)
    
    def revoke_api_credential(self, user_id: int, provider: str) -> bool:
        credential = self.db_manager.get_api_credential(user_id, provider)
        if credential:
            credential.is_active = False
            self.db_manager.update_api_credential(credential)
            self.logger.info(f"API credential revoked: {provider} for user ID: {user_id}")
            return True
        return False
    
    def check_permission(
        self,
        user_id: int,
        required_role: str
    ) -> bool:
        user = self.db_manager.get_user_by_id(user_id)
        
        if not user:
            return False
        
        if not user.is_active:
            return False
        
        if user.role == UserRole.ADMIN.value:
            return True
        
        return user.role == required_role
    
    def get_all_users(self, limit: int = 100, offset: int = 0) -> List[User]:
        return self.db_manager.get_all_users(limit, offset)
    
    def deactivate_user(self, admin_user_id: int, target_user_id: int) -> bool:
        if not self.check_permission(admin_user_id, UserRole.ADMIN.value):
            raise AuthorizationError(
                message="需要管理员权限",
                required_role=UserRole.ADMIN.value
            )
        
        user = self.db_manager.get_user_by_id(target_user_id)
        if not user:
            raise DataNotFoundError(
                message="目标用户不存在",
                data_type="user",
                identifier=target_user_id
            )
        
        user.is_active = False
        self.db_manager.update_user(user)
        
        self.db_manager.revoke_all_user_tokens(target_user_id)
        
        self.logger.info(f"User deactivated: ID {target_user_id} by admin ID {admin_user_id}")
        
        return True
    
    def logout(self, token: str) -> bool:
        stored_token = self.db_manager.get_user_token_by_token(token)
        if stored_token:
            stored_token.is_valid = False
            stored_token.revoked_at = datetime.utcnow()
            self.db_manager.update_user_token(stored_token)
            self.logger.info("User logged out, token revoked")
            return True
        return False


_current_user: Optional[User] = None


def set_current_user(user: User) -> None:
    global _current_user
    _current_user = user


def get_current_user() -> Optional[User]:
    return _current_user


def require_role(required_role: str):
    def decorator(func):
        def wrapper(*args, **kwargs):
            user = get_current_user()
            
            if not user:
                raise AuthenticationError(message="用户未登录")
            
            if user.role != UserRole.ADMIN.value and user.role != required_role:
                raise AuthorizationError(
                    message=f"需要 {required_role} 权限",
                    required_role=required_role,
                    user_role=user.role
                )
            
            return func(*args, **kwargs)
        
        return wrapper
    
    return decorator
