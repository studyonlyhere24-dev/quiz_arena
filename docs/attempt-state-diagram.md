# Diagramme d'états d'une tentative

```mermaid
stateDiagram-v2
    [*] --> IN_PROGRESS : POST /api/quizzes/{quiz_id}/attempts

    IN_PROGRESS --> IN_PROGRESS : PUT answers / GET attempt / audio-play
    IN_PROGRESS --> IN_PROGRESS : reprendre une tentative active

    IN_PROGRESS --> SUBMITTED : POST submit [now <= deadline_at + network_margin_seconds]
    IN_PROGRESS --> EXPIRED : deadline dépassée [current_time > deadline_at + network_margin_seconds]
    IN_PROGRESS --> EXPIRED : submit/requête après deadline [force_expired=true]

    SUBMITTED --> [*]
    EXPIRED --> [*]

    note right of EXPIRED
        Transitions interdites :
        - SUBMITTED/EXPIRED ne peuvent pas revenir à IN_PROGRESS
        - SUBMITTED/EXPIRED ne peuvent pas être resoumises
        - save_draft_answer et audio-play renvoient HTTP 409 si la tentative est scellée
    end note
```

La garde exacte utilise `is_attempt_expired(deadline_at, network_margin_seconds, now)`: l'expiration intervient seulement si `now > deadline_at + network_margin_seconds`. `SUBMITTED` et `EXPIRED` sont des états terminaux; `can_transition_attempt` interdit tout retour ou toute nouvelle transition depuis ces états.
