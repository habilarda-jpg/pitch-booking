drop table if exists payment.payments;
drop sequence if exists payment.payment_number_seq;

create sequence if not exists payment.ledger_entry_seq start with 1000;

create table if not exists payment.cards (
    card_id text primary key,
    user_id uuid not null,
    token text not null unique,
    brand text not null,
    last4 char(4) not null check (last4 ~ '^[0-9]{4}$'),
    expiry_month smallint not null check (expiry_month between 1 and 12),
    expiry_year smallint not null check (expiry_year between 2000 and 2100),
    created_at timestamptz not null default now()
);

create index if not exists cards_user_idx on payment.cards (user_id, created_at);

create table if not exists payment.wallets (
    user_id uuid primary key,
    balance_kurus bigint not null default 0 check (balance_kurus >= 0),
    updated_at timestamptz not null default now()
);

create table if not exists payment.wallet_entries (
    entry_id text primary key,
    user_id uuid not null references payment.wallets (user_id),
    type text not null check (type in ('TOP_UP', 'PAYMENT', 'REFUND')),
    amount_kurus bigint not null check (amount_kurus > 0),
    reference text not null,
    idempotency_key text not null,
    request_fingerprint text not null,
    card_id text,
    created_at timestamptz not null,
    constraint wallet_entries_idempotency unique (user_id, idempotency_key)
);

create index if not exists wallet_entries_user_idx on payment.wallet_entries (user_id, created_at desc);
create index if not exists wallet_entries_reference_idx on payment.wallet_entries (user_id, reference);

create or replace function payment.reject_ledger_change() returns trigger
language plpgsql as $$
begin
    raise exception 'wallet entries are immutable';
end
$$;

drop trigger if exists wallet_entries_immutable on payment.wallet_entries;
create trigger wallet_entries_immutable
    before update or delete on payment.wallet_entries
    for each row execute function payment.reject_ledger_change();

alter table payment.cards enable row level security;
alter table payment.wallets enable row level security;
alter table payment.wallet_entries enable row level security;

do $$
begin
    if exists (select from pg_roles where rolname = 'anon')
       and exists (select from pg_roles where rolname = 'authenticated') then
        revoke all on schema payment from anon, authenticated;
        revoke all on all tables in schema payment from anon, authenticated;
        revoke all on all sequences in schema payment from anon, authenticated;
        revoke all on function payment.reject_ledger_change() from anon, authenticated;
    end if;
end
$$;
