# DeepBridge 2025–2026

DeepBridge est un prototype de recherche pour l'analyse traçable de la
sténose carotidienne à partir d'études DICOM/CTA. Le projet transforme des
données hétérogènes en éléments de preuve révisables; il ne constitue pas un
système diagnostique clinique validé.

## Idée centrale

Le projet suit une même entrée de données contrôlée, puis sépare l'analyse en
deux routes complémentaires. La route fondée sur les règles construit des
structures et des mesures géométriques candidates. La route fondée sur les
modèles teste les signaux apprenables dans les labels et les partitions
disponibles. Les deux routes partagent la gouvernance des données et les
limites de preuve, mais leurs résultats restent indépendants jusqu'à la revue
humaine et au rapport de recherche.

```text
DICOM / CTA contrôlé
        │
        ├── Gouvernance des données : patients, séries, espace, exclusions
        │
        ├── Route règles et géométrie (Ruler)
        │       └── candidats 3D, lignes centrales, mesures proxy, HTML/JSON
        │
        └── Route modèles (LLM)
                └── prétraitement, expériences, prédictions, métriques

                 └── preuves séparées → revue humaine → rapport et statut
```

Les deux routes peuvent se fournir des indices pour détecter des anomalies de
données, mais aucune ne remplace la confirmation experte de l'identité
vasculaire, de la lumière ou du segment de référence.

## Démonstration principale

La route `Ruler` fournit l'interface visuelle principale du projet. Elle permet
d'examiner la géométrie artérielle candidate, les lignes CCA/ICA, les ruptures
de continuité et les couches d'observation CT/HU.

[Ouvrir le visualiseur 3D HTML](Ruler/demo/case-0350623919/viewer/candidate_3d_viewer_v3.html)

Le paquet de démonstration contient le HTML et les ressources dérivées du
visualiseur. Les données DICOM originales restent locales et ne sont pas
versionnées dans le dépôt.

Pour l'ouvrir avec un serveur local :

```powershell
cd Ruler/demo/case-0350623919/viewer
python -m http.server 8080
```

Puis visiter `http://127.0.0.1:8080/candidate_3d_viewer_v3.html`.

## Deux routes de recherche

| Route | Question étudiée | Sorties principales | État actuel |
| --- | --- | --- | --- |
| `Ruler` | Comment localiser et réviser une structure candidate dans l'espace ? | géométrie 3D, lignes centrales, mesures proxy, preuves HTML/JSON/CSV | candidat révisable |
| `LLM` | Existe-t-il un signal apprenable dans les labels et partitions disponibles ? | prétraitement HU, expériences 2D/3D, prédictions et métriques | expérimentation |

La route `Ruler` est plus proche de l'observation spatiale; la route `LLM` est
plus proche de l'évaluation statistique. Leurs sorties ne doivent pas être
fusionnées en une conclusion clinique non vérifiée.

## Résultats et contribution

- La gouvernance relie patients, séries, fichiers, versions et raisons
  d'exclusion.
- La route Ruler produit des candidats artériels et une chaîne de preuves
  révisable.
- La route LLM organise les entrées HU, les partitions au niveau patient et
  les expériences de référence.
- Les résultats distinguent les candidats, les historiques et les sorties
  pouvant entrer dans une revue formelle.

La contribution actuelle est donc une chaîne de recherche reproductible qui
relie données, algorithmes, preuves et jugement humain, et non l'annonce
d'un modèle clinique final.

## État et limites

Le niveau actuel de la route fondée sur les règles est
`L1.5_candidate_tree_review`. Le champ formel `stenosis_percent` reste
`null` / `NOT_EVALUABLE` tant que l'identité CCA/ICA/ECA, les limites de la
lumière, la position de mesure et le segment de référence ne sont pas validés
par un expert. Les métriques de modèles documentées doivent être lues avec
leur provenance et leur statut de reproduction.

Les données DICOM originales, les poids de modèles, les clés et les contenus
patients non désidentifiés restent hors du dépôt distant.

## Démarrage rapide

Pour démarrer l'ensemble des services de recherche :

```powershell
docker compose up --build
```

- API : http://localhost:8000/docs
- Orthanc : http://localhost:8042
- Visionneuse OHIF : http://localhost:3000

## Parcours de lecture recommandé

1. [Voir le visualiseur 3D principal](Ruler/demo/case-0350623919/viewer/candidate_3d_viewer_v3.html)
2. [Lire la présentation de livraison Ruler](Ruler/delivery/submission-overview.md)
3. [Lire l'état d'évaluation Ruler](Ruler/delivery/evaluation-status.md)
4. [Suivre l'ordre de lecture enseignant](Ruler/00_READ_FIRST/README.md)
5. [Consulter le plan de recherche LLM](LLM/docs/research-plan.md)

## Structure du dépôt

```text
LLM/       données, prétraitement, modèles et expériences
Ruler/     route fondée sur les règles, géométrie et revue
```

Les contrats, tests et documents internes restent décrits dans les README des
deux routes afin de garder cette page d'accueil lisible.
