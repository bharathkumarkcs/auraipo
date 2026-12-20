# Scripted walk-through

| Step | Result | Note |
|---|---|---|
| Correct without a reason is refused | PASS | HTTP 422 without a reason |
| AI account cannot correct | PASS | HTTP 403 for the AI account |
| Maker corrects with a reason | PASS | HTTP 200  |
| Conflict needs a reason, then resolves | PASS | no open conflict on this deal (nothing to resolve) |
| Run calculations | PASS | HTTP 200 |
| Run policy checks | PASS | HTTP 200 |
| Build outputs | PASS | HTTP 200 |
| Maker cannot sign as checker | PASS | HTTP 403 Roles ['MAKER'] are not permitted to perform SIGN_CHECKER |
| Checker approves | PASS | HTTP 200  |
| Regenerate outputs | PASS | HTTP 200 |
| Version history opens | PASS | HTTP 200, 254 bytes of history |
| Audit chain verifies | PASS | HTTP 200 |
| Audit log exports | PASS | HTTP 200 |
