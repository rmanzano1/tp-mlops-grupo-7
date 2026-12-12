-- Recomendaciones por día, advertiser, modelo y puesto. Los días se acumulan.

CREATE TABLE IF NOT EXISTS recommendations (
    date          DATE             NOT NULL,  -- día de los logs con que se calculó
    advertiser_id TEXT             NOT NULL,
    model         TEXT             NOT NULL CHECK (model IN ('top_ctr', 'top_product')),
    rank          SMALLINT         NOT NULL CHECK (rank BETWEEN 1 AND 20),
    product_id    TEXT             NOT NULL,
    score         DOUBLE PRECISION NOT NULL,  -- CTR (top_ctr) o cantidad de vistas (top_product)
    created_at    TIMESTAMPTZ      NOT NULL DEFAULT now(),
    PRIMARY KEY (date, advertiser_id, model, rank)
);

-- Para /recommendations y /history, que filtran por advertiser y fecha.
CREATE INDEX IF NOT EXISTS recommendations_advertiser_date_idx
    ON recommendations (advertiser_id, date);
