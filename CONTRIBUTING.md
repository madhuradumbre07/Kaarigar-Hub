# Contributing to Kaarigar Hub

## Before changing code

- Preserve existing files and uncommitted work.
- Use focused commits only after the repository owner approves staging and committing.
- Never commit `.env` files, database backups, credentials or provider secrets.
- Keep Razorpay in Test Mode and do not initiate real payments, refunds or transfers in automated tests.

## Development checks

Run the relevant backend checks:

```powershell
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Run the frontend checks:

```powershell
cd frontend
npm test
npm run lint
npm run build
```

## Pull request expectations

- Explain Django/React behavior changes in the pull request description.
- Add backend tests for API behavior, permissions and validation changes.
- Add focused frontend tests for meaningful UI behavior.
- Report external integrations as unverified unless browser/provider verification was actually performed.
