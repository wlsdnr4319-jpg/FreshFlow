-- ===============================================
-- 청과물 재고·발주 관리 시스템
-- 담당 : backend 1 (회원 및 재고 관리)
-- DBMS : MySQL 8.0
-- Database : produce_dev (개인 개발 및 테스트용)
-- ===============================================


-- ===============================================
-- 01. 데이터베이스 생성 및 설정
-- ===============================================

-- 개발용 데이터베이스 생성 (이미 존재하면 생성하지 않음)
-- utf8mb4 : 한글, 영어, 특수문자, 이모지 지원
-- unicode_ci : 유니코드 기반 정렬, 대소문자 구분 안 함

CREATE DATABASE IF NOT EXISTS produce_dev
DEFAULT CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

 
 -- ===============================================
 -- 02. 데이터베이스 조회 및 선택
 -- ===============================================
 
 -- 전체 데이터베이스 목록 조회
 SHOW DATABASES;
 
 -- 사용할 데이터베이스 선택
 USE produce_dev;
 
 -- 현재 선택된 데이터베이스 확인
 SELECT DATABASE();
 
 -- 선택된 데이터베이스의 전체 테이블 조회
 SHOW TABLES;
 
 
 -- ===============================================
 -- 03. 회원 테이블 구조 확인
 -- ===============================================
 
 -- 회원 테이블 컬럼 및 자료형 확인
 DESC produce_dev.users;
 
 -- 회원 테이블의 상세 생성 구조 확인
 SHOW CREATE TABLE produce_dev.users;
 
 -- 기본키 및 인덱스 확인
 SHOW INDEX FROM produce_dev.users;
 
 
 -- ===============================================
 -- 04. 회원 데이터 조회
 -- ===============================================
 
 -- 전체 회원 수 확인
 SELECT COUNT(*) FROM produce_dev.users;
 
 -- 전체 회원 정보 조회 (비밀번호 해시 제외)
 SELECT id, username, name, role, is_active, created_at
 FROM produce_dev.users;
 
 -- HOST 관리자 계정 조회
 SELECT id, username, name, role, is_active, created_at
 FROM produce_dev.users
 WHERE role = 'host';
 
 -- GUEST 일반 회원 계정 조회
 SELECT id, username, name, role, is_active, created_at
 FROM produce_dev.users
 WHERE role = 'guest';
 
 
 -- ===============================================
 -- 05. 회원 테이블 구조 수정 이력
 -- ===============================================
 
 -- 최초 테이블 생성 시 발생한 컬럼 오류 수정
 
 -- 1. username 컬럼 추가 및 중복 방지
 -- 2. password_hash 저장 길이 225 -> 255 변경
 -- 3. name 컬럼의 UNIQUE 제약조건 제거
 
 -- 최초 1회만 실행하는 코드이므로 주석 처리
 -- 이미 수정했따면 다시 실행하지 않음
 -- 회원 데이터가 없는 상태에서만 아래 코드 사용
 
 /*
 ALTER TABLE produce_dev.users
	ADD COLUMN username VARCHAR(50) NOT NULL UNIQUE AFTER id,
    MODIFY COLUMN password_hash VARCHAR(255) NOT NULL,
    DROP INDEX name;
*/


-- ===============================================
-- 06. 데이터베이스 연결 테스트
-- ===============================================

-- MySQL 정상 응답 확인
SELECT 1;


-- ===============================================
-- 테스트용 관리자 계정 조회
-- ===============================================

SELECT account_id, login_id, role, name, client_id
FROM account
WHERE login_id = 't_admin01';


-- ===============================================
-- 테스트용 거래처 정보 조회
-- ===============================================

SELECT *
FROM client
WHERE client_id = 'T_CL-001';


-- ===============================================
-- 테스트용 거래처 계정 조회
-- ===============================================

SELECT account_id, login_id, role, name, client_id
FROM account
WHERE login_id = 't_client01';


-- ===============================================
-- 테스트용 거래처 및 계정 연결 확인
-- ===============================================

SELECT
    a.account_id,
    a.login_id,
    a.role,
    c.client_id,
    c.name AS client_name,
    c.active
FROM account AS a
JOIN client AS c
    ON a.client_id = c.client_id
WHERE a.login_id = 't_client01';


-- ===============================================
-- 테스트 거래처 비활성화
-- ===============================================

-- 0 = 비활성화 / 1 = 활성화

UPDATE produce_dev.client
SET active = 1
WHERE client_id = 'T_CL-001';

COMMIT;


SELECT client_id, name, active
FROM produce_dev.client
WHERE client_id = 'T_CL-001';


USE produce_dev;

SHOW TABLES;

 
 -- ===============================================
-- 07. 테스트용 주문 테이블 생성
-- ===============================================

USE produce_dev;

CREATE TABLE IF NOT EXISTS customer_order (
    order_id VARCHAR(20) NOT NULL,
    client_id VARCHAR(10) NOT NULL,
    contract_id VARCHAR(20) NOT NULL,
    order_date DATE NOT NULL,
    status ENUM('접수', '출고', '취소')
        NOT NULL DEFAULT '접수',
    shipped_date DATE NULL,
    created_at DATETIME NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (order_id),

    FOREIGN KEY (client_id)
        REFERENCES client(client_id),

    FOREIGN KEY (contract_id)
        REFERENCES price_contract(contract_id),

    INDEX idx_customer_order_client_date
        (client_id, order_date),

    INDEX idx_customer_order_status_date
        (status, order_date),

    CONSTRAINT chk_customer_order_shipped CHECK (
        (
            status = '출고'
            AND shipped_date IS NOT NULL
            AND shipped_date >= order_date
        )
        OR (
            status <> '출고'
            AND shipped_date IS NULL
        )
    )
)
ENGINE=InnoDB
DEFAULT CHARACTER SET=utf8mb4
COLLATE=utf8mb4_unicode_ci;


-- ===============================================
-- 08. STEP 10-F 거래처 목록 검증
-- ===============================================

-- 주문 테이블 생성 여부 확인
SHOW TABLES LIKE 'customer_order';

-- 주문 테이블 구조 확인
DESC customer_order;

-- 거래처 담당자, 연락처, 주소 확인
SELECT
    client_id,
    name,
    manager,
    phone,
    address
FROM client;

-- 거래처별 유효 주문 수 확인
SELECT
    c.client_id,
    c.name,
    c.manager,
    c.phone,
    c.address,
    COUNT(o.order_id) AS order_count
FROM client AS c
LEFT JOIN customer_order AS o
    ON c.client_id = o.client_id
    AND o.status IN ('접수', '출고')
    AND o.order_date <= (
        SELECT base_date
        FROM setting
        WHERE id = 1
    )
GROUP BY
    c.client_id,
    c.name,
    c.manager,
    c.phone,
    c.address
ORDER BY c.client_id;