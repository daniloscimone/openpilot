# Database permissions

You choose an explicit SQLite file or the temporary playground. A new database grant clears cloud context consent. The worker opens the file in SQLite read-only mode, enables query-only and trusted-schema restrictions, and installs an SQLite authorizer. The authorizer checks underlying SQL operations, including writes inside statements that start with `WITH`.

The driver blocks common credential column and table names and prevents SQL access to schema DDL. The app limits rows, cell size, statement size and runtime. Use the cancel control to interrupt an active query. The session log records the action and verification status. Query rows stay transient. A selected cloud model can receive query results only after you grant that session cloud context.

Full Access does not change SQLite permissions. Database writes, backups, migrations, transactions and restores are future adapter work.
