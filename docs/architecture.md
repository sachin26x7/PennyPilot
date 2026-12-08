# Project architecture

## Phase 1 objective

Define the application boundaries and the initial persistent data model before
building APIs or user interfaces. Phase 1 documented the boundaries and schema;
Phases 2–4 implemented the backend foundation and finance APIs. Phase 5 has
implemented the responsive React foundation, authentication flows, and profile
settings. Phase 6 adds expense management UI and dashboard analytics based on
the authenticated user's database records.

## Planned repository layout

```text
backend/
  config/          Django project configuration and root URL configuration
  accounts/        User profile and authentication
  expenses/        Expense records and shared category definitions
  budgets/         Monthly and category budget records
  analytics/       Database-backed financial calculations
  ai_insights/     LLM provider adapter, prompt construction, and validation
  reports/         Monthly report and export orchestration
frontend/
  src/
    api/           Shared Axios client and API configuration
    auth/          Session state and authentication context
    components/    Shared UI components and application shell
    pages/         Landing, authentication, workspace, and profile pages
docs/
  architecture.md
  database-schema.md
```

Each Django app owns its domain models and validation. Views will stay thin:
request parsing and permission enforcement belong at the API boundary, while
financial calculations and provider interactions belong in services. Apps may
depend on shared domain definitions, but AI and report code must not become
alternate sources of financial truth.

## Data flow and trust boundaries

1. The authenticated request identifies the owner. Every user-owned query is
   scoped to that user on the server; a client-supplied record ID never grants
   access.
2. Serializers validate incoming values before domain services persist or
   calculate them.
3. Analytics calculates totals, comparisons, and budget utilization from the
   authenticated user's database records using exact decimal arithmetic.
4. The AI integration receives only the minimum calculated, non-identifying
   context needed to explain results. Its output is validated and treated as
   explanatory text, never as a source of transaction facts.
5. The React application consumes the API through a centralized Axios client.
   Authentication secrets and LLM credentials remain server-side.

## Technical decisions

- **Django + Django REST Framework:** a modular API with ORM constraints,
  serializer validation, and explicit permission checks.
- **Django's configured user model:** use `settings.AUTH_USER_MODEL` in
  relationships from the beginning, so changing the user implementation later
  does not require rewriting domain relationships.
- **SQLite for development:** no database-specific SQL in the domain layer;
  schema changes are represented by Django migrations.
- **Decimal money values:** store rupee amounts as fixed-precision decimals,
  not binary floating-point values.
- **Controlled categories:** keep one validated category key set shared by
  expenses and category budgets. This phase does not add user-defined
  categories.
- **AI provider adapter:** provider selection and credentials are
  configuration, while prompt construction and output validation stay in the
  `ai_insights` domain.
- **Frontend separation:** React Router owns navigation, feature components
  own page behavior, and shared services own HTTP communication. Plain CSS,
  Recharts, and Lucide React remain the planned presentation tools.

## Planned app responsibilities

| App | Owns |
| --- | --- |
| `accounts` | User profile preferences; registration and token flows in the API phase |
| `expenses` | Expense persistence, category definitions, and expense CRUD |
| `budgets` | Monthly budget persistence and utilization/alert rules |
| `analytics` | User-scoped totals, comparisons, category breakdowns, and trends |
| `ai_insights` | Categorization fallback/provider integration, insight explanations, assistant orchestration |
| `reports` | Monthly report composition and CSV/PDF export |

Financial facts are calculated in `analytics` and supplied to AI and reports;
those consumers must not independently derive conflicting totals.

## Phase 6 verification

The Phase 1 data model is implemented by Django models and initial migrations.
Backend verification uses Django system checks and account, expense, and
budget tests, plus analytics tests for user isolation and calculated financial
facts. Frontend verification uses the production build, Oxlint, and browser
checks for authentication, responsive layout, and real API flows. Setup
instructions are in the root README.
