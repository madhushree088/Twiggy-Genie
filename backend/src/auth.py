from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from src.db import get_db
from src.models import ApiToken, User
from src.security import hash_token

bearer = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    return authenticate_token(credentials.credentials, db)


def authenticate_token(token: str, db: Session) -> User:
    record = db.query(ApiToken).filter(ApiToken.token_hash == hash_token(token)).first()
    if record is None:
        raise HTTPException(status_code=401, detail="Invalid bearer token")
    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid bearer token")
    return user
