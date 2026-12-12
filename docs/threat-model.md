# Threat model

## Assets

- Operational records and incident history.
- Pipeline artifacts and replay requests.
- The ability to create tickets or trigger a replay.
- Audit integrity and actor accountability.

## Threats and controls

| Threat | Control in this demo |
| --- | --- |
| Retrieved incident text contains an instruction | Retrieved content is labeled untrusted; it never changes the tool plan or scopes. |
| Viewer attempts a write tool | Role scope is checked inside the gateway. |
| Operator attempts a replay | Replay requires both the replay scope and human approval. |
| Duplicate replay | Every replay request carries an idempotency key. |
| Tool outage | The tool failure is recorded and the run stops or returns partial evidence safely. |
| Hidden action | Every call, policy decision, result, and approval is persisted in ordered audit events. |
| Over-broad inputs | Tool schemas constrain the expected fields; handlers also validate bounded values. |

## Remaining production work

Replace synthetic data adapters with authenticated integrations, bind actor identity to SSO claims, encrypt and restrict audit storage, add redaction, add rate limits, and require a second-person approval for critical operations.
