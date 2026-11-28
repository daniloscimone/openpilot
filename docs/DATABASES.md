# Databases

Connect a local SQLite file in the desktop Database tab or run `/db <absolute path>` in OpenTUI. Inspect the schema with `/schema`, run a read-only statement with `/query <SQL>`, or inspect its plan with `/explain <SQL>`. The CLI exposes the same operations.

```sh
openpilot db /absolute/path/example.db
openpilot db /absolute/path/example.db --sql 'SELECT count(*) FROM samples'
openpilot db /absolute/path/example.db --explain --sql 'SELECT * FROM samples WHERE id = 1'
```

`/db-playground` creates a temporary SQLite file with projects and measurement samples. Try `/query SELECT project_id, avg(measurement_mm) FROM samples GROUP BY project_id`. The example uses millimeters.

To authorize SQLite on a natural language CLI task, pass `--database /absolute/path/example.db` to `openpilot run`. The agent can inspect a connected schema and make bounded read-only queries through the tool router. Ask it to cite the returned fields and units. [Database permissions](DATABASE_PERMISSIONS.md) · [Adapter matrix](DATABASE_ADAPTERS.md)
