-- ===============================================
-- 청과물 재고·발주 관리 시스템 | Backend 1 | MySQL 8.0
-- ===============================================

-- 01. 실행 전제
-- Workbench에서 대상 개발 스키마를 먼저 선택한다.
-- 기존 account, client, setting, product, price_contract, price_contract_line이 필요하다.
-- 현재 선택된 스키마에서 누락 테이블만 생성한다. 기존 테이블의 구조와 데이터는 유지된다.
-- 최초 개발 DB 생성 예시 (수동 실행)
-- CREATE DATABASE IF NOT EXISTS produce_dev
--     DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
-- USE produce_dev;

SELECT DATABASE() AS selected_schema;

-- 02. 업무 테이블 생성
-- inventory_lot과 daily_sales는 product에 의존한다.
-- price_forecast는 product, sales_forecast는 product와 client에 의존한다.
-- customer_order는 client와 price_contract에 의존하며 order_line보다 먼저 생성한다.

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

CREATE TABLE IF NOT EXISTS inventory_lot (
    lot_id VARCHAR(20) NOT NULL,
    item_code VARCHAR(6) NOT NULL,
    kind_code VARCHAR(2) NOT NULL,
    auction_date DATE NOT NULL,
    expire_date DATE NOT NULL,
    in_qty INTEGER NOT NULL,
    in_price INTEGER NOT NULL,
    total_amount BIGINT NOT NULL,
    current_qty INTEGER NOT NULL,
    discarded_qty INTEGER NOT NULL DEFAULT '0',
    discarded_date DATE,
    PRIMARY KEY (lot_id),
    CONSTRAINT fk_inventory_lot_product FOREIGN KEY(item_code, kind_code) REFERENCES product (item_code, kind_code),
    CONSTRAINT chk_inventory_lot_qty CHECK (in_qty > 0 AND current_qty >= 0 AND discarded_qty >= 0 AND current_qty + discarded_qty <= in_qty)
,
    INDEX idx_inventory_lot_item_expire (item_code, kind_code, expire_date)
)
ENGINE=InnoDB
DEFAULT CHARACTER SET=utf8mb4
COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS daily_sales (
    item_code VARCHAR(6) NOT NULL,
    kind_code VARCHAR(2) NOT NULL,
    sales_date DATE NOT NULL,
    sold_qty INTEGER NOT NULL DEFAULT '0',
    sales_amount BIGINT NOT NULL DEFAULT '0',
    discarded_qty INTEGER NOT NULL DEFAULT '0',
    end_stock_qty INTEGER NOT NULL,
    PRIMARY KEY (item_code, kind_code, sales_date),
    CONSTRAINT fk_daily_sales_product FOREIGN KEY(item_code, kind_code) REFERENCES product (item_code, kind_code)
,
    INDEX idx_daily_sales_date (sales_date)
)
ENGINE=InnoDB
DEFAULT CHARACTER SET=utf8mb4
COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS price_forecast (
    base_date DATE NOT NULL,
    item_code VARCHAR(6) NOT NULL,
    kind_code VARCHAR(2) NOT NULL,
    pred_price INTEGER NOT NULL,
    buffer_rate NUMERIC(5, 4) NOT NULL,
    use_model TINYINT(1) NOT NULL,
    volatile TINYINT(1) NOT NULL DEFAULT 0,
    model_version VARCHAR(30) NOT NULL,
    PRIMARY KEY (base_date, item_code, kind_code),
    CONSTRAINT fk_price_forecast_product FOREIGN KEY(item_code, kind_code) REFERENCES product (item_code, kind_code)

)
ENGINE=InnoDB
DEFAULT CHARACTER SET=utf8mb4
COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sales_forecast (
    base_date DATE NOT NULL,
    item_code VARCHAR(6) NOT NULL,
    kind_code VARCHAR(2) NOT NULL,
    client_id VARCHAR(10) NOT NULL,
    target_date DATE NOT NULL,
    pred_qty NUMERIC(10, 2) NOT NULL,
    PRIMARY KEY (base_date, item_code, kind_code, client_id, target_date),
    CONSTRAINT fk_sales_forecast_product FOREIGN KEY(item_code, kind_code) REFERENCES product (item_code, kind_code),
    CONSTRAINT fk_sales_forecast_client FOREIGN KEY(client_id) REFERENCES client (client_id)

)
ENGINE=InnoDB
DEFAULT CHARACTER SET=utf8mb4
COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS order_line (
    order_id VARCHAR(20) NOT NULL,
    line_no SMALLINT NOT NULL,
    item_code VARCHAR(6) NOT NULL,
    kind_code VARCHAR(2) NOT NULL,
    qty INTEGER NOT NULL,
    unit_price INTEGER NOT NULL,
    amount BIGINT NOT NULL,
    PRIMARY KEY (order_id, line_no),
    CONSTRAINT uq_order_line_order_product UNIQUE (order_id, item_code, kind_code),
    CONSTRAINT fk_order_line_product FOREIGN KEY(item_code, kind_code) REFERENCES product (item_code, kind_code),
    FOREIGN KEY(order_id) REFERENCES customer_order (order_id)

)
ENGINE=InnoDB
DEFAULT CHARACTER SET=utf8mb4
COLLATE=utf8mb4_unicode_ci;

