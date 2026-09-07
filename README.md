# DeepBridge 2025–2026

DeepBridge est un cadre de recherche pour l’analyse d’angiographies CT des carotides (CTA). Il prépare les séries CTA, applique une classification multi-coupes, puis associe le résultat à la structure vasculaire tridimensionnelle et aux coupes originales afin de permettre une revue du cas.

Le cadre est destiné à une équipe médicale. Le modèle signale les cas à examiner ; la structure tridimensionnelle et les images sources fournissent les éléments nécessaires pour examiner cette indication.

## Processus actuel

```mermaid
flowchart LR
    A[Séries CTA DICOM] --> B[Sélection des séries et audit des données]
    B --> C[Préparation des données et étiquettes d'entraînement]
    C --> D[Classification ResNet-18 multi-coupes]
    D --> E[Indication de classification au niveau du cas]
    E --> F[Structure 3D, lignes centrales et coupes originales associées]
    F --> G[Revue par l'équipe médicale]
```

La sortie du modèle constitue une indication de classification. Pour le même cas, la vue tridimensionnelle et les coupes originales associées permettent d’examiner la position des vaisseaux, leur continuité, leurs bifurcations et leur morphologie locale.

## Préparation des données et étiquettes

La collection locale comprend 150 archives CAB. L’audit des données a identifié 148 patients CT et 192 séries CT. Après le filtrage des séries orienté CTA, le jeu de données expérimental actuel comprend 152 séries provenant de 146 patients.

Le jeu de données actuel ne contient pas d’annotations d’images confirmées par un médecin. Pour réaliser une première expérimentation, le projet analyse chaque série CTA lisible dans son ensemble, enregistre les coupes sélectionnées et les éléments d’image, puis génère des étiquettes d’entraînement orientées selon le côté. GPT-5.5 a été utilisé avec les informations patient, un index des coupes et une capacité de visualisation des images pour assister cette revue.

L’expérience binaire actuelle utilise 50 enregistrements `suspicion côté droit` comme classe positive et 102 autres enregistrements comme classe de comparaison. Cette classe de comparaison regroupe les enregistrements avec suspicion côté gauche et ceux dont le côté est indéterminé. Cette tâche évalue si les informations disponibles dans les images peuvent être apprises.

Les scripts concernés sont situés dans :

- `ai/dataset_governance_audit.py` — inventaire DICOM et audit des métadonnées ;
- `ai/annotation/` — génération des éléments de revue et des étiquettes ;
- `ai/training/` — scripts reproductibles d’entraînement et de validation.

## Expériences de classification multi-coupes

La configuration de référence utilise un encodeur ResNet-18 préentraîné sur ImageNet. Elle lit jusqu’à 16 coupes CTA pour une série, extrait un vecteur de caractéristiques par coupe, calcule la moyenne de ces vecteurs et prédit la classe de la série. Les images sont converties en unités de Hounsfield, fenêtrées dans l’intervalle `[-100, 700]`, recadrées sur la région centrale du cou, redimensionnées à 160 × 160 pixels, puis le réseau est ajusté de bout en bout.

La validation utilise cinq plis au niveau patient : toutes les séries d’un même patient restent dans le même pli ; quatre plis servent à l’entraînement et le pli restant à la validation. Cette organisation évite de placer des données d’un même patient à la fois dans l’entraînement et dans la validation.

| Configuration | F1 positif | Exactitude équilibrée | AUC ROC moyenne |
| --- | ---: | ---: | ---: |
| ResNet-18, 16 coupes, recadrage central | 0.584 | 0.696 | 0.710 |
| ResNet-18, 16 coupes, recadrage sur demi-largeur | 0.620 | 0.717 | 0.778 |

Cinq encodeurs 2D et plusieurs configurations de ResNet-18 ont été comparés. Avec les données et le protocole de validation actuels, la configuration ResNet-18 à 16 coupes fournit le résultat de référence le plus utile. Le recadrage sur demi-largeur améliore la détection des enregistrements positifs et la séparation des scores, tout en augmentant les faux positifs et la variation entre les plis. Il est donc conservé comme une amélioration d’entrée prometteuse, et non comme un réglage clinique final.

Ces métriques décrivent une validation interne à partir des étiquettes générées par programme. Elles montrent que les données contiennent des motifs d’image apprenables. Les commandes détaillées, les configurations et les résultats historiques sont décrits dans [ai/training/README.md](ai/training/README.md).

## Éléments tridimensionnels pour la revue du résultat

Après la classification, les éléments tridimensionnels apportent le contexte spatial nécessaire à la revue du résultat. Le traitement des séries CTA sélectionnées produit des surfaces, des lignes centrales, des vues de section, des enregistrements spatiaux et des sorties HTML/JSON/CSV. Ces éléments sont associés aux images originales afin qu’un examinateur puisse vérifier ce que désigne l’indication fournie par le modèle.

À ce stade, les sorties tridimensionnelles servent de matériel de revue structurelle. L’identité des vaisseaux, les limites de la lumière et les mesures de référence nécessitent encore une validation spécifique avant de pouvoir produire une mesure de sténose.

## Organisation du dépôt

```text
ai/
  annotation/        Scripts de génération d’étiquettes et d’éléments de revue
  preprocessing/     Prétraitement CTA et utilitaires d’analyse des images
  training/          Expériences de classification et outils de validation
artifacts/           Données dérivées locales, étiquettes, éléments de revue et poids
dataset/             Données sources locales, non versionnées dans Git
docs/                Notes d’architecture, d’environnement et d’expériences
outputs/             Résultats générés par l’entraînement et l’analyse
services/
  api/               Squelette de service FastAPI
  orthanc/           Configuration Orthanc
  viewer/            Configuration du visualiseur OHIF
```

Les données patients, les éléments d’imagerie dérivés et les poids de modèles doivent rester locaux et ne doivent pas être ajoutés au dépôt Git.

## Environnement de développement

La pile Docker Compose fournit les services locaux de gestion des données et de visualisation :

```powershell
docker compose up --build
```

| Service | Adresse locale | Rôle |
| --- | --- | --- |
| Orthanc | `http://localhost:8042` | Stockage DICOM et accès DICOMweb |
| API | `http://localhost:8000` | Interface des services de recherche |
| Visualiseur OHIF | `http://localhost:3000` | Visualisation des images DICOM |
| PostgreSQL | `localhost:5432` | Base de métadonnées Orthanc |

Le point d’entrée `POST /inference/stenosis` est actuellement une interface de remplacement. Il ne charge pas encore l’expérience ResNet-18, n’exécute pas le traitement tridimensionnel et ne renvoie pas de mesure médicale. Les scripts situés dans `ai/` constituent la source actuelle des résultats de recherche décrits ci-dessus.

## Étapes suivantes

1. Obtenir, lorsqu’elle sera possible, une confirmation par un expert médical du côté vasculaire, de la localisation de la lésion et des constatations d’image utiles.
2. Vérifier la correspondance entre l’orientation DICOM, le côté anatomique, la structure tridimensionnelle et les coupes originales.
3. Intégrer les sorties validées du modèle et de la revue structurelle dans le processus de revue au niveau du cas.
4. Évaluer le cadre sur des cas supplémentaires et recueillir les retours d’utilisateurs médicaux.

## Notes sur l’environnement

Consulter [docs/ml-environment.md](docs/ml-environment.md) pour l’environnement local d’apprentissage automatique. Le projet utilise uniquement des données patients locales ; configurer les identifiants par variables d’environnement et ne pas publier de fichiers DICOM, d’exports ou de poids entraînés.
