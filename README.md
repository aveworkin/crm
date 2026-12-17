# CRM — Customer Relationship Management System

A full-stack CRM application built with Python, FastAPI, PostgreSQL,
SQLAlchemy, Redis, Celery, a Jinja2-based web interface.

## Features

### Authentication and security
- User registration and login
- JWT access tokens
- Refresh token rotation and reuse detection
- CSRF protection
- Argon2 password hashing
- User-level resource isolation

### CRM modules
- Clients: create, list, update and delete
- Deals: sales pipeline, statuses and amounts
- Tasks: priorities, deadlines and reminders
- Notifications: unread count, read status and deletion

### Background processing
- Redis message broker
- Celery worker
- Celery Beat scheduler
- Automated task reminders
- Duplicate notification protection

### Web interface
- Cookie-based authenticated sessions
- Dashboard with live database statistics
- Client, deal and task management
- Notification center
- CSRF-protected forms

## Technology stack

| Component | Technology |
|---|---|
| Language | Python 3.13 |
| API framework | FastAPI |
| ORM | SQLAlchemy 2 |
| Validation | Pydantic |
| Database | PostgreSQL 17 |
| Migrations | Alembic |
| Background jobs | Celery |
| Broker and cache | Redis 7 |
| Templates | Jinja2 |
| Web sessions | Starlette SessionMiddleware |
| Password hashing | Argon2 |
| Authentication | JWT |
| Runtime | Docker Compose |
| Package manager | uv |
| Tests | pytest, pytest-asyncio, pytest-cov |

## Architecture

The backend follows a layered architecture:

    HTTP API / Web Router
            |
          Service
            |
        Repository
            |
       SQLAlchemy ORM
            |
        PostgreSQL

Background reminder processing:

    Celery Beat
         |
        Redis
         |
    Celery Worker
         |
    Reminder Service
         |
    PostgreSQL Notifications

## Project structure

    app/
      api/v1/          REST API routers
      core/            Configuration, security and database
      models/          SQLAlchemy models
      repositories/    Database access layer
      schemas/         Pydantic schemas
      services/        Business logic
      tasks/           Celery background tasks
      web/             Browser routes and dependencies
      templates/       Jinja2 templates
      static/           CSS and JavaScript

    migrations/         Alembic migrations
    tests/              Automated tests
    backups/             Local database backups (not committed)

## Requirements

- Docker Desktop
- Docker Compose v2

For local development outside Docker:

- Python 3.13
- uv

## Configuration

Create the local environment file:

    cp .env.example .env

Generate two independent random secrets:

    openssl rand -hex 32
    openssl rand -hex 32

Put the generated values into `.env`:

    JWT_SECRET_KEY=your_generated_jwt_secret
    CSRF_SECRET_KEY=your_generated_csrf_secret

Never commit `.env` or share its contents.

The example configuration is intended for local development.
For production, use strong unique secrets, HTTPS, secure cookies,
restricted database access and managed secret storage.

Docker Compose overrides the database and Redis URLs with internal
service addresses:

- PostgreSQL: db:5432
- Redis broker: redis:6379/0
- Celery results: redis:6379/1

## Run with Docker

Build and start all services:

    docker compose up -d --build

Check service status:

    docker compose ps

The Compose stack contains:

| Service | Purpose |
|---|---|
| db | PostgreSQL |
| redis | Redis |
| migrate | Alembic migrations |
| web | FastAPI application |
| worker | Celery task worker |
| beat | Periodic task scheduler |

Open the application:

    http://127.0.0.1:8000/login

API documentation:

    http://127.0.0.1:8000/docs

Health endpoint:

    http://127.0.0.1:8000/health

To inspect logs:

    docker compose logs -f web
    docker compose logs -f worker
    docker compose logs -f beat

To stop the application without deleting persistent data:

    docker compose down

Do not use `docker compose down -v` unless you intentionally want
to remove database and Redis volumes.

## Initial user registration

Register the first account through the API:

    POST /api/v1/users/

Example JSON:

    {
      "email": "admin@example.com",
      "password": "replace-with-a-strong-password"
    }

Then sign in through the web login page.

The web interface does not expose a public registration form.

## REST API

Base path: `/api/v1`

| Resource | Methods |
|---|---|
| Users | POST /users/ |
| Authentication | POST /auth/login |
| Authentication | POST /auth/refresh |
| Authentication | POST /auth/logout |
| Current user | GET /auth/me |
| Clients | GET, POST /clients/ |
| Client details | GET, PATCH, DELETE /clients/{id} |
| Deals | GET, POST /deals/ |
| Deal details | GET, PATCH, DELETE /deals/{id} |
| Tasks | GET, POST /tasks/ |
| Task details | GET, PATCH, DELETE /tasks/{id} |
| Notifications | GET /notifications/ |
| Unread count | GET /notifications/unread-count |
| Mark all read | PATCH /notifications/read-all |
| Mark one read | PATCH /notifications/{id}/read |
| Delete notification | DELETE /notifications/{id} |

All protected API resources are scoped to the authenticated user.

## Automated reminders

Celery Beat schedules reminder processing every 60 seconds.

The worker:
1. Finds due tasks that have not been marked as sent.
2. Creates a notification for the task owner.
3. Marks the reminder as sent.
4. Commits the transaction.

A database uniqueness constraint prevents duplicate notifications
for the same task and reminder time.

## Database migrations

Docker Compose runs:

    alembic upgrade head

through the `migrate` service before starting the application,
worker and scheduler.

To inspect migration status:

    docker compose run --rm migrate current
    docker compose run --rm migrate history

## Tests

Run the full test suite locally:

    uv run python -m pytest -v

Coverage is configured with an 85% minimum threshold.

The last recorded full test run during development:
- 82 tests passed
- 89.21% total coverage

The test configuration uses a separate `crm_test` database.
Never point tests at the production or development database.

## Database backup

Create a PostgreSQL custom-format backup:

    mkdir -p backups

    docker compose exec -T db \
      pg_dump -U crm -d crm -Fc \
      > backups/crm_backup.dump

Check the archive:

    pg_restore --list backups/crm_backup.dump

Backups are excluded from Git.

Store additional copies outside the machine hosting the database.
Test restore procedures before relying on a backup in production.

## Development

Install dependencies:

    uv sync --dev

Run the API locally:

    uv run uvicorn app.main:app --reload

Run tests:

    uv run python -m pytest -v

Run Celery worker locally:

    uv run celery -A app.core.celery_app:celery_app worker \
      --loglevel=INFO --pool=solo

Run Celery Beat locally:

    uv run celery -A app.core.celery_app:celery_app beat \
      --loglevel=INFO

When running services locally, configure `.env` with host-accessible
database and Redis URLs.

## Production considerations

Before exposing the application publicly:

- Set secure, unique JWT and CSRF secrets.
- Enable secure cookies behind HTTPS.
- Replace development database credentials.
- Restrict PostgreSQL and Redis to private networks.
- Configure TLS through a reverse proxy.
- Add a tested backup retention policy.
- Monitor application and Celery logs.
- Review session lifetime and authentication policies.
- Test database restore and disaster recovery.
- Add CI/CD and deployment automation.

This repository is a development CRM MVP and requires production
hardening before public deployment.
