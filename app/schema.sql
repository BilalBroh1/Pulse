CREATE TABLE IF NOT EXISTS probes (
    id bigserial PRIMARY KEY,
    service text NOT NULL,
    checked timestamptz NOT NULL DEFAULT clock_timestamp(),
    code integer NOT NULL,
    ms integer NOT NULL,
    state text NOT NULL,
    mode text NOT NULL
);
CREATE INDEX IF NOT EXISTS recent ON probes(service, checked DESC);
CREATE TABLE IF NOT EXISTS incidents (
    id bigserial PRIMARY KEY,
    service text NOT NULL,
    started timestamptz NOT NULL,
    detected timestamptz NOT NULL,
    resolved timestamptz,
    cause text NOT NULL,
    peak integer NOT NULL,
    failures integer NOT NULL,
    slow integer NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON incidents(service) WHERE resolved IS NULL;
CREATE TABLE IF NOT EXISTS alerts (
    id bigserial PRIMARY KEY,
    incident bigint REFERENCES incidents,
    sent timestamptz DEFAULT clock_timestamp(),
    message text NOT NULL
);
