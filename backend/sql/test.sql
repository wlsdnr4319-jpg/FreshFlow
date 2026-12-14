SHOW CREATE TABLE produce_dev.account;

SELECT COUNT(*) AS account_count
FROM produce_dev.account;

SELECT account_id, login_id, role, name, client_id, password_hash
FROM produce_dev.account;


SELECT COUNT(*) AS setting_count
FROM produce_dev.setting;

SELECT *
FROM produce_dev.setting;



SELECT * FROM produce_dev.setting;