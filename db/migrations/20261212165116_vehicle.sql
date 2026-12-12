-- migrate:up

CREATE TABLE vehicles (
    id int PRIMARY KEY,
    name text NOT NULL
);

CREATE ROLE ap_vehicle NOLOGIN;
GRANT CONNECT ON DATABASE payables TO ap_vehicle;
GRANT USAGE ON SCHEMA public TO ap_vehicle;
GRANT SELECT, INSERT ON TABLE vehicles TO ap_vehicle;
GRANT ap_vehicle TO vault WITH ADMIN OPTION;

-- migrate:down

REVOKE ap_vehicle FROM vault;
DROP ROLE IF EXISTS ap_vehicle;
DROP TABLE IF EXISTS vehicles;
