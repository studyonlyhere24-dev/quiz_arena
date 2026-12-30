# Diagramme de cas d'utilisation

```mermaid
flowchart LR
    student(["Étudiant"])
    teacher(["Enseignant"])

    subgraph system["Quiz Arena"]
        uAuth(["S'inscrire / se connecter / se déconnecter"])
        uProfile(["Consulter son profil"])
        uCatalog(["Consulter le catalogue des quiz"])
        uAttempt(["Démarrer ou reprendre une tentative"])
        uAnswer(["Choisir et sauvegarder une réponse"])
        uLanguage(["Choisir FR/EN lorsque l'enseignant l'autorise"])
        uAudio(["Écouter un extrait audio"])
        uSubmit(["Soumettre l'épreuve"])
        uResult(["Consulter le résultat"])
        uHistory(["Consulter son historique"])
        uBoard(["Consulter le classement"])
        uCsv(["Exporter le classement en CSV"])
        uPdf(["Exporter le classement, le bulletin ou le résultat en PDF"])
        uNotifications(["Consulter et marquer les notifications"])
        uIssue(["Signaler un problème sur un quiz"])

        uCreate(["Créer ou modifier un quiz"])
        uQuestion(["Gérer les questions"])
        uDuplicate(["Dupliquer un quiz"])
        uPublish(["Publier un quiz"])
        uDelete(["Supprimer un quiz ou une question"])
        uAudioUpload(["Téléverser un extrait audio"])
        uImport(["Importer des questions CSV / OpenTDB"])
        uAttempts(["Consulter les tentatives"])
        uResolve(["Résoudre ou rouvrir un signalement"])
    end

    student --> uAuth
    student --> uProfile
    student --> uCatalog
    student --> uAttempt
    student --> uAnswer
    student --> uLanguage
    student --> uAudio
    student --> uSubmit
    student --> uResult
    student --> uHistory
    student --> uBoard
    student --> uCsv
    student --> uPdf
    student --> uNotifications
    student --> uIssue

    teacher --> uAuth
    teacher --> uProfile
    teacher --> uCreate
    teacher --> uQuestion
    teacher --> uDuplicate
    teacher --> uPublish
    teacher --> uDelete
    teacher --> uAudioUpload
    teacher --> uImport
    teacher --> uAttempts
    teacher --> uBoard
    teacher --> uCsv
    teacher --> uPdf
    teacher --> uNotifications
    teacher --> uResolve
```

Les relations ci-dessus sont limitées aux pages, routes et services présents dans l’arborescence demandée.
