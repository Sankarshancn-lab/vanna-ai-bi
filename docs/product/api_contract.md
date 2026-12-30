# MetricLoom BI - API Integration Contract



## Architecture



- React and TypeScript frontend.

- FastAPI REST API.

- Existing Python business analytics modules.

- Existing Vanna AI query service.

- Existing SQL security enforcement.

- SQLite business database.



## API Conventions



- Base path: /api/v1

- Request and response format: JSON.

- Pydantic request and response models.

- Consistent error response structure.

- Request identifiers for diagnostics.

- Versioned API contracts.



## Core Endpoints



| Method | Endpoint | Purpose |

|---|---|---|

| GET | /api/v1/health | Application health |

| GET | /api/v1/readiness | Dependency readiness |

| GET | /api/v1/metadata | Dataset metadata |

| GET | /api/v1/filters | Available filters |

| GET | /api/v1/analytics/overview | Executive KPIs |

| GET | /api/v1/analytics/sales | Sales analytics |

| GET | /api/v1/analytics/profitability | Profit analytics |

| GET | /api/v1/analytics/products | Product analytics |

| GET | /api/v1/analytics/customers | Customer analytics |

| GET | /api/v1/analytics/geography | Regional analytics |

| GET | /api/v1/analytics/operations | Operational analytics |

| POST | /api/v1/analyst/query | Natural-language queries |

| GET | /api/v1/history | Query history |

| POST | /api/v1/reports | Save reports |

| POST | /api/v1/exports | Export results |



## AI Query Requirements



- Reuse the existing QueryService.

- Maximum question length: 500 characters.

- Maximum returned rows: 1000.

- Preserve read-only SQL validation.

- Return generated SQL.

- Return column names and result rows.

- Return truncation status.

- Return generation and execution timings.

- Recommend compatible visualization types.

- Do not expose database rows to the LLM during SQL generation.



## Business Analytics



- Calculate metrics directly from SQLite.

- Use parameterized business filters.

- Distinguish unique orders from order lines.

- Support date, category, region and segment filters.

- Return explicit metric units.

- Handle empty results and zero denominators.



## Error Handling



- 400: Invalid business request.

- 401: Authentication required.

- 403: Access denied.

- 422: Request validation failed.

- 429: Rate limit exceeded.

- 500: Unexpected application failure.

- 503: Required dependency unavailable.



## Security



- Server-side authentication and authorization.

- Restricted CORS configuration.

- No credentials exposed to the frontend.

- No unrestricted SQL execution endpoint.

- JSON-safe result serialization.

- Response-size limits.

- Controlled AI request concurrency.

- Sanitized errors.

- Audit logging.



## Acceptance Criteria



- Existing backend functionality is preserved.

- API response schemas are validated.

- Dashboard calculations match database references.

- Unsafe SQL remains rejected.

- Existing 259 backend tests continue to pass.

- API integration tests cover success and failure cases.
