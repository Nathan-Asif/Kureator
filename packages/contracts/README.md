# Shared Contracts (`packages/contracts`)

Shared API schemas and OpenAPI 3.1 specifications (`openapi/`) used to coordinate changes between `services/api` and `apps/web`.

## Files

- `openapi/kureator-api-v1.yaml` — OpenAPI 3.1 specification for `/api/v1/health` (implemented) and initial Media, Jobs, Highlights, and Clips contracts (contract-only for M1+).

Update contracts here before implementing cross-module integrations.
