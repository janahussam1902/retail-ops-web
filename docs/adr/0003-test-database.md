# 0003. Test database

Status: accepted

Tests run on SQLite locally, so no database server is needed. CI runs them on
PostgreSQL 16.

SQLite does not support row locks, so the concurrency tests only run when
`RETAIL_OPS_TEST_DATABASE_URL` is set.
