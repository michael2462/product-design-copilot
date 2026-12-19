# Screens for the UX Score consistency eval

Synthetic screens written for `eval/score_eval.py`. Each HTML file is rendered to the PNG
beside it (420x640, or 1000x640 for the dashboard) by `python eval/score_eval.py --render`.
They are deliberately of different quality:

| Screen | Built to show |
|---|---|
| `weak_signup` | 9 fields, light grey hints and placeholder-only labels, a grey "OK" button that looks disabled, a generic "Invalid input" error, no required markers |
| `clear_signup` | 3 labelled fields, optional field marked, specific inline error, strong "Create account" button, step indicator |
| `dashboard` | clear navigation and breadcrumb, but six equal-weight buttons, colour-only status dots and a chart whose colours encode nothing explained |
| `delete_dialog` | a destructive confirmation with a vague title and body, and identical "Yes"/"No" buttons |

`expectations.json` holds rough sanity bounds for the overall score: not ground truth, only
"the weak form must not score as well as the clear one".
