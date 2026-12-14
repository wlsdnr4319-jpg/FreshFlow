# models/user.py

from sqlalchemy import Column, Integer, String, Boolean, DateTime, func
from app.database import Base


# 계정 권한 정의
ROLE_ADMIN = "admin"      # 관리자
ROLE_USER = "user"        # 거래처


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(50), nullable=False)

    # 기본 회원 권한
    role = Column(String(20), nullable=False, default=ROLE_USER)

    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    
    
    # id = Column(Integer, primary_key=True, autoincrement=True)
    # password_hash = Column(String(225), nullable=False)
    # name = Column(String(50), unique=True, nullable=False)
    # role = Column(String(20), nullable=False, default="guest")
    # is_active = Column(Boolean, nullable=False, default=True)
    # created_at = Column(DateTime, nullable=False, server_default=func.now())


'''
# 코드 설명 #

class User(Base)            - SQLAlchemy 회원 모델
__tablename__               - 실제 MySQL 테이블명
primary_key=True            - 고유 식별번호
autoincrement=True          - 회원번호 자동 증가
unique=True                 - 동일 아이디 중복 방지
nullable=False              - 필수 입력값
default="guest"             - 기본 권한은 회원
default=True                - 기본 계정 상태는 활성화
server_default=func.now()   - 가입 일시 자동 기록

'''
