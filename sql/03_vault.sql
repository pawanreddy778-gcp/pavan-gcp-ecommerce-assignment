CREATE OR REPLACE TABLE pii_vault.customer_contact
CLUSTER BY customer_id
OPTIONS (description = 'Restricted. Latest contact details, one row per customer.',
         labels = [('owner', 'data-engineering'), ('classification', 'pii')])
AS
SELECT customer_id, name, email, phone, address
FROM pii_vault.customer_contact_load
WHERE TRUE
QUALIFY ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY updated_at DESC) = 1;

DROP TABLE pii_vault.customer_contact_load;
