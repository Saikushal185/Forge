CREATE SCHEMA IF NOT EXISTS forge;
SET search_path TO forge;

CREATE TABLE IF NOT EXISTS runs (
    id uuid PRIMARY KEY, seed bigint NOT NULL, delay int NOT NULL CHECK(delay BETWEEN 0 AND 365),
    elapsed int NOT NULL DEFAULT 0, finished boolean NOT NULL DEFAULT false,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS inventory (
    run_id uuid REFERENCES runs ON DELETE CASCADE, part int, name text NOT NULL,
    units int NOT NULL CHECK(units >= 0), PRIMARY KEY(run_id, part)
);
CREATE TABLE IF NOT EXISTS bom (
    run_id uuid, model int, name text NOT NULL, part int, quantity int NOT NULL CHECK(quantity > 0),
    PRIMARY KEY(run_id, model, part), FOREIGN KEY(run_id,part) REFERENCES inventory ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS suppliers (
    run_id uuid, vendor int, name text NOT NULL, part int, lead_days int, price numeric(12,4),
    minimum int, maximum int, PRIMARY KEY(run_id,vendor,part),
    FOREIGN KEY(run_id,part) REFERENCES inventory ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    run_id uuid, po text, vendor int NOT NULL, part int NOT NULL, units int NOT NULL CHECK(units > 0),
    ordered date NOT NULL, expected date NOT NULL, received date, PRIMARY KEY(run_id,po),
    FOREIGN KEY(run_id,vendor,part) REFERENCES suppliers ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS orders (
    run_id uuid REFERENCES runs ON DELETE CASCADE, order_id text, model int NOT NULL,
    units int NOT NULL CHECK(units > 0), due date NOT NULL, completed date, PRIMARY KEY(run_id,order_id)
);
CREATE TABLE IF NOT EXISTS movements (
    run_id uuid, posted date, part int, reference text, delta int NOT NULL CHECK(delta <> 0),
    PRIMARY KEY(run_id,reference,part), FOREIGN KEY(run_id,part) REFERENCES inventory ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS production (
    run_id uuid REFERENCES runs ON DELETE CASCADE, date date, pedals_received int, bikes_built int,
    pedals_remaining int, blocked_part int, open_orders int, overdue int, PRIMARY KEY(run_id,date)
);
