# Diagramme de séquence — passage d'un examen

```mermaid
sequenceDiagram
    actor Étudiant
    participant Exam as ExamRoomPage (React)
    participant API as FastAPI - Attempts
    participant Service as AttemptService
    participant DB as SQLAlchemy / BDD
    participant Scoring as scoring
    participant Cloud as Cloudinary

    Étudiant->>Exam: Choisit un quiz
    Exam->>API: POST /api/quizzes/{quiz_id}/attempts
    API->>Service: start_or_resume(quiz_id, student, lang)
    Service->>DB: Charger le quiz publié et les questions
    Service->>DB: Chercher une tentative IN_PROGRESS
    alt tentative active valide
        Service-->>API: Tentative reprise
    else aucune tentative active
        Service->>Service: Tirage aléatoire EASY / MEDIUM / HARD selon les quotas
        Service->>Service: started_at = heure serveur, deadline_at = started_at + durée
        Service->>DB: Créer Attempt et AttemptItem
        Service-->>API: Nouvelle tentative
    end
    API-->>Exam: AttemptSessionOut
    Note over Exam: AttemptSessionOut expose deadline_at et les questions,<br/>mais jamais correct_index ni explanation
    Exam->>Exam: Calculer le chrono depuis deadline_at avec Date.now
    opt La session contient une question avec audio
        Exam->>Exam: AudioQuestionPlayer charge le composant
        Exam->>Cloud: fetchAudioBlob(audioUrl)
        Cloud-->>Exam: Blob audio préparé dans un objet URL
    end

    loop Réponses de l'étudiant
        Étudiant->>Exam: Choisit une option
        Exam->>API: PUT /api/attempts/{attempt_id}/answers
        API->>Service: save_draft_answer(...)
        Service->>DB: Vérifier propriétaire, statut et deadline + network_margin_seconds
        Service->>DB: Mettre à jour selected_index
        Service-->>API: 204 No Content
        API-->>Exam: Réponse 204
    end

    alt deadline atteinte pendant une réponse ou une lecture
        Exam->>API: Requête suivante sur la tentative
        API->>Service: is_attempt_expired(deadline_at, network_margin_seconds)
        Service->>Service: Clôturer en EXPIRED
        Service->>DB: Enregistrer le scoring final
        Service-->>API: 409 si la réponse demandée arrive après la clôture
        API-->>Exam: Réponse 409, redirection vers le résultat
    end

    opt Question avec audio
        Étudiant->>Exam: Joue l'extrait
        Exam->>API: POST /api/attempts/{attempt_id}/questions/{question_id}/audio-play
        API->>Service: record_audio_play(...)
        Service->>DB: Vérifier quota audio, statut et deadline + network_margin_seconds
        Service->>DB: Incrémenter audio_plays_used
        Service-->>API: AudioPlayOut
        API-->>Exam: AudioPlayOut
        Exam->>Exam: Autoriser el.play() après validation du POST
    end

    Étudiant->>Exam: Soumet l'épreuve
    Exam->>Exam: Attendre les sauvegardes de brouillon en cours
    Exam->>API: POST /api/attempts/{attempt_id}/submit
    API->>Service: submit_attempt(...)
    Note over Service,DB: submit_attempt vérifie le statut puis _finalize,<br/>avec deadline_at + network_margin_seconds
    Service->>DB: Charger la tentative verrouillée
    alt [now > deadline_at + network_margin_seconds]
        Service->>Service: Vérifier now > deadline_at + network_margin_seconds
        Service->>Service: force_expired / EXPIRED
    else [now <= deadline_at + network_margin_seconds]
        Service->>Service: SUBMITTED
    end
    Service->>Scoring: calculate_weighted_score(...)
    Scoring-->>Service: Score, correct_count, wrong_count, empty_count
    Service->>DB: Enregistrer points par item et résultat final
    DB-->>Service: Commit
    Service-->>API: AttemptResultOut
    API-->>Exam: Résultat
    Exam->>Étudiant: Afficher / rediriger vers le résultat
```

Le statut passe uniquement de `IN_PROGRESS` vers `SUBMITTED` ou `EXPIRED`. Le chrono affiché est borné par `deadline_at` mais la validité et le scoring sont contrôlés côté serveur avec la marge réseau du quiz.
