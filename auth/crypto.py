import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional
import base64

try:
    import bcrypt
    HAS_BCRYPT = True
except ImportError:
    HAS_BCRYPT = False

try:
    from jose import JWTError, jwt
    HAS_JWT = True
except ImportError:
    HAS_JWT = False

from config.settings import Settings, get_settings
from config.constants import UserRole
from core.exceptions import AuthenticationError


class PasswordHasher:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._bcrypt_available = HAS_BCRYPT
    
    def hash_password(self, password: str) -> str:
        if not password or len(password.strip()) == 0:
            raise AuthenticationError("密码不能为空")
        
        if len(password) < 8:
            raise AuthenticationError("密码长度至少为8个字符")
        
        if self._bcrypt_available:
            salt = bcrypt.gensalt()
            return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
        else:
            salt = secrets.token_hex(16)
            pepper = self.settings.secret_key
            key = hashlib.pbkdf2_hmac(
                'sha256',
                password.encode('utf-8'),
                (salt + pepper).encode('utf-8'),
                100000
            )
            return f"pbkdf2:{salt}:{base64.b64encode(key).decode('utf-8')}"
    
    def verify_password(self, password: str, hashed_password: str) -> bool:
        if not password or not hashed_password:
            return False
        
        if self._bcrypt_available and not hashed_password.startswith("pbkdf2:"):
            try:
                return bcrypt.checkpw(
                    password.encode('utf-8'),
                    hashed_password.encode('utf-8')
                )
            except Exception:
                return False
        elif hashed_password.startswith("pbkdf2:"):
            try:
                parts = hashed_password.split(":")
                if len(parts) != 3:
                    return False
                _, salt, key_b64 = parts
                pepper = self.settings.secret_key
                
                computed_key = hashlib.pbkdf2_hmac(
                    'sha256',
                    password.encode('utf-8'),
                    (salt + pepper).encode('utf-8'),
                    100000
                )
                return hmac.compare_digest(
                    base64.b64decode(key_b64),
                    computed_key
                )
            except Exception:
                return False
        return False


class TokenManager:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._jwt_available = HAS_JWT
    
    def generate_access_token(
        self,
        user_id: int,
        username: str,
        role: str = UserRole.USER.value,
        expires_delta: Optional[timedelta] = None
    ) -> str:
        if expires_delta is None:
            expires_delta = timedelta(minutes=self.settings.access_token_expire_minutes)
        
        expire = datetime.utcnow() + expires_delta
        
        payload = {
            "sub": str(user_id),
            "username": username,
            "role": role,
            "exp": expire,
            "iat": datetime.utcnow(),
            "type": "access"
        }
        
        if self._jwt_available:
            return jwt.encode(
                payload,
                self.settings.secret_key,
                algorithm=self.settings.jwt_algorithm
            )
        else:
            payload_str = f"{payload['sub']}|{payload['username']}|{payload['role']}|{int(expire.timestamp())}"
            signature = hmac.new(
                self.settings.secret_key.encode(),
                payload_str.encode(),
                hashlib.sha256
            ).hexdigest()
            return f"{base64.b64encode(payload_str.encode()).decode()}.{signature}"
    
    def decode_access_token(self, token: str) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        
        if self._jwt_available:
            try:
                payload = jwt.decode(
                    token,
                    self.settings.secret_key,
                    algorithms=[self.settings.jwt_algorithm]
                )
                if datetime.fromtimestamp(payload["exp"]) < datetime.utcnow():
                    return None
                return payload
            except JWTError:
                return None
        else:
            try:
                parts = token.split(".")
                if len(parts) != 2:
                    return None
                
                payload_b64, signature = parts
                payload_str = base64.b64decode(payload_b64).decode()
                payload_parts = payload_str.split("|")
                
                if len(payload_parts) != 4:
                    return None
                
                user_id_str, username, role, exp_str = payload_parts
                exp = int(exp_str)
                
                expected_signature = hmac.new(
                    self.settings.secret_key.encode(),
                    payload_str.encode(),
                    hashlib.sha256
                ).hexdigest()
                
                if not hmac.compare_digest(signature, expected_signature):
                    return None
                
                if datetime.fromtimestamp(exp) < datetime.utcnow():
                    return None
                
                return {
                    "sub": user_id_str,
                    "username": username,
                    "role": role,
                    "exp": exp
                }
            except Exception:
                return None
    
    def get_user_id_from_token(self, token: str) -> Optional[int]:
        payload = self.decode_access_token(token)
        if payload and "sub" in payload:
            try:
                return int(payload["sub"])
            except ValueError:
                return None
        return None
    
    def get_user_role_from_token(self, token: str) -> Optional[str]:
        payload = self.decode_access_token(token)
        if payload:
            return payload.get("role")
        return None


_password_hasher: Optional[PasswordHasher] = None
_token_manager: Optional[TokenManager] = None


def hash_password(password: str) -> str:
    global _password_hasher
    if _password_hasher is None:
        _password_hasher = PasswordHasher()
    return _password_hasher.hash_password(password)


def verify_password(password: str, hashed_password: str) -> bool:
    global _password_hasher
    if _password_hasher is None:
        _password_hasher = PasswordHasher()
    return _password_hasher.verify_password(password, hashed_password)


def generate_token(
    user_id: int,
    username: str,
    role: str = UserRole.USER.value,
    expires_delta: Optional[timedelta] = None
) -> str:
    global _token_manager
    if _token_manager is None:
        _token_manager = TokenManager()
    return _token_manager.generate_access_token(user_id, username, role, expires_delta)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    global _token_manager
    if _token_manager is None:
        _token_manager = TokenManager()
    return _token_manager.decode_access_token(token)