-- 03. 현재 계정 및 거래처 조회 (비밀번호 해시 제외)

SELECT account_id, login_id, role, name, client_id, created_at
FROM account
ORDER BY account_id;

SELECT account_id, login_id, role, name, created_at
FROM account
WHERE role = 'admin'
ORDER BY account_id;

SELECT a.account_id, a.login_id, a.name, a.client_id, c.name AS client_name, c.active
FROM account AS a
JOIN client AS c ON c.client_id = a.client_id
WHERE a.role = 'user'
ORDER BY a.account_id;

SELECT a.account_id, a.login_id, a.role, a.name, a.client_id,
       c.name AS client_name, c.active
FROM account AS a
LEFT JOIN client AS c ON c.client_id = a.client_id
WHERE LEFT(a.account_id, 2) = 'T_' OR LEFT(a.login_id, 2) = 't_'
ORDER BY a.account_id;

SELECT c.client_id, c.name, c.manager, c.phone, c.address, COUNT(o.order_id) AS order_count
FROM client AS c
LEFT JOIN customer_order AS o
    ON c.client_id = o.client_id
    AND o.status IN ('접수', '출고')
    AND o.order_date <= (SELECT base_date FROM setting WHERE id = 1)
GROUP BY c.client_id, c.name, c.manager, c.phone, c.address
ORDER BY c.client_id;

-- 04. 테이블·데이터 현황 및 예측 범위

SHOW TABLES;

SELECT 'account' AS table_name, COUNT(*) AS row_count FROM account
UNION ALL SELECT 'client', COUNT(*) FROM client
UNION ALL SELECT 'setting', COUNT(*) FROM setting
UNION ALL SELECT 'product', COUNT(*) FROM product
UNION ALL SELECT 'customer_order', COUNT(*) FROM customer_order
UNION ALL SELECT 'order_line', COUNT(*) FROM order_line
UNION ALL SELECT 'inventory_lot', COUNT(*) FROM inventory_lot
UNION ALL SELECT 'daily_sales', COUNT(*) FROM daily_sales
UNION ALL SELECT 'price_forecast', COUNT(*) FROM price_forecast
UNION ALL SELECT 'sales_forecast', COUNT(*) FROM sales_forecast
UNION ALL SELECT 'price_contract', COUNT(*) FROM price_contract
UNION ALL SELECT 'price_contract_line', COUNT(*) FROM price_contract_line;

SELECT base_date, contract_start
FROM setting
WHERE id = 1;

SELECT 'price_forecast' AS table_name, COUNT(*) AS row_count,
       MIN(base_date) AS first_base_date, MAX(base_date) AS last_base_date,
       NULL AS first_target_date, NULL AS last_target_date
FROM price_forecast
UNION ALL
SELECT 'sales_forecast', COUNT(*), MIN(base_date), MAX(base_date),
       MIN(target_date), MAX(target_date)
FROM sales_forecast;

-- 05. 계약 및 현재 기준일의 폐기 대상 조회

SELECT contract_id, client_id, start_date, end_date, status, confirmed_by, confirmed_at
FROM price_contract
ORDER BY start_date, client_id, contract_id;

SELECT l.lot_id, l.item_code, l.kind_code, l.auction_date, l.expire_date,
       l.current_qty, l.discarded_qty, l.discarded_date
FROM inventory_lot AS l
JOIN setting AS s ON s.id = 1
WHERE l.auction_date <= s.base_date
  AND l.expire_date < s.base_date
  AND l.current_qty > 0
ORDER BY l.item_code, l.kind_code, l.expire_date, l.auction_date, l.lot_id;

-- 06. 레거시 개발 이력 (실행하지 않음)

-- DESC produce_dev.users;
-- SHOW CREATE TABLE produce_dev.users;
-- SHOW INDEX FROM produce_dev.users;
-- SELECT COUNT(*) FROM produce_dev.users;
-- SELECT id, username, name, role, is_active, created_at FROM produce_dev.users;
-- SELECT id, username, name, role, is_active, created_at FROM produce_dev.users WHERE role = 'host';
-- SELECT id, username, name, role, is_active, created_at FROM produce_dev.users WHERE role = 'guest';

-- ALTER TABLE produce_dev.users
-- ADD COLUMN username VARCHAR(50) NOT NULL UNIQUE AFTER id,
-- MODIFY COLUMN password_hash VARCHAR(255) NOT NULL,
-- DROP INDEX name;

-- UPDATE produce_dev.client
-- SET active = 1
-- WHERE client_id = 'T_CL-001';
--
-- COMMIT;
