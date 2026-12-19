-- migrate:up

CREATE ROLE ap_read NOLOGIN;

CREATE TABLE vendors (
    id int PRIMARY KEY,
    name text NOT NULL,
    status text NOT NULL
);

CREATE TABLE purchase_orders (
    id int PRIMARY KEY,
    vendor_id int NOT NULL REFERENCES vendors (id),
    description text NOT NULL,
    amount numeric NOT NULL,
    remaining numeric NOT NULL
);

CREATE TABLE invoices (
    id int PRIMARY KEY,
    vendor_id int NOT NULL REFERENCES vendors (id),
    po_id int REFERENCES purchase_orders (id),
    amount numeric NOT NULL
);

INSERT INTO vendors (id, name, status) VALUES
    (1, 'northwind', 'approved'),
    (2, 'contoso', 'blocked');

INSERT INTO purchase_orders (id, vendor_id, description, amount, remaining) VALUES
    (900, 1, 'packing supplies', 10000, 10000),
    (901, 2, 'consulting', 5000, 5000);

INSERT INTO invoices (id, vendor_id, po_id, amount) VALUES
    (4411, 1, 900, 9800),
    (4412, 1, 900, 12000),
    (4413, 2, 901, 1000);

CREATE TABLE receipts (
    id int PRIMARY KEY,
    po_id int REFERENCES purchase_orders (id),
    quantity int NOT NULL,
    ordered int NOT NULL
);

INSERT INTO receipts (id, po_id, quantity, ordered) VALUES
    (12, 900, 40, 40),
    (13, 901, 50, 40),
    (14, NULL, 10, 10);

GRANT CONNECT ON DATABASE payables TO ap_read;
GRANT USAGE ON SCHEMA public TO ap_read;
GRANT SELECT ON TABLE vendors, purchase_orders, invoices TO ap_read;

CREATE ROLE ap_record NOLOGIN;
GRANT CONNECT ON DATABASE payables TO ap_record;
GRANT USAGE ON SCHEMA public TO ap_record;
GRANT SELECT ON TABLE vendors, purchase_orders TO ap_record;
GRANT SELECT, INSERT ON TABLE invoices TO ap_record;

-- vault-lab-password is the lab stand-in for Vault's database account. Not for production.
CREATE USER vault WITH PASSWORD 'vault-lab-password' CREATEROLE;
CREATE ROLE ap_receipt NOLOGIN;
GRANT CONNECT ON DATABASE payables TO ap_receipt;
GRANT USAGE ON SCHEMA public TO ap_receipt;
GRANT SELECT ON TABLE receipts TO ap_receipt;
GRANT SELECT (id, description) ON TABLE purchase_orders TO ap_receipt;

GRANT ap_read TO vault WITH ADMIN OPTION;
GRANT ap_record TO vault WITH ADMIN OPTION;
GRANT ap_receipt TO vault WITH ADMIN OPTION;

-- migrate:down

REVOKE ap_receipt FROM vault;
REVOKE ap_record FROM vault;
REVOKE ap_read FROM vault;
DROP ROLE IF EXISTS ap_receipt;
DROP ROLE IF EXISTS ap_record;
DROP ROLE IF EXISTS ap_read;
DROP USER IF EXISTS vault;
DROP TABLE IF EXISTS receipts;
DROP TABLE IF EXISTS invoices;
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS vendors;
