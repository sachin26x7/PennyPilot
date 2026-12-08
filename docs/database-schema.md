# Initial database schema

This is the Phase 1 logical schema. The models and migration files will be
implemented in the corresponding Django phase. Relationships to users use
`settings.AUTH_USER_MODEL`, rather than importing Django's default user model
directly.

## Entity relationship overview

```text
User 1 ───── 1 UserProfile
User 1 ───── * Expense
User 1 ───── * MonthlyBudget
MonthlyBudget 1 ───── * CategoryBudget
```

`CategoryBudget` belongs to exactly one `MonthlyBudget`; it does not duplicate
the user or month. The monthly budget's user ownership is the access-control
root for its category budgets.

## Shared category keys

The initial controlled set is:

| Key | Display label |
| --- | --- |
| `food` | Food & Dining |
| `transportation` | Transportation |
| `housing` | Housing |
| `utilities` | Utilities |
| `healthcare` | Healthcare |
| `shopping` | Shopping |
| `entertainment` | Entertainment |
| `education` | Education |
| `travel` | Travel |
| `personal_care` | Personal Care |
| `other` | Other |

Persist stable keys, not display labels. Expense validation and category
budgets must use the same set. Adding or renaming labels must not silently
change existing stored keys.

## Shared payment method keys

The initial controlled set is `cash`, `upi`, `debit_card`, `credit_card`,
`net_banking`, `wallet`, and `other`. Persist these stable keys and provide
human-readable labels in the API/frontend.

## Tables

### Django user

Use Django's configured user model for credentials, password hashing, and
authentication. Do not copy passwords or authentication secrets into domain
tables. The user model may be Django's default initially; all foreign keys
must still target `settings.AUTH_USER_MODEL`.

### `accounts_userprofile`

One-to-one preferences associated with a user.

| Field | Type | Rules |
| --- | --- | --- |
| `id` | Primary key | Django-generated |
| `user_id` | Foreign key | Required, unique, cascade on user deletion |
| `monthly_income` | Decimal(12, 2) | Optional; if set, must be greater than or equal to zero |
| `currency` | Char(3) | Required; defaults to `INR` |
| `created_at` | DateTime | Set on creation |
| `updated_at` | DateTime | Updated on save |

The initial product displays INR. Currency is stored explicitly to avoid
assuming that a display preference is interchangeable with an amount.

### `expenses_expense`

An individual expense owned by one user.

| Field | Type | Rules |
| --- | --- | --- |
| `id` | Primary key | Django-generated |
| `user_id` | Foreign key | Required, cascade on user deletion |
| `title` | Char(160) | Required, trimmed, non-empty |
| `amount` | Decimal(12, 2) | Required, greater than zero |
| `category` | Char(32) | Required, one of the shared category keys |
| `expense_date` | Date | Required |
| `payment_method` | Char(24) | Required, validated against controlled payment method keys |
| `description` | Text | Optional, blank allowed |
| `merchant_name` | Char(160) | Optional, blank allowed |
| `created_at` | DateTime | Set on creation |
| `updated_at` | DateTime | Updated on save |

The initial schema has no recurring-expense table: recurring patterns are
analytical findings over actual expense records, not generated transactions.

### `budgets_monthlybudget`

The user's overall limit for one calendar month.

| Field | Type | Rules |
| --- | --- | --- |
| `id` | Primary key | Django-generated |
| `user_id` | Foreign key | Required, cascade on user deletion |
| `year` | Positive small integer | Required; valid calendar year |
| `month` | Positive small integer | Required, from 1 through 12 |
| `amount` | Decimal(12, 2) | Required, greater than zero |
| `created_at` | DateTime | Set on creation |
| `updated_at` | DateTime | Updated on save |

Database uniqueness: `(user_id, year, month)`. A user can have at most one
overall monthly budget for a calendar month.

### `budgets_categorybudget`

A category-specific limit nested under the corresponding monthly budget.

| Field | Type | Rules |
| --- | --- | --- |
| `id` | Primary key | Django-generated |
| `monthly_budget_id` | Foreign key | Required, cascade on monthly budget deletion |
| `category` | Char(32) | Required, one of the shared category keys |
| `amount` | Decimal(12, 2) | Required, greater than zero |
| `created_at` | DateTime | Set on creation |
| `updated_at` | DateTime | Updated on save |

Database uniqueness: `(monthly_budget_id, category)`. Category budgets are
optional and do not have to sum to the overall monthly budget. Any alerts at
80% or 100% are derived from actual expense totals and these limits; alert
state is not persisted in this initial schema.

## Constraints and indexes

- Add a database check that `expenses_expense.amount > 0`.
- Add a database check that `budgets_monthlybudget.amount > 0`.
- Add a database check that `budgets_categorybudget.amount > 0`.
- Add a database check that month is in the range 1–12.
- Enforce profile and budget uniqueness at the database level, not only in
  serializers.
- Index expenses by `(user_id, expense_date)` for date-range dashboards and
  transaction history.
- Index expenses by `(user_id, category, expense_date)` for category summaries.
- Index expenses by `(user_id, payment_method, expense_date)` for filtered
  transaction queries.
- The unique monthly and category budget constraints also provide useful
  lookup indexes for their respective keys.

## Data ownership and deletion

All expense queries and mutations must be scoped by the authenticated user,
including detail lookups. Monthly budgets are similarly user-scoped.
Category-budget access must be checked through its parent monthly budget and
that budget's owner. User deletion cascades to profile, expenses, and budgets;
deleting a monthly budget cascades to its category budgets.

## Deliberately deferred

This initial schema does not persist AI prompts or provider responses, cache
insight text, create synthetic/recurring expenses, store report files, or
persist assistant conversation history. Those features should only add tables
if implementation requirements demonstrate a clear need, with user ownership
and data-retention behavior defined first.
