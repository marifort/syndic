-- migrate:up

CREATE TABLE products (
    id int PRIMARY KEY,
    name text NOT NULL
);

CREATE ROLE ap_product NOLOGIN;
GRANT CONNECT ON DATABASE payables TO ap_product;
GRANT USAGE ON SCHEMA public TO ap_product;
GRANT SELECT ON TABLE products TO ap_product;
GRANT ap_product TO vault WITH ADMIN OPTION;

-- migrate:down

REVOKE ap_product FROM vault;
DROP ROLE IF EXISTS ap_product;
DROP TABLE IF EXISTS products;
