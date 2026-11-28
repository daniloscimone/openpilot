# Model router

Use `/routing manual`, `automatic`, `local-only`, `local-first` or `cloud-only`. Manual starts with the selected reasoning configuration. Automatic can select a named profile for a coding, database or general task. Bind roles with `/providers role <profile> <general|coding|database|vision|verification>`.

Vision requires a passed probe. Verification can use a different eligible profile. All routes enforce the current session's cloud consent. Local Only filters primary, vision and verification profiles to loopback endpoints. The activity feed records the resolved provider, model and role.

Automatic selection uses capabilities and role preferences. Cost-ranked routing, benchmark-based ranking and provider failover are pending.
