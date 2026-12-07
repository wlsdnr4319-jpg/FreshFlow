-- 품종 추가 요청 테이블 (API 51~54, 2026-12-05)
-- 이미 있는 DB(produce_dev, produce_demo_1210)에 한 번 실행. 새로 만드는 DB 는 build_demo_db.py 가 모델로 만든다.
CREATE TABLE IF NOT EXISTS item_request (
  request_id   INT          NOT NULL AUTO_INCREMENT,
  client_id    VARCHAR(10)  NOT NULL,
  item_code    VARCHAR(6)   NOT NULL,
  kind_code    VARCHAR(2)   NOT NULL,
  memo         VARCHAR(200) NULL COMMENT '거래처가 남긴 말',
  status       ENUM('요청','반영','거절') NOT NULL DEFAULT '요청',
  requested_at DATETIME     NOT NULL,
  handled_by   VARCHAR(10)  NULL,
  handled_at   DATETIME     NULL,
  reply        VARCHAR(200) NULL COMMENT '담당자 답',
  PRIMARY KEY (request_id),
  KEY ix_item_request_client_status (client_id, status),
  KEY ix_item_request_status (status, requested_at),
  CONSTRAINT fk_item_request_client FOREIGN KEY (client_id) REFERENCES client (client_id),
  CONSTRAINT fk_item_request_product FOREIGN KEY (item_code, kind_code) REFERENCES product (item_code, kind_code),
  CONSTRAINT fk_item_request_account FOREIGN KEY (handled_by) REFERENCES account (account_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
