# DeepBridge route overview

This folder is the short onboarding guide for the team. It explains why the
project has two parallel routes, what each route consumes and produces, and
where the current work stops.

## Read in this order

1. [`rule-route-status.md`](rule-route-status.md): teammate-facing status of the
   deterministic rule route, including outputs, limitations, and the gap to the
   course target.
2. [`../../learning/README.md`](../../learning/README.md): the primary index for
   the project's learning path and continuous reasoning notes.
3. [`ai-route.md`](ai-route.md): the existing model route downloaded from the
   remote `main` branch.
4. [`rule-route.md`](rule-route.md): the deterministic geometry route being
   developed on `ChenggongZHANG`.

## One project, two routes

```text
                         Shared source
                    DICOM / CTA series + metadata
                                  |
                 +----------------+----------------+
                 |                                 |
                 v                                 v
          LLM/ model route                    Ruler/ rule route
       learn a prediction signal         derive an explainable candidate tree
                 |                                 |
                 v                                 v
       score + checkpoint + metrics       path + diameter profile + review evidence
                 |                                 |
                 +----------------+----------------+
                                  v
                     comparison, review, and report
```

The two routes share the source data and general project services, but their
logic and evidence are separate. A model score is not a geometric measurement,
and a rule-based candidate is not a medical diagnosis.

## Current position

| Route | Current state | Main missing gate |
| --- | --- | --- |
| AI / model | DICOM loading, labeling, 2D MIL, 3D volume baselines, monitoring, and cross-validation scripts exist. | Expert-validated labels, stable generalization, final model acceptance, and clinical validation. |
| Deterministic rules | Source binding, candidate masks, candidate centerlines, orthogonal profiles, and threshold-stability review outputs exist. | Confirmed carotid anatomy, lumen mask, bifurcation landmarks, reference segment, and formal stenosis measurement. |
| Project delivery | Both routes can be compared as research prototypes. | Neither route is yet a clinically validated stenosis system. |

## Repository boundaries

```text
LLM/       existing model route, services, and AI documentation
Ruler/    deterministic rule route, tests, reports, and rule skills
```

Raw DICOM data, generated model weights, and large generated artifacts stay
outside Git or under ignored local directories. Small, curated reports can be
committed under `LLM/docs/` or `Ruler/reports/`.
