import os
import json
from datetime import date, datetime, timedelta
from typing import Optional, List, TypeVar, Type, Dict, Any
from contextlib import contextmanager
import functools

from sqlalchemy import (
    create_engine, Column, Integer, Float, String, Date, DateTime, 
    Text, ForeignKey, Boolean, Index, UniqueConstraint
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from sqlalchemy.exc import SQLAlchemyError, IntegrityError, OperationalError

from config.settings import Settings, get_settings
from auth.models import (
    User, UserToken, ApiCredential, SyncLog, UserProfile
)
from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, 
    WeightRecord, HealthInsight, WeeklyReport
)
from core.exceptions import (
    DatabaseError,
    ValidationError,
    DataNotFoundError,
    ConflictError
)
from core.logger import get_logger, log_database_operation
from core.validators import (
    validate_sleep_record,
    validate_activity_record,
    validate_heart_rate_record,
    validate_weight_record,
    validate_date_range
)

Base = declarative_base()
T = TypeVar('T')


class UserTable(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    role = Column(String(50), default="user", nullable=False)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    metadata_json = Column(Text, nullable=True)
    preferences_json = Column(Text, nullable=True)
    
    __table_args__ = (
        Index('ix_users_username_is_active', 'username', 'is_active'),
        Index('ix_users_email_is_active', 'email', 'is_active'),
    )


class UserTokenTable(Base):
    __tablename__ = "user_tokens"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_type = Column(String(50), default="access")
    token = Column(Text, unique=True, nullable=False)
    is_valid = Column(Boolean, default=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    revoked_at = Column(DateTime, nullable=True)
    device_info_json = Column(Text, nullable=True)
    
    user = relationship("UserTable", backref="tokens")


class ApiCredentialTable(Base):
    __tablename__ = "api_credentials"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = Column(String(100), nullable=False)
    access_token = Column(Text, nullable=False)
    refresh_token = Column(Text, nullable=True)
    token_type = Column(String(50), default="Bearer")
    scope = Column(Text, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    last_sync_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    metadata_json = Column(Text, nullable=True)
    
    __table_args__ = (
        UniqueConstraint('user_id', 'provider', name='uq_user_provider'),
    )
    
    user = relationship("UserTable", backref="api_credentials")


class UserProfileTable(Base):
    __tablename__ = "user_profiles"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True, index=True)
    date_of_birth = Column(Date, nullable=True)
    gender = Column(String(20), nullable=True)
    height_cm = Column(Float, nullable=True)
    target_weight_kg = Column(Float, nullable=True)
    target_sleep_hours = Column(Float, nullable=True)
    target_steps = Column(Integer, nullable=True)
    medical_conditions_json = Column(Text, nullable=True)
    allergies_json = Column(Text, nullable=True)
    medications_json = Column(Text, nullable=True)
    activity_level = Column(String(50), default="moderate")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    notes = Column(Text, nullable=True)
    
    user = relationship("UserTable", backref="profile", uselist=False)


class SyncLogTable(Base):
    __tablename__ = "sync_logs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = Column(String(100), nullable=False)
    sync_type = Column(String(100), nullable=False)
    status = Column(String(50), default="pending")
    records_processed = Column(Integer, default=0)
    records_added = Column(Integer, default=0)
    records_updated = Column(Integer, default=0)
    records_failed = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    metadata_json = Column(Text, nullable=True)
    
    user = relationship("UserTable", backref="sync_logs")


class SleepTable(Base):
    __tablename__ = "sleep_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    record_date = Column(Date, nullable=False)
    bed_time = Column(DateTime, nullable=True)
    wake_time = Column(DateTime, nullable=True)
    total_minutes = Column(Float, nullable=True)
    deep_minutes = Column(Float, nullable=True)
    rem_minutes = Column(Float, nullable=True)
    light_minutes = Column(Float, nullable=True)
    awake_minutes = Column(Float, nullable=True)
    sleep_efficiency = Column(Float, nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    __table_args__ = (
        UniqueConstraint('user_id', 'record_date', name='uq_sleep_user_date'),
        Index('ix_sleep_user_date', 'user_id', 'record_date'),
    )
    
    user = relationship("UserTable", backref="sleep_records")


class ActivityTable(Base):
    __tablename__ = "activity_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    record_date = Column(Date, nullable=False)
    steps = Column(Integer, nullable=True)
    active_minutes = Column(Float, nullable=True)
    calories_burned = Column(Float, nullable=True)
    distance_km = Column(Float, nullable=True)
    floors_climbed = Column(Integer, nullable=True)
    activity_type = Column(String(100), nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    __table_args__ = (
        UniqueConstraint('user_id', 'record_date', name='uq_activity_user_date'),
        Index('ix_activity_user_date', 'user_id', 'record_date'),
    )
    
    user = relationship("UserTable", backref="activity_records")


class HeartRateTable(Base):
    __tablename__ = "heart_rate_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    record_date = Column(Date, nullable=False)
    resting_hr = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    max_hr = Column(Integer, nullable=True)
    min_hr = Column(Integer, nullable=True)
    hr_variability = Column(Float, nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    __table_args__ = (
        UniqueConstraint('user_id', 'record_date', name='uq_hr_user_date'),
        Index('ix_hr_user_date', 'user_id', 'record_date'),
    )
    
    user = relationship("UserTable", backref="heart_rate_records")


class WeightTable(Base):
    __tablename__ = "weight_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    record_date = Column(Date, nullable=False)
    weight_kg = Column(Float, nullable=True)
    body_fat_percent = Column(Float, nullable=True)
    bmi = Column(Float, nullable=True)
    muscle_mass_kg = Column(Float, nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    __table_args__ = (
        UniqueConstraint('user_id', 'record_date', name='uq_weight_user_date'),
        Index('ix_weight_user_date', 'user_id', 'record_date'),
    )
    
    user = relationship("UserTable", backref="weight_records")


class HealthInsightTable(Base):
    __tablename__ = "health_insights"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    insight_date = Column(Date, nullable=False, index=True)
    category = Column(String(100), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    related_metrics_json = Column(Text, nullable=True)
    correlation_score = Column(Float, nullable=True)
    trend = Column(String(50), nullable=False)
    source = Column(String(50), default="analysis")
    created_at = Column(DateTime, default=datetime.now)
    
    user = relationship("UserTable", backref="insights")


class WeeklyReportTable(Base):
    __tablename__ = "weekly_reports"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    report_id = Column(String(100), unique=True, nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    generated_at = Column(DateTime, default=datetime.now)
    summary_json = Column(Text, nullable=False)
    trends_json = Column(Text, nullable=False)
    correlations_json = Column(Text, nullable=False)
    recommendations_json = Column(Text, nullable=False)
    raw_data_summary_json = Column(Text, nullable=True)
    
    user = relationship("UserTable", backref="reports")


def handle_db_exceptions(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except IntegrityError as e:
            raise ConflictError(
                message="数据冲突，可能是重复记录",
                original_error=e
            )
        except OperationalError as e:
            raise DatabaseError(
                message="数据库连接错误",
                operation=func.__name__,
                original_error=e
            )
        except SQLAlchemyError as e:
            raise DatabaseError(
                message=f"数据库操作失败: {str(e)}",
                operation=func.__name__,
                original_error=e
            )
    return wrapper


class DatabaseManager:
    DEFAULT_USER_ID = 1
    
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.logger = get_logger()
        
        self.engine = create_engine(
            self.settings.database_url,
            echo=self.settings.debug,
            pool_pre_ping=True,
            pool_recycle=3600
        )
        
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )
        
        self._ensure_default_user()
    
    @contextmanager
    def get_session(self):
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    
    def _dict_to_json(self, data: Optional[Dict[str, Any]]) -> str:
        if data is None:
            return None
        return json.dumps(data, ensure_ascii=False, default=str)
    
    def _json_to_dict(self, json_str: Optional[str]) -> Optional[Dict[str, Any]]:
        if json_str is None:
            return None
        return json.loads(json_str)
    
    def _list_to_json(self, data: Optional[List[Any]]) -> str:
        if data is None:
            return None
        return json.dumps(data, ensure_ascii=False, default=str)
    
    def _json_to_list(self, json_str: Optional[str]) -> Optional[List[Any]]:
        if json_str is None:
            return None
        return json.loads(json_str)
    
    def _ensure_default_user(self):
        with self.get_session() as session:
            existing = session.query(UserTable).filter_by(id=self.DEFAULT_USER_ID).first()
            if not existing:
                default_user = UserTable(
                    id=self.DEFAULT_USER_ID,
                    username="default",
                    email="default@localhost.local",
                    password_hash="placeholder_hash",
                    role="user",
                    is_active=True,
                    is_verified=True
                )
                session.add(default_user)
    
    @handle_db_exceptions
    def create_user(self, user: User) -> int:
        with self.get_session() as session:
            db_user = UserTable(
                username=user.username,
                email=user.email,
                password_hash=user.password_hash,
                first_name=user.first_name,
                last_name=user.last_name,
                role=user.role,
                is_active=user.is_active,
                is_verified=user.is_verified,
                last_login_at=user.last_login_at,
                preferences_json=self._dict_to_json(user.preferences),
                metadata_json=self._dict_to_json(user.metadata)
            )
            session.add(db_user)
            session.flush()
            return db_user.id
    
    @handle_db_exceptions
    def get_user_by_id(self, user_id: int) -> Optional[User]:
        with self.get_session() as session:
            db_user = session.query(UserTable).filter_by(id=user_id).first()
            if db_user:
                return User(
                    id=db_user.id,
                    username=db_user.username,
                    email=db_user.email,
                    password_hash=db_user.password_hash,
                    first_name=db_user.first_name,
                    last_name=db_user.last_name,
                    role=db_user.role,
                    is_active=db_user.is_active,
                    is_verified=db_user.is_verified,
                    last_login_at=db_user.last_login_at,
                    created_at=db_user.created_at,
                    updated_at=db_user.updated_at,
                    metadata=self._json_to_dict(db_user.metadata_json),
                    preferences=self._json_to_dict(db_user.preferences_json)
                )
            return None
    
    @handle_db_exceptions
    def get_user_by_username(self, username: str) -> Optional[User]:
        with self.get_session() as session:
            db_user = session.query(UserTable).filter_by(username=username).first()
            if db_user:
                return User(
                    id=db_user.id,
                    username=db_user.username,
                    email=db_user.email,
                    password_hash=db_user.password_hash,
                    first_name=db_user.first_name,
                    last_name=db_user.last_name,
                    role=db_user.role,
                    is_active=db_user.is_active,
                    is_verified=db_user.is_verified,
                    last_login_at=db_user.last_login_at,
                    created_at=db_user.created_at,
                    updated_at=db_user.updated_at,
                    metadata=self._json_to_dict(db_user.metadata_json),
                    preferences=self._json_to_dict(db_user.preferences_json)
                )
            return None
    
    @handle_db_exceptions
    def get_user_by_email(self, email: str) -> Optional[User]:
        with self.get_session() as session:
            db_user = session.query(UserTable).filter_by(email=email).first()
            if db_user:
                return User(
                    id=db_user.id,
                    username=db_user.username,
                    email=db_user.email,
                    password_hash=db_user.password_hash,
                    first_name=db_user.first_name,
                    last_name=db_user.last_name,
                    role=db_user.role,
                    is_active=db_user.is_active,
                    is_verified=db_user.is_verified,
                    last_login_at=db_user.last_login_at,
                    created_at=db_user.created_at,
                    updated_at=db_user.updated_at,
                    metadata=self._json_to_dict(db_user.metadata_json),
                    preferences=self._json_to_dict(db_user.preferences_json)
                )
            return None
    
    @handle_db_exceptions
    def update_user(self, user: User) -> bool:
        with self.get_session() as session:
            db_user = session.query(UserTable).filter_by(id=user.id).first()
            if db_user:
                db_user.username = user.username
                db_user.email = user.email
                db_user.password_hash = user.password_hash
                db_user.first_name = user.first_name
                db_user.last_name = user.last_name
                db_user.role = user.role
                db_user.is_active = user.is_active
                db_user.is_verified = user.is_verified
                db_user.preferences_json = self._dict_to_json(user.preferences)
                db_user.metadata_json = self._dict_to_json(user.metadata)
                db_user.updated_at = datetime.now()
                return True
            return False
    
    @handle_db_exceptions
    def update_user_login_time(self, user_id: int) -> bool:
        with self.get_session() as session:
            db_user = session.query(UserTable).filter_by(id=user_id).first()
            if db_user:
                db_user.last_login_at = datetime.now()
                return True
            return False
    
    @handle_db_exceptions
    def get_all_users(self, limit: int = 100, offset: int = 0) -> List[User]:
        with self.get_session() as session:
            query = session.query(UserTable).order_by(UserTable.created_at.desc()).offset(offset).limit(limit)
            
            users = []
            for db_user in query.all():
                users.append(User(
                    id=db_user.id,
                    username=db_user.username,
                    email=db_user.email,
                    password_hash=db_user.password_hash,
                    first_name=db_user.first_name,
                    last_name=db_user.last_name,
                    role=db_user.role,
                    is_active=db_user.is_active,
                    is_verified=db_user.is_verified,
                    last_login_at=db_user.last_login_at,
                    created_at=db_user.created_at,
                    updated_at=db_user.updated_at,
                    metadata=self._json_to_dict(db_user.metadata_json),
                    preferences=self._json_to_dict(db_user.preferences_json)
                ))
            return users
    
    @handle_db_exceptions
    def create_user_token(self, token: UserToken) -> int:
        with self.get_session() as session:
            db_token = UserTokenTable(
                user_id=token.user_id,
                token_type=token.token_type,
                token=token.token,
                is_valid=token.is_valid,
                expires_at=token.expires_at,
                device_info_json=self._dict_to_json(token.device_info)
            )
            session.add(db_token)
            session.flush()
            return db_token.id
    
    @handle_db_exceptions
    def get_user_token_by_token(self, token: str) -> Optional[UserToken]:
        with self.get_session() as session:
            db_token = session.query(UserTokenTable).filter_by(token=token).first()
            if db_token:
                return UserToken(
                    id=db_token.id,
                    user_id=db_token.user_id,
                    token_type=db_token.token_type,
                    token=db_token.token,
                    is_valid=db_token.is_valid,
                    expires_at=db_token.expires_at,
                    created_at=db_token.created_at,
                    revoked_at=db_token.revoked_at,
                    device_info=self._json_to_dict(db_token.device_info_json)
                )
            return None
    
    @handle_db_exceptions
    def update_user_token(self, token: UserToken) -> bool:
        with self.get_session() as session:
            db_token = session.query(UserTokenTable).filter_by(id=token.id).first()
            if db_token:
                db_token.is_valid = token.is_valid
                db_token.revoked_at = token.revoked_at
                return True
            return False
    
    @handle_db_exceptions
    def revoke_all_user_tokens(self, user_id: int) -> int:
        with self.get_session() as session:
            count = session.query(UserTokenTable).filter_by(
                user_id=user_id,
                is_valid=True
            ).update({
                'is_valid': False,
                'revoked_at': datetime.now()
            })
            return count
    
    @handle_db_exceptions
    def create_user_profile(self, profile: UserProfile) -> int:
        with self.get_session() as session:
            db_profile = UserProfileTable(
                user_id=profile.user_id,
                date_of_birth=profile.date_of_birth,
                gender=profile.gender,
                height_cm=profile.height_cm,
                target_weight_kg=profile.target_weight_kg,
                target_sleep_hours=profile.target_sleep_hours,
                target_steps=profile.target_steps,
                medical_conditions_json=self._list_to_json(profile.medical_conditions),
                allergies_json=self._list_to_json(profile.allergies),
                medications_json=self._list_to_json(profile.medications),
                activity_level=profile.activity_level,
                notes=profile.notes
            )
            session.add(db_profile)
            session.flush()
            return db_profile.id
    
    @handle_db_exceptions
    def get_user_profile(self, user_id: int) -> Optional[UserProfile]:
        with self.get_session() as session:
            db_profile = session.query(UserProfileTable).filter_by(user_id=user_id).first()
            if db_profile:
                return UserProfile(
                    id=db_profile.id,
                    user_id=db_profile.user_id,
                    date_of_birth=db_profile.date_of_birth,
                    gender=db_profile.gender,
                    height_cm=db_profile.height_cm,
                    target_weight_kg=db_profile.target_weight_kg,
                    target_sleep_hours=db_profile.target_sleep_hours,
                    target_steps=db_profile.target_steps,
                    medical_conditions=self._json_to_list(db_profile.medical_conditions_json),
                    allergies=self._json_to_list(db_profile.allergies_json),
                    medications=self._json_to_list(db_profile.medications_json),
                    activity_level=db_profile.activity_level,
                    created_at=db_profile.created_at,
                    updated_at=db_profile.updated_at,
                    notes=db_profile.notes
                )
            return None
    
    @handle_db_exceptions
    def update_user_profile(self, profile: UserProfile) -> bool:
        with self.get_session() as session:
            db_profile = session.query(UserProfileTable).filter_by(user_id=profile.user_id).first()
            if db_profile:
                db_profile.date_of_birth = profile.date_of_birth
                db_profile.gender = profile.gender
                db_profile.height_cm = profile.height_cm
                db_profile.target_weight_kg = profile.target_weight_kg
                db_profile.target_sleep_hours = profile.target_sleep_hours
                db_profile.target_steps = profile.target_steps
                db_profile.medical_conditions_json = self._list_to_json(profile.medical_conditions)
                db_profile.allergies_json = self._list_to_json(profile.allergies)
                db_profile.medications_json = self._list_to_json(profile.medications)
                db_profile.activity_level = profile.activity_level
                db_profile.notes = profile.notes
                db_profile.updated_at = datetime.now()
                return True
            return False
    
    @handle_db_exceptions
    def create_api_credential(self, credential: ApiCredential) -> int:
        with self.get_session() as session:
            db_cred = ApiCredentialTable(
                user_id=credential.user_id,
                provider=credential.provider,
                access_token=credential.access_token,
                refresh_token=credential.refresh_token,
                token_type=credential.token_type,
                scope=credential.scope,
                expires_at=credential.expires_at,
                is_active=credential.is_active,
                last_sync_at=credential.last_sync_at,
                metadata_json=self._dict_to_json(credential.metadata)
            )
            session.add(db_cred)
            session.flush()
            return db_cred.id
    
    @handle_db_exceptions
    def get_api_credential(self, user_id: int, provider: str) -> Optional[ApiCredential]:
        with self.get_session() as session:
            db_cred = session.query(ApiCredentialTable).filter_by(
                user_id=user_id,
                provider=provider,
                is_active=True
            ).first()
            if db_cred:
                return ApiCredential(
                    id=db_cred.id,
                    user_id=db_cred.user_id,
                    provider=db_cred.provider,
                    access_token=db_cred.access_token,
                    refresh_token=db_cred.refresh_token,
                    token_type=db_cred.token_type,
                    scope=db_cred.scope,
                    expires_at=db_cred.expires_at,
                    is_active=db_cred.is_active,
                    last_sync_at=db_cred.last_sync_at,
                    created_at=db_cred.created_at,
                    updated_at=db_cred.updated_at,
                    metadata=self._json_to_dict(db_cred.metadata_json)
                )
            return None
    
    @handle_db_exceptions
    def update_api_credential(self, credential: ApiCredential) -> bool:
        with self.get_session() as session:
            db_cred = session.query(ApiCredentialTable).filter_by(id=credential.id).first()
            if db_cred:
                db_cred.access_token = credential.access_token
                db_cred.refresh_token = credential.refresh_token
                db_cred.token_type = credential.token_type
                db_cred.scope = credential.scope
                db_cred.expires_at = credential.expires_at
                db_cred.is_active = credential.is_active
                db_cred.last_sync_at = credential.last_sync_at
                db_cred.metadata_json = self._dict_to_json(credential.metadata)
                db_cred.updated_at = datetime.now()
                return True
            return False
    
    @handle_db_exceptions
    def save_sleep_record(self, record: SleepRecord, user_id: Optional[int] = None) -> None:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        validate_sleep_record(record, raise_error=True)
        
        with self.get_session() as session:
            existing = session.query(SleepTable).filter_by(
                user_id=user_id,
                record_date=record.record_date
            ).first()
            
            if existing:
                existing.bed_time = record.bed_time
                existing.wake_time = record.wake_time
                existing.total_minutes = record.total_minutes
                existing.deep_minutes = record.deep_minutes
                existing.rem_minutes = record.rem_minutes
                existing.light_minutes = record.light_minutes
                existing.awake_minutes = record.awake_minutes
                existing.sleep_efficiency = record.sleep_efficiency
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = SleepTable(
                    user_id=user_id,
                    record_date=record.record_date,
                    bed_time=record.bed_time,
                    wake_time=record.wake_time,
                    total_minutes=record.total_minutes,
                    deep_minutes=record.deep_minutes,
                    rem_minutes=record.rem_minutes,
                    light_minutes=record.light_minutes,
                    awake_minutes=record.awake_minutes,
                    sleep_efficiency=record.sleep_efficiency,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    @handle_db_exceptions
    def get_sleep_records(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        user_id: Optional[int] = None
    ) -> List[SleepRecord]:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            query = session.query(SleepTable).filter_by(user_id=user_id)
            
            if start_date:
                query = query.filter(SleepTable.record_date >= start_date)
            if end_date:
                query = query.filter(SleepTable.record_date <= end_date)
            
            query = query.order_by(SleepTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(SleepRecord(
                    record_date=db_rec.record_date,
                    bed_time=db_rec.bed_time,
                    wake_time=db_rec.wake_time,
                    total_minutes=db_rec.total_minutes,
                    deep_minutes=db_rec.deep_minutes,
                    rem_minutes=db_rec.rem_minutes,
                    light_minutes=db_rec.light_minutes,
                    awake_minutes=db_rec.awake_minutes,
                    sleep_efficiency=db_rec.sleep_efficiency,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    @handle_db_exceptions
    def save_activity_record(self, record: ActivityRecord, user_id: Optional[int] = None) -> None:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        validate_activity_record(record, raise_error=True)
        
        with self.get_session() as session:
            existing = session.query(ActivityTable).filter_by(
                user_id=user_id,
                record_date=record.record_date
            ).first()
            
            if existing:
                existing.steps = record.steps
                existing.active_minutes = record.active_minutes
                existing.calories_burned = record.calories_burned
                existing.distance_km = record.distance_km
                existing.floors_climbed = record.floors_climbed
                existing.activity_type = record.activity_type
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = ActivityTable(
                    user_id=user_id,
                    record_date=record.record_date,
                    steps=record.steps,
                    active_minutes=record.active_minutes,
                    calories_burned=record.calories_burned,
                    distance_km=record.distance_km,
                    floors_climbed=record.floors_climbed,
                    activity_type=record.activity_type,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    @handle_db_exceptions
    def get_activity_records(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        user_id: Optional[int] = None
    ) -> List[ActivityRecord]:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            query = session.query(ActivityTable).filter_by(user_id=user_id)
            
            if start_date:
                query = query.filter(ActivityTable.record_date >= start_date)
            if end_date:
                query = query.filter(ActivityTable.record_date <= end_date)
            
            query = query.order_by(ActivityTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(ActivityRecord(
                    record_date=db_rec.record_date,
                    steps=db_rec.steps,
                    active_minutes=db_rec.active_minutes,
                    calories_burned=db_rec.calories_burned,
                    distance_km=db_rec.distance_km,
                    floors_climbed=db_rec.floors_climbed,
                    activity_type=db_rec.activity_type,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    @handle_db_exceptions
    def save_heart_rate_record(self, record: HeartRateRecord, user_id: Optional[int] = None) -> None:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        validate_heart_rate_record(record, raise_error=True)
        
        with self.get_session() as session:
            existing = session.query(HeartRateTable).filter_by(
                user_id=user_id,
                record_date=record.record_date
            ).first()
            
            if existing:
                existing.resting_hr = record.resting_hr
                existing.avg_hr = record.avg_hr
                existing.max_hr = record.max_hr
                existing.min_hr = record.min_hr
                existing.hr_variability = record.hr_variability
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = HeartRateTable(
                    user_id=user_id,
                    record_date=record.record_date,
                    resting_hr=record.resting_hr,
                    avg_hr=record.avg_hr,
                    max_hr=record.max_hr,
                    min_hr=record.min_hr,
                    hr_variability=record.hr_variability,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    @handle_db_exceptions
    def get_heart_rate_records(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        user_id: Optional[int] = None
    ) -> List[HeartRateRecord]:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            query = session.query(HeartRateTable).filter_by(user_id=user_id)
            
            if start_date:
                query = query.filter(HeartRateTable.record_date >= start_date)
            if end_date:
                query = query.filter(HeartRateTable.record_date <= end_date)
            
            query = query.order_by(HeartRateTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(HeartRateRecord(
                    record_date=db_rec.record_date,
                    resting_hr=db_rec.resting_hr,
                    avg_hr=db_rec.avg_hr,
                    max_hr=db_rec.max_hr,
                    min_hr=db_rec.min_hr,
                    hr_variability=db_rec.hr_variability,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    @handle_db_exceptions
    def save_weight_record(self, record: WeightRecord, user_id: Optional[int] = None) -> None:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        validate_weight_record(record, raise_error=True)
        
        with self.get_session() as session:
            existing = session.query(WeightTable).filter_by(
                user_id=user_id,
                record_date=record.record_date
            ).first()
            
            if existing:
                existing.weight_kg = record.weight_kg
                existing.body_fat_percent = record.body_fat_percent
                existing.bmi = record.bmi
                existing.muscle_mass_kg = record.muscle_mass_kg
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = WeightTable(
                    user_id=user_id,
                    record_date=record.record_date,
                    weight_kg=record.weight_kg,
                    body_fat_percent=record.body_fat_percent,
                    bmi=record.bmi,
                    muscle_mass_kg=record.muscle_mass_kg,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    @handle_db_exceptions
    def get_weight_records(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        user_id: Optional[int] = None
    ) -> List[WeightRecord]:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            query = session.query(WeightTable).filter_by(user_id=user_id)
            
            if start_date:
                query = query.filter(WeightTable.record_date >= start_date)
            if end_date:
                query = query.filter(WeightTable.record_date <= end_date)
            
            query = query.order_by(WeightTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(WeightRecord(
                    record_date=db_rec.record_date,
                    weight_kg=db_rec.weight_kg,
                    body_fat_percent=db_rec.body_fat_percent,
                    bmi=db_rec.bmi,
                    muscle_mass_kg=db_rec.muscle_mass_kg,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    @handle_db_exceptions
    def save_health_insight(self, insight: HealthInsight, user_id: Optional[int] = None) -> None:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            db_insight = HealthInsightTable(
                user_id=user_id,
                insight_date=insight.insight_date,
                category=insight.category,
                title=insight.title,
                description=insight.description,
                related_metrics_json=self._dict_to_json({"metrics": insight.related_metrics}),
                correlation_score=insight.correlation_score,
                trend=insight.trend,
                source=insight.source,
                created_at=insight.created_at or datetime.now()
            )
            session.add(db_insight)
    
    @handle_db_exceptions
    def save_weekly_report(self, report: WeeklyReport, user_id: Optional[int] = None) -> None:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            existing = session.query(WeeklyReportTable).filter_by(report_id=report.report_id).first()
            
            if existing:
                existing.start_date = report.start_date
                existing.end_date = report.end_date
                existing.generated_at = report.generated_at
                existing.summary_json = self._dict_to_json(report.summary)
                existing.trends_json = self._dict_to_json(report.trends)
                existing.correlations_json = self._dict_to_json(report.correlations)
                existing.recommendations_json = self._dict_to_json(report.recommendations)
                existing.raw_data_summary_json = self._dict_to_json(report.raw_data_summary)
            else:
                db_report = WeeklyReportTable(
                    user_id=user_id,
                    report_id=report.report_id,
                    start_date=report.start_date,
                    end_date=report.end_date,
                    generated_at=report.generated_at,
                    summary_json=self._dict_to_json(report.summary),
                    trends_json=self._dict_to_json(report.trends),
                    correlations_json=self._dict_to_json(report.correlations),
                    recommendations_json=self._dict_to_json(report.recommendations),
                    raw_data_summary_json=self._dict_to_json(report.raw_data_summary)
                )
                session.add(db_report)
    
    @handle_db_exceptions
    def get_weekly_reports(
        self,
        limit: int = 10,
        user_id: Optional[int] = None
    ) -> List[WeeklyReport]:
        if user_id is None:
            user_id = self.DEFAULT_USER_ID
        
        with self.get_session() as session:
            query = session.query(WeeklyReportTable).filter_by(
                user_id=user_id
            ).order_by(
                WeeklyReportTable.generated_at.desc()
            ).limit(limit)
            
            reports = []
            for db_rep in query.all():
                reports.append(WeeklyReport(
                    report_id=db_rep.report_id,
                    start_date=db_rep.start_date,
                    end_date=db_rep.end_date,
                    generated_at=db_rep.generated_at,
                    summary=self._json_to_dict(db_rep.summary_json),
                    trends=self._json_to_dict(db_rep.trends_json),
                    correlations=self._json_to_dict(db_rep.correlations_json),
                    recommendations=self._json_to_dict(db_rep.recommendations_json),
                    raw_data_summary=self._json_to_dict(db_rep.raw_data_summary_json)
                ))
            return reports


_db_manager: Optional[DatabaseManager] = None


def get_db_manager() -> DatabaseManager:
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager
