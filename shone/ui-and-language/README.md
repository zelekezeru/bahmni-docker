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

## Languages added on 30 Dec 2026
| Language | Code | State |
|---|---|---|
| Afaan Oromo | om | 541 of 550 short screen words (buttons, labels, menus) drafted; longer messages in English |
| Tigrinya | ti | same as Afaan Oromo |
| Somali | so | same as Afaan Oromo |
| Afar | aa | on the login list; words in English until translated in the portal |
| Sidaamu Afoo | sid | same as Afar |

All of these are drafts. A native speaker who knows clinical words should check them in the portal's
language dictionary before staff rely on them. Every file holds every word, so no screen ever shows a raw key.

## Help guide, tour and training hub
* `guide_source.py` holds the guide text (English and Amharic) for 23 screens, the patient journey, lessons, roles and departments. Run it to rebuild the files in `bahmni_config_overlay/openmrs/apps/shone-guide/` and `i18n/shone-guide/`.
* `guide.js` adds a round **?** button to every Bahmni screen (also Appointments and OpenELIS). It shows what to do on this screen, the next step for the user's role, an ask box that searches all guide text, today's Ethiopian date, the training hub, the tour, the user's own profile, and on patient screens the missing-details button and the record download. Keyboard: F1 or Shift+?.
* `hub.html` is the training hub: patient journey, the user's roles first, lessons per screen, all roles, departments and who works there. It follows the chosen language.
* The guide's words can be translated into any language in the portal (screen "shone-guide").

## Ethiopian and Gregorian calendar
* A small round switch next to the ? button (ዓ.ም / G.C.) and a Calendar section in the ? panel.
* **Ethiopian (ዓ.ም):** every date shown on any Bahmni screen also shows its Ethiopian date, for example
  "30 Dec 2026 (21 ታኅሣሥ 2019)", in Amharic or Latin month names. Dates typed later or loaded later are marked too.
* **Gregorian (G.C.):** dates look exactly as Bahmni shows them.
* Each person's choice is remembered on their computer; the facility's default is `calendar` in facility.json (`et` or `gc`).
* The ? panel has a converter: type an Ethiopian day, month and year to get the Gregorian date for Bahmni's date boxes.
* Date boxes themselves, saved data and reports stay Gregorian, so nothing stored in Bahmni changes.
* Conversion checked both ways for every day from 2015 to 2035 (Ethiopian leap years and Pagume included).

