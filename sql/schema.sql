CREATE DATABASE IF NOT EXISTS bank;
USE bank;

CREATE SEQUENCE IF NOT EXISTS account_id_seq;

CREATE TABLE IF NOT EXISTS accounts (
    account_id INT            PRIMARY KEY DEFAULT nextval('account_id_seq'),
    owner_name STRING         NOT NULL,
    balance    DECIMAL(18, 2) NOT NULL DEFAULT 0 CHECK (balance >= 0),
    created_at TIMESTAMPTZ    NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transfers (
    transfer_id     INT            PRIMARY KEY,  
    from_account_id INT            NOT NULL REFERENCES accounts (account_id),
    to_account_id   INT            NOT NULL REFERENCES accounts (account_id),
    amount          DECIMAL(18, 2) NOT NULL CHECK (amount > 0),
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CHECK (from_account_id <> to_account_id)
);

