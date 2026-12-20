# ADR: structured-output repair loop is implemented in the router, not with the instructor library

Status: accepted (recorded by the integrator after P8a).
Context: Playbook P8.3 says "structured output with instructor". The P8a builder implemented the schema validation and the single repair attempt with Pydantic and the router itself, so that repair, failover and cache behave as one unit and run against recorded fixtures.
Decision: keep the in-router repair loop. `instructor` stays a declared dependency but is not imported. Annex J schemas and the one-repair-attempt rule are unchanged.
Consequences: fewer moving parts; the behaviour is covered by T-AIR tests. Revisit if provider-native structured output makes instructor worthwhile. Spec Section 6.2 and Playbook P8.3 should read "validated structured output (Pydantic) with one repair attempt".
