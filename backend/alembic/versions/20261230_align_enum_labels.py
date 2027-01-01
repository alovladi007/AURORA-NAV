"""Align legacy PostgreSQL audit and communications labels with SQLAlchemy names.

PostgreSQL renames enum labels in place so existing references retain their
value. Databases bootstrapped using Base.metadata may already use member names.
"""

from alembic import op

revision = "enum_labels_20261230"
down_revision = "perf_idx_20260605"
branch_labels = None
depends_on = None

_LABELS = {
    "auditaction": (
        "login logout login_failed token_refresh password_change create read update delete "
        "simulation_start simulation_complete simulation_failed simulation_cancel export "
        "download permission_change settings_change user_invite user_remove"
    ),
    "linktype": "acoustic optical rf",
    "modulationscheme": "bpsk qpsk 8psk 16qam 64qam 256qam",
    "fecscheme": "none rs conv ldpc",
    "macprotocol": "aloha csma_ca tdma hybrid",
}
_SPECIAL = {"8psk": "PSK8", "16qam": "QAM16", "64qam": "QAM64", "256qam": "QAM256"}


def _rename(*, reverse: bool) -> None:
    # All identifiers and string constants are from the frozen mapping above.
    # Abort the transaction on unexpected or mixed labels instead of merging values.
    for name, labels in _LABELS.items():
        for value in labels.split():
            old, new = value, _SPECIAL.get(value, value.upper())
            if reverse:
                old, new = new, old
            op.execute(
                f"""
                DO $migration$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_enum WHERE enumtypid = '{name}'::regtype
                               AND enumlabel = '{old}') THEN
                        ALTER TYPE {name} RENAME VALUE '{old}' TO '{new}';
                    ELSIF NOT EXISTS (SELECT 1 FROM pg_enum WHERE enumtypid = '{name}'::regtype
                                      AND enumlabel = '{new}') THEN
                        RAISE EXCEPTION 'Unrecognized {name} schema for {old}';
                    END IF;
                END
                $migration$;
                """
            )


def upgrade() -> None:
    _rename(reverse=False)


def downgrade() -> None:
    _rename(reverse=True)
