# DeepBridge 2025-2026

DeepBridge est un prototype de recherche destiné à l'analyse traçable de la
sténose carotidienne à partir d'études DICOM/CTA. Il permet la revue technique
et l'expérimentation, mais ne constitue pas un système diagnostique validé
cliniquement.

## Structure du projet

- `LLM/` - prétraitement DICOM, préparation des labels, expérimentations de
  modèles CNN/3D et interface de service FastAPI.
- `Ruler/` - reconstruction déterministe fondée sur des règles, lignes
  centrales candidates, mesures candidates et preuves de revue HTML/JSON.

Les deux chaînes sont développées séparément et partagent uniquement des
contrats de données au niveau du projet.

## Architecture

```text
Étude DICOM -> Orthanc -> Visionneuse OHIF
                         \-> FastAPI -> résultats IA / règles
```

## Démarrage rapide

```powershell
docker compose up --build
```

- Documentation de l'API : http://localhost:8000/docs
- Orthanc : http://localhost:8042
- Visionneuse OHIF : http://localhost:3000

Les identifiants de développement sont définis dans `.env.example`.

## État actuel

- L'audit des données, le prétraitement, la préparation des labels faibles et
  plusieurs modèles de référence sont disponibles dans `LLM/`.
- Le point d'accès d'inférence utilise actuellement un placeholder
  déterministe ; aucun modèle clinique entraîné n'est inclus dans ce dépôt.
- La route `Ruler` peut générer un candidat artériel 3D lié aux données source,
  des lignes centrales CCA/ICA indépendantes, des mesures candidates et des
  pages de revue.
- Le niveau actuel de la route fondée sur les règles est
  `L1.5_candidate_tree_review`. Le champ formel `stenosis_percent` reste à
  `null` / `NOT_EVALUABLE` tant que l'identité vasculaire, les limites de la
  lumière, les segments de référence et la revue experte ne sont pas validés.

## Orientation de recherche

La trajectoire prévue est la suivante : données revues par des experts ->
segmentation des carotides et de la lumière -> mesure de la ligne centrale et
du diamètre -> évaluation de type NASCET -> visualisation et résultats
auditables.

Les labels faibles, la géométrie candidate et les mesures proxy ne doivent pas
être présentés comme une vérité médicale. Des données annotées par des experts
et une validation clinique indépendante restent nécessaires.

## Documentation principale

- [Parcours de recherche `LLM`](LLM/README.md)
- [Plan de recherche `LLM`](LLM/docs/research-plan.md)
- [Dossier de livraison `Ruler`](Ruler/delivery/README.md)
- [État de la route `Ruler`](Ruler/docs/route-overview/rule-route-status.md)
