# Diagramme physique de déploiement

```mermaid
flowchart LR
    subgraph client["Poste étudiant / enseignant"]
        browser["Navigateur"]
    end

    subgraph frontend_host["Hébergement statique Frontend"]
        vite["React / Vite"]
        pages["Pages React"]
        browser -->|"Application chargée via HTTPS"| vite
        vite --> pages
    end

    subgraph render["Backend - Render"]
        fastapi["FastAPI"]
        routes["Routes"]
        auth["Auth / RBAC"]
        security["JWT / Argon2id"]
        services["Services"]
        repositories["Repositories"]
        sqlalchemy["SQLAlchemy"]
        health["GET /health / GET /api/health"]
        alembic["Alembic 0001 → 0004"]

        fastapi --> routes
        routes --> auth
        auth --> security
        routes --> services
        services --> repositories
        repositories --> sqlalchemy
        alembic --> sqlalchemy
    end

    subgraph database["PostgreSQL managé (Neon / Supabase)"]
        db[("PostgreSQL")]
        sqlalchemy -->|"TLS/PostgreSQL"| db
    end

    subgraph cloud["Services externes"]
        cloudinary["Cloudinary - audio"]
        opentdb["OpenTDB"]
    end

    pages -->|"HTTPS / REST"| fastapi
    browser -->|"GET /health"| health
    services -->|"HTTPS signé"| cloudinary
    services -->|"HTTPS JSON"| opentdb

    sqlite["SQLite dev/CI/tests"] -->|"Alternative DATABASE_URL"| sqlalchemy
```

La configuration réelle utilise `DATABASE_URL` avec PostgreSQL via `psycopg` en production et SQLite pour les tests/CI/développement local. Le frontend peut cibler Render via `VITE_API_URL=https://<api>.onrender.com/api`. Les migrations physiques exécutées sont `0001_initial_schema`, `0002_harden_attempts`, `0003_audio_notifications_issues` et `0004_bilingual_single_quiz`.
