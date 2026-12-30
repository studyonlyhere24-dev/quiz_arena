# Activité d'import CSV

```mermaid
flowchart TD
    A["Upload CSV ou contenu texte"] --> B{"Encodage UTF-8 valide ?"}
    B -->|"Non"| R0["Rejet HTTP 400: fichier CSV non encodé en UTF-8"]
    B -->|"Oui"| C{"Contenu vide ?"}
    C -->|"Oui"| R1["Rejet HTTP 400: contenu CSV vide"]
    C -->|"Non"| D{"Taille > MAX_IMPORT_BYTES ?"}
    D -->|"Oui"| R2["Rejet HTTP 400: fichier trop volumineux"]
    D -->|"Non"| E["Vérifier propriété du quiz"]
    E --> F{"Quiz possédé par l'enseignant ?"}
    F -->|"Non"| R3["403: propriétaire attendu"]
    F -->|"Oui"| G{"Quiz possède déjà des tentatives ?"}
    G -->|"Oui"| R4["409: quiz verrouillé"]
    G -->|"Non"| H["Lire les prompts existants"]
    H --> I["Normaliser CRLF/CR vers LF"]
    I --> J["Retirer les lignes vides et nettoyer les espaces (trim) des cellules"]
    J --> K["Détecter , ou ; hors guillemets"]
    K --> L["Lire les lignes avec csv.reader"]
    L --> M["Détecter les en-têtes reconnus"]
    M --> N{"Nombre d'items de rapport déjà produits < max_rows ?"}
    N -->|"Non"| O["BOUNCE_OUT supplémentaire: limite max_rows atteinte"]
    N -->|"Oui"| P["Construire la ligne candidate"]
    P --> Q{"Mode CSV nommé / colonnes ?"}
    Q -->|"Positionnel"| S{"Au moins 7 colonnes ?"}
    S -->|"Non"| R5["BOUNCE_OUT: nombre de colonnes insuffisant"]
    S -->|"Oui"| T["Mapper prompt, difficulté, 4 options, indice, catégorie, explication"]
    Q -->|"Nommé FR/EN"| U["Mapper prompt_* / opt*_FR/EN / difficulté / bonne réponse"]
    T --> V["Valider la ligne"]
    U --> V
    V --> W{"Prompt >= 5 caractères ?"}
    W -->|"Non"| X["BOUNCE_OUT: énoncé trop court ou manquant"]
    W -->|"Oui"| Y{"Difficulté valide ?"}
    Y -->|"Non"| Z["BOUNCE_OUT: difficulté invalide"]
    Y -->|"Oui"| AA{"4 options non vides ?"}
    AA -->|"Non"| AB["BOUNCE_OUT: options manquantes"]
    AA -->|"Oui"| AC{"Options distinctes ?"}
    AC -->|"Non"| AD["BOUNCE_OUT: doublon d'options"]
    AC -->|"Oui"| AE{"Indice entier inclus entre 1 et 4 ?"}
    AE -->|"Non"| AF["BOUNCE_OUT: indice invalide"]
    AE -->|"Oui"| AG["Valider les champs bilingues FR/EN"]
    AG --> AH{"Champ bilingue invalide ?"}
    AH -->|"Oui"| AI["BOUNCE_OUT: erreur d'options FR/EN"]
    AH -->|"Non"| AJ{"Prompt déjà connu ou déjà vu ?"}
    AJ -->|"Oui"| AK["BOUNCE_OUT: doublon de question"]
    AJ -->|"Non"| AL["FIT: candidat accepté"]
    AL --> AM["Ajouter au lot accepté"]
    R5 --> AN["Ajouter item BOUNCE_OUT au rapport"]
    X --> AN
    Z --> AN
    AB --> AN
    AD --> AN
    AF --> AN
    AI --> AN
    AK --> AN
    O --> AN
    AM --> AO{"Encore des lignes ?"}
    AN --> AO
    AO -->|"Oui"| N
    AO -->|"Non"| AP{"Candidats acceptés ?"}
    AP -->|"Oui"| AQ["Créer les entités Question"]
    AQ --> AR["Insérer en lot et commit SQLAlchemy"]
    AP -->|"Non"| AS["Aucune insertion"]
    AR --> AT["Retourner ImportReportOut"]
    AS --> AT
    AT --> AU["total / accepted / rejected + détails ligne"]
```

FIT signifie qu'une ligne est validée et ajoutée aux candidats persistables; BOUNCE_OUT signifie que cette ligne est rejetée avec une raison visible dans le rapport. Le traitement s'arrête au prochain dépassement de `max_rows`, sans parcourir les lignes suivantes.
