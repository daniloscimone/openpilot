const { copyFileSync } = require("node:fs");
const { join } = require("node:path");
copyFileSync(join(__dirname, "../../scripts/bootstrap.py"), join(__dirname, "bootstrap.py"));
