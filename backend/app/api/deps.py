from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Resident, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    sub = decode_access_token(token)
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效")
    user = db.query(User).filter(User.id == int(sub), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已禁用")
    return user


def require_roles(*roles: str):
    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该功能")
        return current_user

    return checker


def get_accessible_resident(db: Session, current_user: User, resident_id: int) -> Resident:
    resident = db.query(Resident).filter(Resident.id == resident_id).first()
    if not resident:
        raise HTTPException(status_code=404, detail="老人不存在")
    if current_user.role in {"admin", "nurse"}:
        if resident.institution_id != current_user.institution_id:
            raise HTTPException(status_code=403, detail="无权访问其他机构数据")
    elif current_user.role == "family":
        if resident.family_user_id != current_user.id:
            raise HTTPException(status_code=403, detail="家属只能查看绑定老人")
    else:
        raise HTTPException(status_code=403, detail="未知角色")
    return resident
