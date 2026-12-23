CREATE TABLE IF NOT EXISTS scored_transactions (
    trans_num     text PRIMARY KEY,  -- a repeat cannot create a second row
    unix_time     bigint NOT NULL,
    card          text NOT NULL,     -- hashed
    category      text NOT NULL,
    amt           numeric(12, 2) NOT NULL,
    score         double precision NOT NULL,
    flagged       boolean NOT NULL,
    threshold     double precision NOT NULL,
    model_version text NOT NULL,
    features      jsonb NOT NULL,
    scored_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS flagged_by_time
    ON scored_transactions (unix_time DESC) WHERE flagged;

-- The top reasons for a flagged transaction; NULL when it was not flagged.
ALTER TABLE scored_transactions ADD COLUMN IF NOT EXISTS reasons jsonb;

-- Every verdict is kept. The newest one for a transaction is the current one.
CREATE TABLE IF NOT EXISTS reviews (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trans_num   text NOT NULL REFERENCES scored_transactions,
    verdict     text NOT NULL CHECK (verdict IN ('fraud', 'not_fraud', 'cleared')),
    reviewed_at timestamptz NOT NULL DEFAULT now()
);

-- "cleared" undoes a verdict without deleting it. Older databases do not allow it yet.
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT FROM pg_constraint WHERE conrelid = 'reviews'::regclass
        AND conname = 'reviews_verdict_check' AND pg_get_constraintdef(oid) LIKE '%cleared%'
    ) THEN
        ALTER TABLE reviews DROP CONSTRAINT IF EXISTS reviews_verdict_check;
        ALTER TABLE reviews ADD CONSTRAINT reviews_verdict_check
            CHECK (verdict IN ('fraud', 'not_fraud', 'cleared'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS reviews_by_transaction ON reviews (trans_num, id DESC);

CREATE TABLE IF NOT EXISTS drift_checks (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    checked_at timestamptz NOT NULL DEFAULT now(),
    window_end bigint,         -- newest transaction time in the window
    status     text NOT NULL,  -- normal, drift, or not enough data
    result     jsonb NOT NULL
);
