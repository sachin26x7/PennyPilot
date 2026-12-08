# Authentication API (Phase 2)

All endpoints are rooted at `/api/auth/`. Protected endpoints require the
header `Authorization: Bearer <access-token>`.

## Register

`POST /api/auth/register/`

```json
{
  "username": "alex",
  "email": "alex@example.com",
  "password": "a-strong-password",
  "first_name": "Alex",
  "last_name": "Reed"
}
```

Returns `201 Created` with a verification message and the normalized email.
The account remains inactive until its email is verified; passwords are
checked against Django's configured validators and stored using Django's
password hashers.

## Email verification

- `POST /api/auth/verify-email/` accepts `email` and a six-digit `code`.
  A successful verification activates the account and returns the user and
  access/refresh JWTs.
- `POST /api/auth/resend-verification/` accepts an `email` and returns a
  generic response. Resends are limited to one per minute per account and
  three per hour per IP.

Codes expire after 10 minutes, are stored hashed, and allow at most five
verification attempts. Login is unavailable until verification succeeds.
Email delivery uses the configured Django email backend; local development
prints the code in the backend terminal unless SMTP is configured.

## Login and refresh

- `POST /api/auth/login/` accepts `username` and `password`, returns access and
  refresh tokens.
- `POST /api/auth/token/refresh/` accepts `refresh`, returns a new access
  token and a rotated refresh token.

Access tokens expire after 15 minutes. Refresh tokens expire after one day and
are rotated and blacklisted after refresh.

## Password reset

- `POST /api/auth/password-reset/` accepts an `email` and always returns the
  same generic `200` response to avoid revealing whether an account exists.
- `POST /api/auth/password-reset/confirm/` accepts `uid`, `token`, and
  `new_password`. The link is single-use, and successful reset invalidates the
  account's outstanding refresh tokens.

The local default uses Django's console email backend: copy the reset URL from
the backend terminal. To send actual email, configure SMTP using
`DJANGO_EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS` or
`EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and
`DJANGO_DEFAULT_FROM_EMAIL` in `backend/.env`. Set `FRONTEND_URL` to the
frontend origin used in the reset link.

## Current user profile

- `GET /api/auth/me/` returns the authenticated user and profile.
- `PATCH /api/auth/me/` updates `username`, `email`, `first_name`,
  `last_name`, `monthly_income`, and/or `currency`.

Only INR is currently supported. `monthly_income` must be zero or greater.

## Logout

`POST /api/auth/logout/` requires an access token and a JSON `refresh` token.
The refresh token must belong to the authenticated user; it is blacklisted on
success (`204 No Content`).

## Expenses (Phase 3)

All expense endpoints require authentication. Records are always scoped to
the current user; clients cannot choose or change an expense owner.

- `GET /api/expenses/` lists the current user's expenses, newest date first.
- `POST /api/expenses/` creates an expense.
- `GET /api/expenses/{id}/` retrieves one of the current user's expenses.
- `PUT /api/expenses/{id}/` replaces an expense.
- `PATCH /api/expenses/{id}/` updates selected expense fields.
- `DELETE /api/expenses/{id}/` deletes an expense.
- `GET /api/categories/` returns supported category and payment method keys
  with display labels.

Expense create/update fields are `title`, `amount`, `category`,
`expense_date` (`YYYY-MM-DD`), `payment_method`, and optional `description`
and `merchant_name`. Amounts must be positive decimals. Category and payment
method must use keys returned by `/api/categories/`.

The list endpoint supports `search` (title, description, or merchant),
`category`, `payment_method`, `date_from`, `date_to`, and `ordering` (`date`,
`-date`, `amount`, or `-amount`). Date ranges are inclusive. Invalid filter
values and reversed date ranges return `400`. Results use page-number
pagination with 25 records by default; `page` selects a page and `page_size`
can be set up to 100. Pagination responses contain `count`, `next`, `previous`,
and `results`.

## Budgets (Phase 4)

All budget endpoints require authentication. Monthly budgets and all nested
category budgets are scoped through the authenticated user's monthly budget.

- `GET /api/budgets/` lists monthly budgets, newest period first.
- `POST /api/budgets/` creates a monthly budget from `year`, `month`, and
  positive decimal `amount`.
- `GET /api/budgets/{id}/` retrieves one monthly budget.
- `PUT /api/budgets/{id}/` replaces its period and amount.
- `PATCH /api/budgets/{id}/` updates selected fields.
- `DELETE /api/budgets/{id}/` deletes the budget and its category budgets.
- `GET /api/budgets/{id}/categories/` lists category budgets for that month.
- `POST /api/budgets/{id}/categories/` creates one with `category` and
  positive decimal `amount`.
- `GET`, `PUT`, `PATCH`, and `DELETE` on
  `/api/budgets/{id}/categories/{category_budget_id}/` access or manage a
  category budget nested under that owned monthly budget.

Only one monthly budget per user and calendar month is allowed. Only one
budget for each category within a month is allowed. Unknown categories and
invalid months or amounts return `400`; another user's monthly or category
budget appears as `404`.

Monthly budgets and category budgets include a `summary` calculated from the
authenticated user's actual expenses dated in that calendar month. It contains
`spent`, `remaining` (which can be negative when over budget),
`utilization_percent`, and `alert`. Alert values are `on_track` below 80%,
`warning` from 80% up to but not including 100%, and `exceeded` at or above
100%. These values are recalculated from database expenses on each request;
they are not persisted or generated by AI.

## Dashboard analytics (Phase 6)

`GET /api/analytics/dashboard/` requires authentication. Optional `year` and
`month` query parameters select the reporting month; when omitted, the API
uses the current date in the configured application timezone. Invalid periods
return `400`.

The response contains the selected month's actual expense total, monthly and
category budgets (when configured), budget remaining and utilization,
income/savings when income is provided, a comparison with the previous month,
category totals, a six-month spending trend, and up to five recent
transactions. Unavailable budget or income values are `null`; zero-spend
periods remain zero. All figures are calculated from the authenticated user's
database records. A previous-month percentage is `null` when the previous
month had no expenses.

## Error behavior and limits

Validation errors return `400`; missing or invalid credentials return `401`;
anonymous endpoints are limited to 30 requests per minute and authenticated
requests to 120 requests per minute. Limits are configurable through DRF
settings. Do not send access or refresh tokens to logs or third-party services.
