"""PostgreSQL schema. Tenant references always include the owner."""
from sqlalchemy import (
    BigInteger, CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, LargeBinary, MetaData, String, Table, UniqueConstraint, Uuid, func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(naming_convention={
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
})
timestamp = DateTime(timezone=True)


def field(name, kind=String, **kwargs):
    return Column(name, kind, nullable=False, **kwargs)


def record(name, *columns, owned=True):
    scope = []
    if owned:
        scope = [
            Column("owner_id", Uuid, ForeignKey("users.id"), nullable=False),
            UniqueConstraint("owner_id", "id"),
            Index(None, "owner_id", "created_at"),
        ]
    return Table(name, metadata,
                 Column("id", Uuid, primary_key=True, server_default=func.gen_random_uuid()),
                 field("created_at", timestamp, server_default=func.now()),
                 *scope, *columns)


def link(column, target, optional=False):
    return (
        Column(column, Uuid, nullable=optional, index=True),
        ForeignKeyConstraint(["owner_id", column], [target + ".owner_id", target + ".id"]),
    )


users = record("users", field("login", unique=True), field("password_hash"),
               field("role", server_default="user"),
               CheckConstraint("login = lower(trim(login)) AND login <> ''"),
               CheckConstraint("role IN ('user','admin')"), owned=False)
sessions = record("sessions", field("expires_at", timestamp, index=True),
                  Column("revoked_at", timestamp))
refresh_tokens = record("refresh_tokens", *link("session_id", "sessions"),
                        *link("predecessor_id", "refresh_tokens", True),
                        field("family_id", Uuid, index=True), field("digest", unique=True),
                        field("expires_at", timestamp), Column("used_at", timestamp),
                        Column("revoked_at", timestamp), UniqueConstraint("predecessor_id"))
agents = record("agents", field("name"), field("role"), field("status", server_default="inactive"),
                field("generation", Integer, server_default="1"), Column("deleted_at", timestamp),
                CheckConstraint("status IN ('active','inactive','suspended')"))
resources = record("resources", field("name"), field("version", Integer), field("classification"),
                   UniqueConstraint("owner_id", "name", "version"))
agent_permissions = record("agent_permissions", *link("agent_id", "agents"),
                           *link("resource_id", "resources"), field("action"), field("tool"),
                           UniqueConstraint("agent_id", "resource_id", "action", "tool"))
tasks = record("tasks", *link("agent_id", "agents"), *link("session_id", "sessions"),
               field("purpose"), Column("completed_at", timestamp))
websites = record("websites", field("host"), field("rule", server_default="deny"),
                  CheckConstraint("rule IN ('allow','deny')"), UniqueConstraint("owner_id", "host"))
security_policies = record("security_policies", Column("owner_id", Uuid, ForeignKey("users.id")),
                           field("version", Integer), field("rules", JSONB),
                           UniqueConstraint("owner_id", "version", postgresql_nulls_not_distinct=True),
                           owned=False)
approval_requests = record("approval_requests", *link("task_id", "tasks"),
                           *link("resource_id", "resources"), field("action"), field("tool"),
                           field("destination"), field("sensitivity"), field("context_digest", index=True),
                           field("snapshot", JSONB), field("status", server_default="pending"),
                           CheckConstraint("status IN ('pending','approved','rejected','cancelled')"))
consent_records = record("consent_records", *link("request_id", "approval_requests"),
                         UniqueConstraint("request_id"), UniqueConstraint("id", "request_id"),
                         field("status"), field("max_uses", Integer), field("uses", Integer, server_default="0"),
                         field("expires_at", timestamp), Column("revoked_at", timestamp),
                         CheckConstraint("max_uses > 0 AND uses BETWEEN 0 AND max_uses"),
                         CheckConstraint("expires_at > created_at"),
                         CheckConstraint("status IN ('approved','rejected','expired','exhausted','revoked')"),
                         Index(None, "status", "expires_at"))
operations = record("operations", *link("agent_id", "agents"), *link("request_id", "approval_requests"),
                    Column("consent_id", Uuid, index=True), field("idempotency_key"), field("outcome"),
                    ForeignKeyConstraint(["consent_id", "request_id"],
                                         ["consent_records.id", "consent_records.request_id"]),
                    UniqueConstraint("agent_id", "idempotency_key"))
risk_assessments = record("risk_assessments", *link("operation_id", "operations"),
                          Column("policy_id", Uuid, ForeignKey("security_policies.id"), nullable=False, index=True),
                          field("score", Integer), field("factors", JSONB),
                          CheckConstraint("score BETWEEN 0 AND 100"))


def protected_data(name, *extra):
    return record(name, *link("agent_id", "agents"), *link("session_id", "sessions"),
                  *link("resource_id", "resources"), *link("operation_id", "operations"),
                  UniqueConstraint("operation_id"),
                  field("classification"), field("ciphertext", LargeBinary),
                  field("nonce", LargeBinary), field("key_version", Integer),
                  field("expires_at", timestamp, index=True), *extra)


memory_records = protected_data("memory_records")
agent_communications = protected_data("agent_communications", *link("recipient_id", "agents"),
                                      field("recipient_generation", Integer),
                                      CheckConstraint("recipient_id <> agent_id"))
security_events = record("security_events", *link("operation_id", "operations", True),
                         *link("agent_id", "agents", True),
                         field("details", JSONB, server_default="{}"),
                         field("kind", index=True), field("severity"), field("correlation_id", Uuid))
audit_logs = record("audit_logs", *link("event_id", "security_events"), field("sequence", BigInteger),
                    field("previous_digest"), field("digest"), UniqueConstraint("owner_id", "sequence"),
                    UniqueConstraint("event_id"))

