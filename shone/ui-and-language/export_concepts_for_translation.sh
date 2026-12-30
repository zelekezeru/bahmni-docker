#!/bin/bash
# Medical terms (diagnoses, lab tests, form questions, drugs) are stored in the OpenMRS concept
# dictionary, not in the screen files. This exports every concept that has no Amharic name yet,
# so the hospital can fill in Amharic names in a spreadsheet.
# Usage:  sudo bash shone/ui-and-language/export_concepts_for_translation.sh
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/../../bahmni-standard"; source .env
OUT="$HERE/concepts_for_amharic.csv"
echo "uuid,class,english,amharic" > "$OUT"
docker compose exec -T openmrsdb mysql -N -B -u root --password="$MYSQL_ROOT_PASSWORD" "$OPENMRS_DB_NAME" -e "
 SELECT c.uuid, cc.name, REPLACE(cn.name, '\"', ''), ''
 FROM concept c
 JOIN concept_class cc ON cc.concept_class_id = c.class_id
 JOIN concept_name cn ON cn.concept_id = c.concept_id AND cn.locale = 'en'
      AND cn.concept_name_type = 'FULLY_SPECIFIED' AND cn.voided = 0
 WHERE c.retired = 0
   AND NOT EXISTS (SELECT 1 FROM concept_name a WHERE a.concept_id = c.concept_id AND a.locale = 'am' AND a.voided = 0)
 ORDER BY cc.name, cn.name;" | awk -F'\t' '{printf "%s,%s,\"%s\",\n",$1,$2,$3}' >> "$OUT"
echo "$(($(wc -l < "$OUT") - 1)) concepts written to $OUT"
