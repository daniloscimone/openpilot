# Skills

OpenPilot reads `.openpilot/skills/<name>/SKILL.md` inside the selected workspace and `skills/<name>/SKILL.md` inside the global data directory. Use a one-line `name` and `description` in the YAML front matter. Valid names use lowercase letters, digits and hyphens.

`/skills list` and `/skills info <name>` show origin, package files, license file and script presence. `/skills install <absolute directory>` previews a local package, then asks you to type the skill name before copying it. Scripts remain inert. Use `/skill <name>` to supply the skill as untrusted context for the next task.

The checkout includes the original No AI Slop skill, its evaluation checklist and MIT license. OpenCode finds it under `.opencode/skills/no-ai-slop`. OpenPilot runs independently of OpenCode. See [Writing Style](WRITING_STYLE.md) and the [third-party notices](../THIRD_PARTY_NOTICES.md).
