# Database adapters

| Adapter | Availability | Operations |
| --- | --- | --- |
| SQLite | Implemented and tested with temporary fixtures | Local file grant, schema, columns, indexes, foreign keys, read-only queries, plans and cancellation |
| DuckDB | Planned | Design a separate analytical adapter and prevent extension loading and unauthorized file access |
| PostgreSQL, MySQL, MongoDB, Redis | Planned | Require test targets and enforce driver-specific read-only roles and timeouts |
| Supabase, Neon and other managed services | Planned | Validate connection policy, credentials and the underlying database guarantees before enabling tools |

Use `/db adapters` to see the installed adapter version and capabilities. No remote database credentials or ORM environment files are discovered automatically.
