# Diagramme de classes

```mermaid
classDiagram
    class User {
        <<ORM Entity>>
        +int id
        +str name
        +str email
        +UserRole role
        +str password_hash
        +datetime created_at
        +created_quizzes : Quiz[]
        +attempts : Attempt[]
    }

    class Quiz {
        <<ORM Entity>>
        +int id
        +str title
        +str title_fr
        +str title_en
        +str description
        +str description_fr
        +str description_en
        +str category
        +QuizStatus status
        +QuizKind quiz_kind
        +str scheduled_date
        +QuizLanguage exam_language
        +bool allow_student_language_choice
        +int duration_seconds
        +int network_margin_seconds
        +float points_correct
        +float points_wrong
        +float points_empty
        +int quota_easy
        +int quota_medium
        +int quota_hard
        +int created_by
        +datetime created_at
        +author : User
        +questions : Question[]
        +attempts : Attempt[]
    }

    class Question {
        <<ORM Entity>>
        +int id
        +int quiz_id
        +str prompt
        +str prompt_fr
        +str prompt_en
        +str code_snippet
        +str category
        +Difficulty difficulty
        +list options
        +list options_fr
        +list options_en
        +int correct_index
        +str explanation
        +str explanation_fr
        +str explanation_en
        +str audio_url
        +str audio_public_id
        +str audio_label
        +int audio_max_plays
        +quiz : Quiz
    }

    class Attempt {
        <<ORM Entity>>
        +int id
        +int quiz_id
        +int student_id
        +bool is_official
        +AttemptStatus status
        +QuizLanguage language_used
        +datetime started_at
        +datetime deadline_at
        +datetime submitted_at
        +int elapsed_seconds
        +float score
        +int correct_count
        +int wrong_count
        +int empty_count
        +quiz : Quiz
        +student : User
        +items : AttemptItem[]
    }

    class AttemptItem {
        <<ORM Entity>>
        +int id
        +int attempt_id
        +int question_id
        +int position
        +int selected_index
        +float points_earned
        +int audio_plays_used
        +attempt : Attempt
        +question : Question
    }

    class IssueReport {
        <<ORM Entity>>
        +int id
        +int quiz_id
        +int question_id
        +int reporter_id
        +IssueCategory category
        +str message
        +IssueStatus status
        +datetime created_at
        +datetime resolved_at
        +quiz : Quiz
        +question : Question
        +reporter : User
    }

    class Notification {
        <<ORM Entity>>
        +int id
        +int recipient_id
        +NotificationType type
        +str title
        +str message
        +int quiz_id
        +int question_id
        +int sender_id
        +int issue_report_id
        +IssueCategory issue_category
        +bool is_read
        +bool resolved
        +datetime created_at
        +recipient : User
        +sender : User
        +quiz : Quiz
        +question : Question
        +issue_report : IssueReport
    }

    User "1" --> "0..*" Quiz : created_by
    User "1" --> "0..*" Attempt : student_id
    User "1" --> "0..*" IssueReport : reporter_id
    User "1" --> "0..*" Notification : recipient_id
    User "0..1" --> "0..*" Notification : sender_id
    Quiz "1" --> "0..*" Question : quiz_id
    Quiz "1" --> "0..*" Attempt : quiz_id
    Quiz "1" --> "0..*" IssueReport : quiz_id
    Quiz "1" --> "0..*" Notification : quiz_id
    Attempt "1" --> "1..*" AttemptItem : attempt_id
    Question "1" --> "0..*" AttemptItem : question_id
    Question "0..1" --> "0..*" IssueReport : question_id
    Question "0..1" --> "0..*" Notification : question_id
    IssueReport "0..1" --> "0..*" Notification : issue_report_id

    note for Attempt "Cascades: attempts.quiz_id utilise RESTRICT; student_id utilise CASCADE.<br/>Unicités partielles: une seule IN_PROGRESS et une seule tentative officielle (is_official=true) par (quiz_id, student_id)."
    note for AttemptItem "attempt_id CASCADE vers Attempt; question_id RESTRICT vers Question.<br/>Unicité (attempt_id, question_id); selected_index >= 1."
    note for Quiz "created_by CASCADE vers User.<br/>Questions et attempts restent liées selon les règles du modèle."
    note for Question "quiz_id CASCADE vers Quiz; correct_index est compris entre 1 et 4."
    note for IssueReport "quiz_id CASCADE; question_id SET NULL; reporter_id CASCADE vers User."
    note for Notification "recipient_id et quiz_id CASCADE; sender_id, question_id et issue_report_id SET NULL."
    note "Les méthodes métier ne sont pas placées dans les modèles ORM : elles restent volontairement dans backend/app/services/ (architecture en couches)."
```

Aucune des entités ne déclare de colonne `updated_at`. Les horodatages présents sont `created_at` sur `User`, `Quiz`, `IssueReport` et `Notification`; les autres entités utilisent les dates métier `started_at`, `deadline_at`, `submitted_at` et `resolved_at` pour les signalements résolus.
