create schema if not exists payment;

create sequence if not exists payment.payment_number_seq start with 1000;

create table if not exists payment.payments (
    payment_id text primary key,
    idempotency_key text not null unique,
    request_fingerprint text not null,
    amount_kurus bigint not null check (amount_kurus > 0),
    reference text not null,
    card_last4 char(4) not null,
    status text not null check (status in ('APPROVED')),
    created_at timestamptz not null default now()
);

alter table payment.payments enable row level security;

do $$
begin
    if exists (select from pg_roles where rolname = 'anon')
       and exists (select from pg_roles where rolname = 'authenticated') then
        revoke all on schema payment from anon, authenticated;
        revoke all on all tables in schema payment from anon, authenticated;
        revoke all on all sequences in schema payment from anon, authenticated;
    end if;
end
$$;
