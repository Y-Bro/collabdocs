# CollabDocs

The backend API for a collaborative document platform: users create workspaces, invite collaborators, write versioned documents, leave threaded comments and tag documents. A simplified, API-only Notion built with Django REST Framework and PostgreSQL.

**Demo video:** [Watch on Google Drive](https://drive.google.com/file/d/1o8y8shQsMr_3dFHSjcTvPUcbumLaOCTc/view?usp=drive_link)

## Setup

Requires Python 3.12+ and PostgreSQL.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Create the database

With a local PostgreSQL:

```bash
psql -U postgres -c "CREATE ROLE collabdocs LOGIN CREATEDB PASSWORD 'change-me';"
psql -U postgres -c "CREATE DATABASE collabdocs OWNER collabdocs;"
```

Or in a container:

```bash
docker run --name collabdocs-db -p 5432:5432 -d \
  -e POSTGRES_USER=collabdocs -e POSTGRES_PASSWORD=change-me -e POSTGRES_DB=collabdocs \
  postgres:17
```

Then put the same password in `.env`, and set `SECRET_KEY` to any long random string.

| Variable | Meaning |
|----------|---------|
| `SECRET_KEY` | Django secret key |
| `DEBUG` | `True` for local development (also enables the rollback demo header) |
| `ALLOWED_HOSTS` | Comma-separated host names |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection |

## Apply migrations

```bash
python manage.py migrate
```

## Run the server

```bash
python manage.py runserver
```

The API is now available at `http://127.0.0.1:8000/api/`. Every request is logged to the console by the custom middleware:

```
[request] POST /api/documents/ 201 24.18ms
```

## Test with Postman

Import [`postman_collection.json`](postman_collection.json) and run the folders from top to bottom (later requests use ids saved by earlier ones). From the command line:

```bash
npx newman run postman_collection.json
```

## Endpoints

Keep the trailing slash on every URL.

### Users

| Method | URL | Description |
|--------|-----|-------------|
| `POST` | `/api/users/` | Create a user |
| `GET` | `/api/users/{id}/` | Get a user |

```bash
curl -X POST http://127.0.0.1:8000/api/users/ \
  -H "Content-Type: application/json" \
  -d '{"first_name": "Asha", "last_name": "Rao", "email": "asha@example.com", "phone": "+919876543210"}'
```

### Workspaces

| Method | URL | Description |
|--------|-----|-------------|
| `POST` | `/api/workspaces/` | Create a workspace; the owner is added as `admin` in the same transaction |
| `GET` | `/api/workspaces/{id}/` | Get a workspace with `member_count` |
| `POST` | `/api/workspaces/{id}/members/` | Add a member: `{"user": "<id>", "role": "admin\|editor\|viewer"}` |
| `GET` | `/api/workspaces/{id}/members/` | List members and their roles |
| `GET` | `/api/workspaces/{id}/summary/` | Document, member and comment counts |

```bash
curl -X POST http://127.0.0.1:8000/api/workspaces/ \
  -H "Content-Type: application/json" \
  -d '{"name": "Engineering", "owner": "<user-id>"}'
```

### Documents

| Method | URL | Description |
|--------|-----|-------------|
| `POST` | `/api/documents/` | Create a document and version 1 |
| `PUT` | `/api/documents/{id}/` | Update a document; saves a new version |
| `GET` | `/api/documents/` | List documents (filters below) |
| `GET` | `/api/documents/{id}/versions/` | All versions in order |
| `GET` | `/api/documents/{id}/stats/` | Version, comment and contributor counts |
| `POST` | `/api/documents/{id}/tags/` | Add tags: `{"tag_ids": ["<id>"]}` |

| Filter | Example |
|--------|---------|
| `workspace` | `?workspace=<id>` |
| `status` | `?status=draft,published` |
| `tag` | `?tag=python` |
| `search` | `?search=design` (title or content) |

```bash
curl -X POST http://127.0.0.1:8000/api/documents/ \
  -H "Content-Type: application/json" \
  -d '{"title": "API design", "content": "First draft", "workspace": "<workspace-id>", "created_by": "<user-id>"}'

curl -X PUT http://127.0.0.1:8000/api/documents/<document-id>/ \
  -H "Content-Type: application/json" \
  -d '{"title": "API design", "content": "Second draft", "status": "published", "saved_by": "<user-id>"}'
```

### Comments

| Method | URL | Description |
|--------|-----|-------------|
| `POST` | `/api/comments/` | Add a comment, or a reply by sending `parent` |
| `GET` | `/api/comments/?document={id}` | Threaded comments for a document |

```bash
curl -X POST http://127.0.0.1:8000/api/comments/ \
  -H "Content-Type: application/json" \
  -d '{"document": "<document-id>", "author": "<user-id>", "content": "Looks good", "parent": null}'
```

### Tags and audit logs

| Method | URL | Description |
|--------|-----|-------------|
| `POST` | `/api/tags/` | Create a tag |
| `GET` | `/api/audit-logs/` | Audit logs; filter with `actor`, `start_date`, `end_date` (`YYYY-MM-DD`, UTC, inclusive) |

```bash
curl "http://127.0.0.1:8000/api/audit-logs/?actor=<user-id>&start_date=2026-12-01&end_date=2026-12-31"
```

## Responses

| Shape | Used for |
|-------|----------|
| `{"message": "...", "data": ...}` | success (`2xx`) |
| `{"error": "..."}` | failure |

| Status | When |
|--------|------|
| `200` / `201` | Read or updated / created |
| `400` | Missing or invalid fields, malformed id or date |
| `403` | A viewer or non-member tries to create or edit a document |
| `404` | No such record |
| `409` | Duplicate user email or phone, tag name, or workspace member |

## Design notes

- **No login:** the brief has no authentication, so the acting user's id is sent in the body (`owner`, `created_by`, `saved_by`, `author`).
- **Roles:** only `admin` and `editor` members can write documents. Viewers can read and comment.
- **Transactions:** workspace + admin member, and document + audit log + version, are each saved inside one `transaction.atomic()` block.
- **Version numbers:** computed as `document.versions.count() + 1`. The document row is locked with `select_for_update()` so two saves at once cannot get the same number, and a unique constraint backs it up.
- **Audit signal:** Django sets `instance._state.adding` to `False` before `post_save` fires, so `pre_save` records its value and `post_save` reads it.
- **409 instead of 400:** DRF's automatic uniqueness validators are switched off, and the database's `IntegrityError` is caught and returned as `409`.
- **Query optimisation:** `select_related` for nested users and workspaces, `prefetch_related` for tags, `values_list` where only ids are needed, `annotate`/`aggregate` with `Count(distinct=True)` for counts, and one query for a whole comment thread.

### Seeing a rollback

With `DEBUG=True`, send the header `X-Simulate-Failure: true` when creating a workspace, or creating or updating a document. The request fails *after* the rows are written but inside the transaction, so nothing is saved:

```bash
curl -i -X POST http://127.0.0.1:8000/api/workspaces/ \
  -H "Content-Type: application/json" -H "X-Simulate-Failure: true" \
  -d '{"name": "Should not exist", "owner": "<user-id>"}'
```

## Project structure

```
config/               Django settings and root URLs
collab/
  models.py           The 8 models
  serializers.py      Serializers and validation
  views/              One ViewSet per resource
  api.py              Response envelope, error handling, query parameters
  signals.py          AuditLog on Document save
  middleware.py       Request logging
  migrations/
postman_collection.json
```
