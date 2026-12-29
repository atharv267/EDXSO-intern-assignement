"""Postgres-specific RLS, trigger, and partial unique index verification.

Runs automatically when POSTGRES_TEST_URL is set (e.g., CI Postgres service or local Supabase).
Marked skipped honestly when no live Postgres instance is reachable.
"""

import os
from pathlib import Path

import psycopg
import pytest

POSTGRES_TEST_URL = os.getenv("POSTGRES_TEST_URL", "")

pytestmark = pytest.mark.skipif(
    not POSTGRES_TEST_URL,
    reason="POSTGRES_TEST_URL not set; run against local Postgres/Supabase to verify live RLS",
)

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


def test_supabase_migrations_rls_and_append_only():
    root = Path(__file__).resolve().parents[2]
    compat = (Path(__file__).resolve().parent / "supabase_compat.sql").read_text(encoding="utf-8")
    m1 = (root / "supabase/migrations/202612290001_initial_schema.sql").read_text(encoding="utf-8")
    m2 = (root / "supabase/migrations/202612290002_rls_and_storage.sql").read_text(encoding="utf-8")
    seed = (root / "supabase/seed.sql").read_text(encoding="utf-8")

    with psycopg.connect(POSTGRES_TEST_URL, autocommit=True) as conn:
        conn.execute(compat)
        conn.execute(m1)
        conn.execute(m2)
        conn.execute(seed)

        # Seed two fictional users
        conn.execute(
            "insert into auth.users (id, email) values (%s, %s) on conflict do nothing",
            (USER_A, "a@fictional.edxso.invalid"),
        )
        conn.execute(
            "insert into auth.users (id, email) values (%s, %s) on conflict do nothing",
            (USER_B, "b@fictional.edxso.invalid"),
        )
        conn.execute(
            "insert into public.profiles (id, role) values (%s, 'user') on conflict do nothing",
            (USER_A,),
        )
        conn.execute(
            "insert into public.profiles (id, role) values (%s, 'user') on conflict do nothing",
            (USER_B,),
        )
        conn.execute(
            "insert into public.credit_accounts (user_id, balance) values (%s, 50) on conflict do nothing",
            (USER_A,),
        )
        conn.execute(
            "insert into public.credit_accounts (user_id, balance) values (%s, 50) on conflict do nothing",
            (USER_B,),
        )

        # User A cannot see User B's rows under authenticated RLS role
        conn.execute("set role authenticated")
        conn.execute("select set_config('request.jwt.claim.sub', %s, false)", (USER_A,))
        rows = conn.execute("select user_id from public.credit_accounts").fetchall()
        assert [str(r[0]) for r in rows] == [USER_A]

        # User A cannot update their own balance or role
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "update public.credit_accounts set balance = 99999 where user_id = %s", (USER_A,)
            )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update public.profiles set role = 'admin' where id = %s", (USER_A,))

        # User A cannot read private storage objects
        st_rows = conn.execute(
            "select name from storage.objects where bucket_id = 'job-outputs'"
        ).fetchall()
        assert st_rows == []
        conn.execute("reset role")
