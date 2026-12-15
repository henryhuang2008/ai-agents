-- Disposable Stage 8 data. These fictional sellers and targets are not Olist records.
CREATE TABLE {schema}.seller_directory (seller_id text PRIMARY KEY);
INSERT INTO {schema}.seller_directory VALUES ('synthetic-seller-a'), ('synthetic-seller-b');

CREATE TABLE {schema}.seller_targets (
    seller_id text NOT NULL REFERENCES {schema}.seller_directory (seller_id),
    target_month date NOT NULL,
    late_delivery_target numeric(6,4) NOT NULL,
    PRIMARY KEY (seller_id, target_month)
);
COMMENT ON TABLE {schema}.seller_targets IS 'Synthetic Stage 8 seller targets';
INSERT INTO {schema}.seller_targets VALUES
    ('synthetic-seller-a', DATE '2018-01-01', 0.0250),
    ('synthetic-seller-b', DATE '2018-01-01', 0.0500);

CREATE VIEW {schema}.seller_target_report AS
    SELECT seller_id, target_month, late_delivery_target FROM {schema}.seller_targets;
