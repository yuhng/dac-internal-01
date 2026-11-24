# MyCareerAI database ERD

This diagram reflects the tables and declared foreign keys in the `public`
schema of `mycareerai_dev` when inspected on 2026-11-22.

```mermaid
erDiagram
    users o|--o{ documents : owns
    users ||--o{ scoring_sessions : owns
    users ||--o{ sessions : authenticates
    users ||--o{ tracker_entries : owns
    scoring_sessions o|--o| tracker_entries : tracks

    users {
        bigint id PK
        text email UK
        text password_hash
        timestamptz created_at
    }

    documents {
        text id PK
        jsonb row
        timestamptz created_at
        bigint user_id FK "nullable"
    }

    scoring_sessions {
        text id PK
        bigint user_id FK
        text document_id "no declared FK"
        text job_id
        jsonb cv
        jsonb jd
        jsonb result
        jsonb improvement "nullable"
        text title
        text company
        timestamptz created_at
    }

    sessions {
        text id_hash PK
        bigint user_id FK
        timestamptz expires_at
    }

    tracker_entries {
        text id PK
        bigint user_id FK
        text session_id FK, UK "nullable"
        text role
        text company
        text status
        timestamptz created_at
    }
```

## Relationship notes

- `documents.user_id` is nullable, so a document may have no associated user.
- `tracker_entries.session_id` is nullable and unique, so a tracker entry may
  have no scoring session, and a scoring session can be linked to at most one
  tracker entry.
- `scoring_sessions.document_id` has no declared foreign key to `documents.id`;
  that relationship is not enforced by the database.
