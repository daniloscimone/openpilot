#!/usr/bin/env node
const { spawnSync } = require("node:child_process");
const { join } = require("node:path");
const result = spawnSync("python3.12", [join(__dirname, "../bootstrap.py"), ...process.argv.slice(2)], { stdio: "inherit", shell: false });
if (result.error) { console.error(result.error.message); process.exitCode = 1; }
else process.exitCode = result.status ?? 1;
