# Kaarigar Hub

Kaarigar Hub is a Django REST Framework and React marketplace for handmade goods.

## Stack

- Backend: Django, Django REST Framework, SQLite locally or PostgreSQL in production
- Frontend: React and Vite
- Authentication: JWT access tokens, HttpOnly refresh cookies and Google sign-in
- Payments: Razorpay Standard Checkout in Test Mode

## Local Setup

### Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver 127.0.0.1:8001
```

Set `DJANGO_SECRET_KEY` in `backend/.env`. Start with a development-only secret and never commit `.env`.

### Frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

The frontend runs at `http://localhost:5173` and the API at `http://127.0.0.1:8001`.
`VITE_API_BASE_URL` is optional locally because Vite proxies `/api` to port 8001.

Set `VITE_API_BASE_URL` only when the frontend and backend use separate origins.

## Tests

### Backend

```powershell
cd backend
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe manage.py test
```

### Frontend

```powershell
cd frontend
npm test
npm run lint
npm run build
```

Frontend tests use Vitest and Testing Library for focused route, authentication and customization flows.

## Backend Environment

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required Django signing secret |
| `DJANGO_ENVIRONMENT` | `development` or `production` |
| `DJANGO_DEBUG` | Enables debug mode; keep false in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names |
| `CORS_ALLOWED_ORIGINS` | Comma-separated frontend origins |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS frontend origins |
| `DJANGO_SECURE_SSL_REDIRECT` | Redirect HTTP traffic to HTTPS |
| `DJANGO_SESSION_COOKIE_SECURE` | Mark the Django session cookie secure |
| `DJANGO_CSRF_COOKIE_SECURE` | Mark the CSRF cookie secure |
| `DJANGO_SECURE_COOKIES` | Mark refresh and remember cookies secure |
| `DJANGO_SECURE_HSTS_SECONDS` | HSTS duration, for example `31536000` |
| `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS` | Enable HSTS subdomains only when all subdomains support HTTPS |
| `DJANGO_SECURE_HSTS_PRELOAD` | Enable HSTS preload only after all preload requirements are met |
| `DATABASE_URL` | Optional PostgreSQL URL; SQLite is used when omitted |
| `DJANGO_EMAIL_BACKEND` | Email backend class |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID |
| `RAZORPAY_KEY_ID` | Razorpay test/live key ID |
| `RAZORPAY_KEY_SECRET` | Razorpay test/live secret |
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay webhook signing secret |
| `RAZORPAY_TEST_MODE` | Keep `true` until Test Mode verification is complete |
| `RAZORPAY_ROUTE_ENABLED` | Keep `false`; Route is not implemented |
| `MARKETPLACE_COMMISSION_PERCENT` | Marketplace commission; default `10` |

Do not place provider secrets in `VITE_*` variables.

### Database

Local development uses `backend/db.sqlite3`. PostgreSQL can be selected with a URL such as:

```text
DATABASE_URL=postgresql://user:password@host:5432/kaarigar
```

Install PostgreSQL dependencies and run migrations in the deployment environment.

### Static and Media Files

WhiteNoise serves collected static files. Run:

```powershell
python manage.py collectstatic --noinput
```

Uploaded product and artisan images remain in `backend/media/`. In production, mount persistent storage or use an external object-storage backend.

## Main API Areas

- `/api/users/`: registration, profile, authentication, wishlist, cart and custom requests
- `/api/products/`: categories and product browsing/management
- `/api/payments/orders/`: checkout and buyer order history
- `/api/payments/verify/`: Razorpay payment signature verification
- `/api/payments/webhook/`: signed Razorpay webhook endpoint
- `/api/payments/artisan/orders/`: artisan-owned order management
- `/api/payments/artisan/payouts/`: simulated artisan payout history
- `/api/admin/dashboard/`: staff-protected dashboard monitoring

The admin refund endpoint is staff-only and can call Razorpay. Never test it against live credentials without explicit authorization.

## Razorpay Test Mode

Use test keys and configure the webhook secret. The webhook URL must be HTTPS in a deployed environment:

```text
https://your-domain.example/api/payments/webhook/
```

Configure the same raw-body HMAC webhook secret in `RAZORPAY_WEBHOOK_SECRET`. The application verifies `X-Razorpay-Signature` and deduplicates events using `X-Razorpay-Event-Id`.

## Deployment

1. Set all required environment variables.
2. Set `DJANGO_ENVIRONMENT=production` and `DJANGO_DEBUG=false`.
3. Set an HTTPS public domain in `DJANGO_ALLOWED_HOSTS`.
4. Set frontend and CSRF origins.
5. Use PostgreSQL and persistent media storage.
6. Run migrations and collectstatic.
7. Serve the backend behind HTTPS with a WSGI server.
8. Configure Razorpay webhook delivery only after Test Mode verification.

Example backend process command:

```text
gunicorn config.wsgi:application --chdir backend --bind 0.0.0.0:$PORT
```

Do not enable live Razorpay credentials or real payouts/refunds until they are explicitly authorized.

## Security Checklist

- Keep `DJANGO_SECRET_KEY`, Razorpay secrets, webhook secrets and email credentials outside source control.
- Use HTTPS and set `DJANGO_SECURE_SSL_REDIRECT=true`, secure cookies and HSTS only after the domain is ready.
- Configure `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` for the deployed domains.
- Configure Google OAuth authorized JavaScript origins and redirect domains.
- Configure Razorpay webhook URLs only for Test Mode until external verification is complete.
- Use persistent PostgreSQL and persistent/object-storage media in production.
- Verify uploaded content types and keep upload size limits enabled.
- Review DRF throttle logs and adjust scoped limits if legitimate traffic is blocked.

## Known Limitations

- Browser-based Google, Razorpay and live webhook flows require external credentials and manual verification.
- Password reset email delivery uses Django email settings and is not a simulated frontend success.
- No real payouts or refunds are initiated by the simulated payout workflow.
- Separate-origin deployments require both CORS/CSRF configuration and matching `VITE_API_BASE_URL` values.

