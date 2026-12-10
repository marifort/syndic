-- migrate:up

GRANT INSERT ON TABLE products TO ap_product;

-- migrate:down

REVOKE INSERT ON TABLE products FROM ap_product;
