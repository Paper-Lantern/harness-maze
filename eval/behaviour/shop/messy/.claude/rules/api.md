---
paths: api/**
---
- Every endpoint must validate its input.
- Never return raw database errors to the client, since they leak table names.
- Use the shared `api/errors.ts` helper.
- Run `npm run test:api` after any change.
- Always run the full test suite before committing.
