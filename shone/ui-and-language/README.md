# Amharic language and modern look

## What this adds

- **Amharic for every Bahmni screen**: all 791 texts of Bahmni web 1.1.0 (login, home, registration,
  clinical, orders, lab, radiology, admission and beds, appointments, operation theatre, reports,
  documents, admin) translated into Amharic, in `bahmni_config_overlay/openmrs/i18n/*/locale_am.json`.
- **Language choice on the login page**: አማርኛ first, then English, Arabic, German, Greek, Spanish,
  French, Hindi, Croatian, Italian, Khmer, Korean, Lao, Portuguese, Portuguese (Brazil), Russian,
  Telugu, Vietnamese and Chinese (every language Bahmni ships). Bahmni falls back to English for any
  text a language has not translated.
- **Modern look** (`shone-theme/theme.css`): clean teal top bar, rounded cards and buttons, green
  save buttons, clear focus rings, card-style home tiles, softer tables, bigger touch targets on
  tablets, and the Inter and Noto Sans Ethiopic fonts (stored on the server, so no internet needed).
  Only colours, fonts, spacing and corners change, so every screen works the same as before.

## Apply

After `02_restore_on_new_bahmni.sh` has finished:
```bash
sudo bash shone/ui-and-language/apply_ui_and_language.sh
```
It keeps a dated copy of the configuration before changing anything.

## The parts that come from the hospital's own data

Two kinds of text are not in Bahmni's screen files, so they are handled with the hospital's data:

1. **Shone's own labels** (custom dashboards, buttons, form titles). The apply script lists them in
   `untranslated_shone_labels.csv`. Fill in the `amharic` column, then run
   `sudo bash shone/ui-and-language/apply_hospital_label_translations.sh`.
2. **Medical terms** (diagnoses, lab tests, drugs, form questions) live in the OpenMRS concept
   dictionary. Run `export_concepts_for_translation.sh`, have a clinician fill in the `amharic`
   column, then run `import_concept_translations.sh <admin-username>`. Each name is added through
   the OpenMRS API, so it is recorded with the user and time.

## Switch the look off

Comment out the `Substitute` line in `proxy/shone-theme.conf`, then `docker compose restart proxy`.

## Check after applying

Log in once in English and once in Amharic, and open: registration, a patient dashboard,
consultation (orders, medications, diagnoses), lab results, admission, appointments and reports.
Ask a nurse and a doctor to read the Amharic wording and note any word they would change;
corrections go straight into the `locale_am.json` files.
