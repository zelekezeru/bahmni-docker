#!/usr/bin/env python3
"""Source of the Shone help panel, tour and training hub (English and Amharic).

Run it to rebuild:
  bahmni_config_overlay/openmrs/i18n/shone-guide/locale_en.json   (all guide words, English)
  bahmni_config_overlay/openmrs/i18n/shone-guide/locale_am.json   (Amharic)
  bahmni_config_overlay/openmrs/apps/shone-guide/content.json     (screens, steps, next steps -> keys)

Other languages are added in the Shone General Hospital EMR Portal dictionary (screen "shone-guide").
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OVL = os.path.join(HERE, "bahmni_config_overlay", "openmrs")

UI = {
    "HELP": ("Help", "እገዛ"),
    "HELP_TITLE": ("What do I do here?", "እዚህ ምን አደርጋለሁ?"),
    "WHAT_HERE": ("On this screen", "በዚህ ገጽ"),
    "NEXT_STEP": ("Next step", "ቀጣይ ደረጃ"),
    "ASK": ("Ask: e.g. how do I admit a patient?", "ይጠይቁ፦ ለምሳሌ ታካሚ እንዴት አስተኛለሁ?"),
    "NO_MATCH": ("No answer found. Try other words, or open the training hub.", "መልስ አልተገኘም። ሌላ ቃል ይሞክሩ ወይም የሥልጠና ማዕከሉን ይክፈቱ።"),
    "OPEN_SCREEN": ("Open this screen", "ይህን ገጽ ክፈት"),
    "TRAINING_HUB": ("Training hub", "የሥልጠና ማዕከል"),
    "TOUR_AGAIN": ("Show the welcome tour", "የእንኳን ደህና መጡ ጉብኝቱን አሳይ"),
    "MY_PROFILE": ("My photo, phone and national ID", "የእኔ ፎቶ፣ ስልክና ብሔራዊ መታወቂያ"),
    "MY_PHOTO": ("Add or change my photo", "ፎቶዬን ጨምር ወይም ቀይር"),
    "YOUR_ROLES": ("Your roles", "የእርስዎ ሚናዎች"),
    "YOUR_DEPTS": ("Your departments", "የእርስዎ ክፍሎች"),
    "TODAY": ("Today", "ዛሬ"),
    "ET_CAL": ("Ethiopian calendar", "የኢትዮጵያ ዘመን አቆጣጠር"),
    "CLOSE": ("Close", "ዝጋ"),
    "BACK": ("Back", "ተመለስ"),
    "NEXT": ("Next", "ቀጣይ"),
    "DONE": ("Start working", "ሥራ ጀምር"),
    "LATER": ("Later", "በኋላ"),
    "SAVE": ("Save", "አስቀምጥ"),
    "SAVED": ("Saved. Thank you.", "ተቀምጧል። እናመሰግናለን።"),
    "WELCOME": ("Welcome to {facility}", "እንኳን ወደ {facility} በደህና መጡ"),
    "WELCOME_SUB": ("A short tour of what your role does. You can open it again from the ? button.",
                    "ሚናዎ የሚሠራውን የሚያሳይ አጭር ጉብኝት። ከ ? ቁልፉ እንደገና መክፈት ይችላሉ።"),
    "TOUR_HELP": ("Press ? on any screen to see what to do and where the patient goes next.",
                  "በማንኛውም ገጽ ? ን ይጫኑ፤ ምን ማድረግ እንዳለብዎና ታካሚው ቀጥሎ የት እንደሚሄድ ያያሉ።"),
    "TOUR_MENU": ("Your home screen shows only the tiles your role needs, and the department list shows only your departments.",
                  "የመነሻ ገጽዎ ሚናዎ የሚፈልጋቸውን ብቻ ያሳያል፤ የክፍል ዝርዝሩም የእርስዎን ክፍሎች ብቻ ያሳያል።"),
    "PROFILE_ASK": ("Your photo, phone number and national ID", "ፎቶዎ፣ ስልክ ቁጥርዎና ብሔራዊ መታወቂያዎ"),
    "PROFILE_WHY": ("The hospital needs these to reach you and to identify who did each record.",
                    "ሆስፒታሉ እርስዎን ለማግኘትና እያንዳንዱን መዝገብ ማን እንደሠራ ለመለየት ይህ ያስፈልገዋል።"),
    "PHONE": ("Phone number", "ስልክ ቁጥር"),
    "ALT_PHONE": ("Second phone number", "ሁለተኛ ስልክ ቁጥር"),
    "NATIONAL_ID": ("National ID (Fayda)", "ብሔራዊ መታወቂያ (ፋይዳ)"),
    "INVALID": ("Please check this number", "እባክዎ ይህን ቁጥር ያረጋግጡ"),
    "PATIENT_MISSING": ("This patient's details are not complete", "የዚህ ታካሚ መረጃ ያልተሟላ ነው"),
    "ADD_MISSING": ("Add missing details", "የጎደለውን መረጃ ጨምር"),
    "DOWNLOAD_RECORD": ("Download medical record (PDF)", "የሕክምና መዝገብ አውርድ (PDF)"),
    "RECORD_NOTE": ("Every download is recorded with your name.", "እያንዳንዱ ማውረድ በስምዎ ይመዘገባል።"),
    "PORTAL": ("{facility} EMR Portal (admin)", "{facility} EMR ፖርታል (አስተዳዳሪ)"),
    "HUB_TITLE": ("{facility} training hub", "{facility} የሥልጠና ማዕከል"),
    "HUB_SUB": ("Learn what each role does, step by step, and how a patient moves through the hospital.",
                "እያንዳንዱ ሚና የሚሠራውን ደረጃ በደረጃ፣ እና ታካሚ በሆስፒታሉ እንዴት እንደሚንቀሳቀስ ይማሩ።"),
    "HUB_MINE": ("Your roles", "የእርስዎ ሚናዎች"),
    "HUB_ALL": ("All roles", "ሁሉም ሚናዎች"),
    "HUB_JOURNEY": ("The patient's journey", "የታካሚው ጉዞ"),
    "HUB_DEPTS": ("Departments and who works there", "ክፍሎችና በዚያ የሚሠሩ"),
    "HUB_LESSONS": ("Lessons", "ትምህርቶች"),
    "HUB_DOES": ("What this role does", "ይህ ሚና የሚሠራው"),
    "HUB_WORKS_IN": ("Works in", "የሚሠራበት"),
    "HUB_SEARCH": ("Search lessons…", "ትምህርቶችን ፈልግ…"),
    "MISSING_PHONE": ("phone number", "ስልክ ቁጥር"),
    "MODE": ("Light or dark", "ብርሃን ወይም ጨለማ"),
    "MODE_LIGHT": ("Light", "ብርሃን"),
    "MODE_DARK": ("Dark", "ጨለማ"),
    "MODE_AUTO": ("Like my device", "እንደ መሣሪያዬ"),
    "CAL_TITLE": ("Calendar", "የዘመን አቆጣጠር"),
    "CAL_ET": ("Ethiopian", "ኢትዮጵያ"),
    "CAL_GC": ("Gregorian", "ግሪጎሪያን"),
    "CAL_HELP": ("With Ethiopian on, every date on the screen also shows its Ethiopian date.", "ኢትዮጵያ ሲበራ በገጹ ላይ ያለ እያንዳንዱ ቀን የኢትዮጵያ ቀኑንም ያሳያል።"),
    "CAL_CONVERT": ("Convert a date", "ቀን ቀይር"),
    "CAL_ET_TO_GC": ("Ethiopian date → Gregorian (for date boxes)", "የኢትዮጵያ ቀን → ግሪጎሪያን (ለቀን ሳጥኖች)"),
    "CAL_DAY": ("Day", "ቀን"),
    "CAL_MONTH": ("Month", "ወር"),
    "CAL_YEAR": ("Year", "ዓመት"),
    "OPEN_BILLING": ("Open billing, pharmacy and stock (Odoo)", "ክፍያ፣ ፋርማሲና ክምችት (Odoo) ክፈት"),
    "LOW_STOCK": ("Items below minimum stock", "ከዝቅተኛው ክምችት በታች ያሉ ዕቃዎች"),
    "LOW_STOCK_NONE": ("No item is below its minimum.", "ከዝቅተኛው በታች ያለ ዕቃ የለም።"),
    "ON_HAND": ("on hand", "ያለ"),
    "MINIMUM": ("minimum", "ዝቅተኛ"),
    "MISSING_NATIONAL_ID": ("national ID", "ብሔራዊ መታወቂያ"),
}

# Screens: id, URL pattern (matched against path + hash), who mostly uses it,
# title, steps, next step. Next steps can be specific to a role.
S = []


def screen(sid, pattern, title, steps, nxt, roles=(), role_next=None, lesson=None):
    S.append(dict(id=sid, pattern=pattern, title=title, steps=steps, next=nxt, roles=list(roles),
                  role_next=role_next or {}, lesson=lesson))


screen("login", r"/bahmni/home/(index\.html)?#/login",
       ("Sign in", "መግቢያ"),
       [("Type your username and password.", "የተጠቃሚ ስምና የይለፍ ቃልዎን ይጻፉ።"),
        ("Choose your language at the top. Amharic is first.", "ከላይ ቋንቋዎን ይምረጡ። አማርኛ የመጀመሪያው ነው።"),
        ("Never share your password. Every record carries your name.", "የይለፍ ቃልዎን ለማንም አያጋሩ። እያንዳንዱ መዝገብ ስምዎን ይይዛል።")],
       ("Choose the department you are working in today.", "ዛሬ የሚሠሩበትን ክፍል ይምረጡ።"))
screen("location", r"/bahmni/home/(index\.html)?#/loginLocation",
       ("Choose your department", "ክፍልዎን ይምረጡ"),
       [("The list shows only the departments you are assigned to.", "ዝርዝሩ የተመደቡባቸውን ክፍሎች ብቻ ያሳያል።"),
        ("Pick where you are working now, then press Continue.", "አሁን የሚሠሩበትን ይምረጡ፣ ከዚያ «ቀጥል» ይጫኑ።"),
        ("If your department is missing, ask the system administrator.", "ክፍልዎ ከሌለ የሲስተም አስተዳዳሪውን ይጠይቁ።")],
       ("Your home screen opens with the tiles for your work.", "የመነሻ ገጽዎ ለሥራዎ የሚያስፈልጉ ምልክቶችን ይዞ ይከፈታል።"))
screen("home", r"/bahmni/home/(index\.html)?#/dashboard",
       ("Home", "መነሻ"),
       [("Each tile opens one part of the system. You only see the tiles your role needs.", "እያንዳንዱ ምልክት አንድ የሲስተሙን ክፍል ይከፍታል። ሚናዎ የሚፈልጋቸውን ብቻ ያያሉ።"),
        ("Press the ? button on any screen for help.", "በማንኛውም ገጽ ለእገዛ ? ን ይጫኑ።")],
       ("Open the tile for the task in front of you.", "ለያዙት ሥራ የሚሆነውን ምልክት ይክፈቱ።"),
       role_next={
           "Shone Registration Clerk": ("Open Registration to find or register the patient.", "ታካሚውን ለማግኘት ወይም ለመመዝገብ «ምዝገባ»ን ይክፈቱ።"),
           "Shone Triage Nurse": ("Open Clinical, find the patient in the queue and record vital signs.", "«ክሊኒካል»ን ይክፈቱ፣ ታካሚውን በወረፋው ያግኙና የሕይወት ምልክቶችን ይመዝግቡ።"),
           "Shone Lab Technician": ("Open the lab system (OpenELIS) to see new test orders.", "አዲስ የምርመራ ትዕዛዞችን ለማየት የላብ ሲስተሙን (OpenELIS) ይክፈቱ።"),
           "Shone Radiology Technician": ("Open Orders to see imaging requests waiting for you.", "የሚጠብቁዎትን የምስል ጥያቄዎች ለማየት «ትዕዛዞች»ን ይክፈቱ።"),
           "Shone Ward Nurse": ("Open In-patient to see your ward and beds.", "ዋርድዎንና አልጋዎችን ለማየት «ተኝቶ ሕክምና»ን ይክፈቱ።"),
       })
screen("reg-search", r"/bahmni/registration/.*#/search",
       ("Find a patient", "ታካሚ ፈልግ"),
       [("Search by patient ID, name or phone number first. Most patients have come before.", "መጀመሪያ በታካሚ መለያ፣ በስም ወይም በስልክ ቁጥር ይፈልጉ። አብዛኞቹ ታካሚዎች ከዚህ በፊት መጥተዋል።"),
        ("If you find the patient, open the record and start the visit.", "ታካሚውን ካገኙ መዝገቡን ከፍተው ጉብኝቱን ይጀምሩ።"),
        ("Only if there is no record, press Create New.", "መዝገብ ከሌለ ብቻ «አዲስ ፍጠር» ይጫኑ።")],
       ("Open the patient and start today's visit (OPD, Emergency…).", "ታካሚውን ከፍተው የዛሬውን ጉብኝት (OPD፣ ድንገተኛ…) ይጀምሩ።"),
       roles=["Shone Registration Clerk", "Shone Records Officer"], lesson="registration")
screen("reg-new", r"/bahmni/registration/.*#/patient/new",
       ("Register a new patient", "አዲስ ታካሚ መመዝገብ"),
       [("Write the name in the order the patient uses: first name, father's name, grandfather's name.", "ስሙን ታካሚው በሚጠቀምበት ቅደም ተከተል ይጻፉ፦ ስም፣ የአባት ስም፣ የአያት ስም።"),
        ("Enter sex and age or date of birth. If only the age is known, type the age.", "ጾታና ዕድሜ ወይም የትውልድ ቀን ያስገቡ። ዕድሜ ብቻ ከታወቀ ዕድሜውን ይጻፉ።"),
        ("Add the phone number and national ID (Fayda) if the patient has them.", "ታካሚው ካለው ስልክ ቁጥርና ብሔራዊ መታወቂያ (ፋይዳ) ያስገቡ።"),
        ("Take the patient's photo with the camera button, or upload a picture from the computer.", "በካሜራ ቁልፉ የታካሚውን ፎቶ ያንሱ ወይም ከኮምፒውተሩ ምስል ይጫኑ።"),
        ("Add the address (kebele/village), then press Save.", "አድራሻ (ቀበሌ/መንደር) ያስገቡ፣ ከዚያ «አስቀምጥ» ይጫኑ።")],
       ("After saving, start the visit and print the card. Send the patient to triage.", "ካስቀመጡ በኋላ ጉብኝቱን ይጀምሩና ካርዱን ያትሙ። ታካሚውን ወደ ትሪያጅ ይላኩ።"),
       roles=["Shone Registration Clerk"], lesson="registration")
screen("reg-edit", r"/bahmni/registration/.*#/patient/[0-9a-f-]{36}(?!/visit)",
       ("Patient record", "የታካሚ መዝገብ"),
       [("Check the name, age and phone with the patient. Fix anything wrong.", "ስም፣ ዕድሜና ስልክን ከታካሚው ጋር ያረጋግጡ። የተሳሳተውን ያስተካክሉ።"),
        ("Fill in missing details: phone number, national ID and photo.", "የጎደሉትን ይሙሉ፦ ስልክ ቁጥር፣ ብሔራዊ መታወቂያና ፎቶ።"),
        ("Choose the visit type at the bottom and press Start visit.", "ከታች የጉብኝት ዓይነቱን ይምረጡና «ጉብኝት ጀምር» ይጫኑ።")],
       ("Send the patient to triage (or straight to emergency if very sick).", "ታካሚውን ወደ ትሪያጅ ይላኩ (በጣም ከታመመ ቀጥታ ወደ ድንገተኛ)።"),
       roles=["Shone Registration Clerk"], lesson="registration")
screen("reg-visit", r"/bahmni/registration/.*#/patient/[0-9a-f-]{36}/visit",
       ("Visit details", "የጉብኝት ዝርዝር"),
       [("Record the fee/payment details the hospital asks for at registration.", "ሆስፒታሉ በምዝገባ የሚጠይቀውን የክፍያ መረጃ ይመዝግቡ።"),
        ("Print the registration card if this is the first visit.", "የመጀመሪያ ጉብኝት ከሆነ የምዝገባ ካርዱን ያትሙ።")],
       ("Send the patient to triage.", "ታካሚውን ወደ ትሪያጅ ይላኩ።"), roles=["Shone Registration Clerk"], lesson="registration")
screen("clin-search", r"/bahmni/clinical/.*#/[^/]+/patient/search",
       ("Patient queue", "የታካሚ ወረፋ"),
       [("Tabs show patients waiting, active and admitted in your department.", "ትሮቹ በክፍልዎ የሚጠብቁ፣ ንቁና የተኙ ታካሚዎችን ያሳያሉ።"),
        ("Search by name or ID, or click the patient in the list.", "በስም ወይም በመለያ ይፈልጉ ወይም ታካሚውን ከዝርዝሩ ይጫኑ።")],
       ("Open the patient's dashboard.", "የታካሚውን ዳሽቦርድ ይክፈቱ።"), lesson="consultation")
screen("clin-dashboard", r"/bahmni/clinical/.*#/[^/]+/patient/[0-9a-f-]{36}/dashboard",
       ("Patient dashboard", "የታካሚ ዳሽቦርድ"),
       [("Read the summary first: allergies, diagnoses, current medicines, recent lab results.", "መጀመሪያ ማጠቃለያውን ያንብቡ፦ አለርጂ፣ ምርመራዎች፣ ወቅታዊ መድኃኒቶች፣ የቅርብ የላብ ውጤቶች።"),
        ("Press Consultation (top right) to write today's notes, orders and medicines.", "የዛሬውን ማስታወሻ፣ ትዕዛዝና መድኃኒት ለመጻፍ «ምክክር» (ከላይ በቀኝ) ይጫኑ።"),
        ("Visits on the left show past records.", "በግራ ያሉት ጉብኝቶች ያለፉ መዝገቦችን ያሳያሉ።")],
       ("Open Consultation.", "«ምክክር»ን ይክፈቱ።"),
       role_next={"Shone Triage Nurse": ("Open Consultation → Observations and record vital signs.", "«ምክክር» → «ምልከታዎች» ከፍተው የሕይወት ምልክቶችን ይመዝግቡ።")},
       lesson="consultation")
screen("clin-obs", r"/bahmni/clinical/.*#/[^/]+/patient/[0-9a-f-]{36}/(concept-set-group|consultation.*observations)",
       ("Observations", "ምልከታዎች"),
       [("Fill the form: vital signs, chief complaint, history, examination.", "ቅጹን ይሙሉ፦ የሕይወት ምልክቶች፣ ዋና ቅሬታ፣ ታሪክ፣ ምርመራ።"),
        ("Numbers outside the normal range turn red — check them again.", "ከመደበኛ ክልል ውጭ ያሉ ቁጥሮች ቀይ ይሆናሉ — እንደገና ያረጋግጡ።"),
        ("Press Save (bottom right) before you leave.", "ከመውጣትዎ በፊት «አስቀምጥ» (ከታች በቀኝ) ይጫኑ።")],
       ("Doctor: go to Diagnoses. Triage nurse: save, then send the patient to the right OPD room.", "ሐኪም፦ ወደ «ምርመራዎች» ይሂዱ። የትሪያጅ ነርስ፦ ያስቀምጡና ታካሚውን ወደ ትክክለኛው የOPD ክፍል ይላኩ።"),
       role_next={"Shone Triage Nurse": ("Save, then send the patient to the OPD room or emergency the triage level calls for.", "ያስቀምጡ፣ ከዚያ ታካሚውን የትሪያጅ ደረጃው ወደሚጠይቀው የOPD ክፍል ወይም ድንገተኛ ይላኩ።")},
       lesson="consultation")
screen("clin-diagnosis", r"/bahmni/clinical/.*#/.*/diagnosis",
       ("Diagnoses", "ምርመራዎች"),
       [("Type 3 letters of the diagnosis and choose from the list (coded diagnoses count in reports).", "የምርመራውን 3 ፊደላት ይጻፉና ከዝርዝሩ ይምረጡ (ኮድ ያላቸው ምርመራዎች በሪፖርት ይቆጠራሉ)።"),
        ("Mark Primary or Secondary, and Presumed or Confirmed.", "«ዋና» ወይም «ሁለተኛ»፣ «የተጠረጠረ» ወይም «የተረጋገጠ» ይምረጡ።")],
       ("Next: Orders for lab or imaging, or Medications.", "ቀጣይ፦ ለላብ ወይም ለምስል «ትዕዛዞች»፣ ወይም «መድኃኒቶች»።"), lesson="consultation")
screen("clin-orders", r"/bahmni/clinical/.*#/.*/(orders|investigation)",
       ("Lab and imaging orders", "የላብና የምስል ትዕዛዞች"),
       [("Pick the tests from the panels or search by name.", "ምርመራዎችን ከፓነሎቹ ይምረጡ ወይም በስም ይፈልጉ።"),
        ("Mark Urgent only when the result is needed now.", "ውጤቱ አሁን ሲያስፈልግ ብቻ «አስቸኳይ» ይበሉ።"),
        ("Save. The lab and radiology see the order at once.", "ያስቀምጡ። ላብና ራዲዮሎጂ ትዕዛዙን ወዲያው ያያሉ።")],
       ("Send the patient to the lab (sample) or imaging. Results come back to this dashboard.", "ታካሚውን ወደ ላብ (ናሙና) ወይም ምስል ይላኩ። ውጤቶች ወደዚህ ዳሽቦርድ ይመለሳሉ።"),
       lesson="consultation")
screen("clin-treatment", r"/bahmni/clinical/.*#/.*/treatment",
       ("Medications", "መድኃኒቶች"),
       [("Search the drug, then fill dose, how often, route and how many days.", "መድኃኒቱን ይፈልጉ፣ ከዚያ መጠን፣ በቀን ስንት ጊዜ፣ መንገድና ለስንት ቀን ይሙሉ።"),
        ("Check the quantity before you add it.", "ከመጨመርዎ በፊት ብዛቱን ያረጋግጡ።"),
        ("Save. The pharmacy sees the prescription.", "ያስቀምጡ። ፋርማሲው የመድኃኒት ማዘዣውን ያያል።")],
       ("Decide the disposition: discharge home, admit, or refer.", "ውሳኔ ይስጡ፦ ወደ ቤት ማሰናበት፣ ማስተኛት ወይም መላክ።"), lesson="consultation")
screen("clin-disposition", r"/bahmni/clinical/.*#/.*/disposition",
       ("Disposition", "ውሳኔ"),
       [("Choose: Discharge, Admit, Transfer or Refer, and write a short note.", "ይምረጡ፦ ማሰናበት፣ ማስተኛት፣ ማዛወር ወይም መላክ፣ አጭር ማስታወሻም ይጻፉ።"),
        ("Save the consultation.", "ምክክሩን ያስቀምጡ።")],
       ("Admit → ward nurse assigns a bed. Discharge → patient goes to pharmacy, then home.", "ማስተኛት → የዋርድ ነርስ አልጋ ይመድባል። ማሰናበት → ታካሚው ወደ ፋርማሲ፣ ከዚያ ወደ ቤት።"),
       lesson="consultation")
screen("adt", r"/bahmni/(adt|bedmanagement)/",
       ("In-patient (beds)", "ተኝቶ ሕክምና (አልጋዎች)"),
       [("Patients the doctor decided to admit appear in the To Admit list.", "ሐኪሙ እንዲተኙ የወሰናቸው ታካሚዎች «የሚተኙ» ዝርዝር ውስጥ ይታያሉ።"),
        ("Open the patient, choose the ward and a free bed, and press Admit.", "ታካሚውን ይክፈቱ፣ ዋርዱንና ነፃ አልጋ ይምረጡ፣ «አስተኛ» ይጫኑ።"),
        ("Use Transfer to move beds, Discharge when the doctor discharges.", "አልጋ ለመቀየር «አዛውር»፣ ሐኪሙ ሲያሰናብት «አሰናብት» ይጠቀሙ።")],
       ("Record ward observations and give drugs from the drug chart.", "የዋርድ ምልከታ ይመዝግቡ፣ ከመድኃኒት ቻርቱ መድኃኒት ይስጡ።"),
       roles=["Shone Ward Nurse", "Shone ICU Nurse", "Shone NICU Nurse", "Shone Midwife"], lesson="ward")
screen("ipd", r"/bahmni/ipd/",
       ("Ward care view", "የዋርድ እንክብካቤ ገጽ"),
       [("See all patients in your ward and what is due now.", "በዋርድዎ ያሉ ታካሚዎችንና አሁን መደረግ ያለበትን ያዩ።"),
        ("Tick medicines as given on time; write a note if a dose was missed.", "መድኃኒት በሰዓቱ ሲሰጥ ምልክት ያድርጉ፤ ያመለጠ መጠን ካለ ማስታወሻ ይጻፉ።")],
       ("Tell the doctor about any warning signs.", "ማንኛውንም የአደጋ ምልክት ለሐኪሙ ይንገሩ።"), lesson="ward")
screen("orders", r"/bahmni/orders/",
       ("Imaging and other orders", "የምስልና ሌሎች ትዕዛዞች"),
       [("Find the patient with a waiting imaging order.", "የሚጠብቅ የምስል ትዕዛዝ ያለውን ታካሚ ያግኙ።"),
        ("Do the X-ray or ultrasound, then mark the order done and write the findings.", "ኤክስሬይ ወይም አልትራሳውንድ ይሥሩ፣ ከዚያ ትዕዛዙ እንደተሠራ ምልክት ያድርጉና ግኝቱን ይጻፉ።")],
       ("Upload the images in Radiology Upload; the doctor sees them on the dashboard.", "ምስሎቹን በ«ራዲዮሎጂ መጫኛ» ይጫኑ፤ ሐኪሙ በዳሽቦርዱ ያያቸዋል።"),
       roles=["Shone Radiology Technician"], lesson="imaging")
screen("documents", r"/bahmni/document-upload/",
       ("Upload documents and images", "ሰነዶችንና ምስሎችን መጫን"),
       [("Find the patient, choose the visit, and add the scanned file or image.", "ታካሚውን ያግኙ፣ ጉብኝቱን ይምረጡ፣ የተቃኘውን ፋይል ወይም ምስል ይጨምሩ።"),
        ("Pick the right type (e.g. X-ray, referral letter) and Save.", "ትክክለኛውን ዓይነት (ለምሳሌ ኤክስሬይ፣ የሪፈራል ደብዳቤ) ይምረጡና ያስቀምጡ።")],
       ("The file appears in the patient's record for doctors.", "ፋይሉ ለሐኪሞች በታካሚው መዝገብ ይታያል።"), lesson="imaging")
screen("ot", r"/bahmni/ot/",
       ("Operating theatre", "የቀዶ ሕክምና ክፍል"),
       [("The schedule shows theatre blocks and the surgeries booked in each.", "መርሐ ግብሩ የቀዶ ክፍል ጊዜዎችንና በእያንዳንዱ የተያዙ ቀዶ ሕክምናዎችን ያሳያል።"),
        ("Surgeon: add a surgery to a block with the procedure and the team.", "የቀዶ ሐኪም፦ ቀዶ ሕክምናን ከሂደቱና ከቡድኑ ጋር በጊዜው ላይ ይጨምሩ።"),
        ("After the operation, set the actual time and mark it Completed.", "ከቀዶው በኋላ ትክክለኛ ሰዓቱን ያስገቡና «ተጠናቋል» ያድርጉ።")],
       ("Write the operation note and post-op orders in Clinical.", "የቀዶ ማስታወሻና የድኅረ ቀዶ ትዕዛዞችን በ«ክሊኒካል» ይጻፉ።"),
       roles=["Shone Surgeon", "Shone Theatre Staff"], lesson="theatre")
screen("appointments", r"/appointments/",
       ("Appointments", "ቀጠሮዎች"),
       [("Choose the service and day, then add the patient in a free slot.", "አገልግሎቱንና ቀኑን ይምረጡ፣ ታካሚውን በነፃ ቦታ ይጨምሩ።"),
        ("On the day, mark the patient Checked-in when they arrive.", "በቀኑ ታካሚው ሲደርስ «ገብቷል» ያድርጉ።")],
       ("Missed appointments show in the list — call the patient.", "ያመለጡ ቀጠሮዎች በዝርዝሩ ይታያሉ — ታካሚውን ይደውሉ።"), lesson="appointments")
screen("reports", r"/bahmni/reports/",
       ("Reports", "ሪፖርቶች"),
       [("Pick a report and the dates, choose the format, and press Run.", "ሪፖርትና ቀኖቹን ይምረጡ፣ ቅርጸቱን ይምረጡ፣ «አስኪድ» ይጫኑ።"),
        ("Large reports go to My Reports; download them there when ready.", "ትልልቅ ሪፖርቶች ወደ «ሪፖርቶቼ» ይሄዳሉ፤ ሲዘጋጁ ከዚያ ያውርዱ።")],
       ("Share reports only with people allowed to see them.", "ሪፖርቶችን ለማየት ለተፈቀደላቸው ብቻ ያጋሩ።"), lesson="management")
screen("admin", r"/bahmni/admin/",
       ("Administration", "አስተዳደር"),
       [("CSV upload, order sets and the audit log live here.", "የCSV መጫኛ፣ የትዕዛዝ ስብስቦችና የኦዲት መዝገብ እዚህ ይገኛሉ።"),
        ("Staff activity reports and the language dictionary are in the EMR Portal.", "የሠራተኞች ሪፖርትና የቋንቋ መዝገበ ቃላት በEMR ፖርታሉ ውስጥ ናቸው።")],
       ("Open the EMR Portal from the ? panel.", "EMR ፖርታሉን ከ ? ፓነሉ ይክፈቱ።"), lesson="admin")
screen("lab", r"/openelis/",
       ("Laboratory (OpenELIS)", "ላቦራቶሪ (OpenELIS)"),
       [("New orders from doctors arrive in the sample collection list.", "ከሐኪሞች የሚመጡ አዲስ ትዕዛዞች በናሙና መሰብሰቢያ ዝርዝር ይደርሳሉ።"),
        ("Collect the sample, label it with the accession number, and mark it collected.", "ናሙናውን ይውሰዱ፣ በመለያ ቁጥሩ ምልክት ያድርጉ፣ «ተሰብስቧል» ያድርጉ።"),
        ("Enter the results, then validate. Validated results go to the doctor automatically.", "ውጤቶቹን ያስገቡ፣ ከዚያ ያረጋግጡ። የተረጋገጡ ውጤቶች በራሳቸው ወደ ሐኪሙ ይሄዳሉ።")],
       ("Tell the doctor at once about any critical result.", "ማንኛውንም አደገኛ ውጤት ወዲያው ለሐኪሙ ይንገሩ።"),
       roles=["Shone Lab Technician", "Shone Lab Head"], lesson="lab")

screen("odoo-cashier", r"^/never-matches-odoo-cashier$",
       ("Cashier (Odoo)", "ገንዘብ ተቀባይ (Odoo)"),
       [("Open Sales → Quotations. Orders for the patient arrive here by themselves (tests, drugs, services).", "ሽያጭ → ጥቅሶችን ይክፈቱ። የታካሚው የባህምኒ ትዕዛዞች (ምርመራ፣ መድኃኒት፣ አገልግሎት) በራሳቸው ይደርሳሉ።"),
        ("Search the patient by name or ID. Check the price list: Cash, CBHI, Credit, Free or Staff.", "ታካሚውን በስም ወይም በመለያ ይፈልጉ። የዋጋ ዝርዝሩን ያረጋግጡ፦ ጥሬ ገንዘብ፣ CBHI፣ ዱቤ፣ ነፃ ወይም ሠራተኛ።"),
        ("Add the card, consultation or bed-days if needed, then Confirm. The invoice is made automatically.", "ካርድ፣ ምክክር ወይም የአልጋ ቀናት ካስፈለገ ይጨምሩ፣ ከዚያ «አረጋግጥ»። ደረሰኙ በራሱ ይዘጋጃል።"),
        ("Register the payment on the right journal: Cash, CBHI claims or Credit. Print the receipt.", "ክፍያውን በትክክለኛው መዝገብ ያስመዝግቡ፦ ጥሬ ገንዘብ፣ CBHI ወይም ዱቤ። ደረሰኙን ያትሙ።")],
       ("Send the patient to the lab, imaging or pharmacy with the receipt.", "ታካሚውን ከደረሰኙ ጋር ወደ ላብ፣ ምስል ወይም ፋርማሲ ይላኩ።"),
       roles=["Shone Cashier"], lesson="billing")
screen("odoo-dispense", r"^/never-matches-odoo-dispense$",
       ("Dispensing (Odoo)", "መድኃኒት መስጠት (Odoo)"),
       [("Prescriptions from doctors arrive as quotations in the Pharmacy shop.", "ከሐኪሞች የሚመጡ ማዘዣዎች በፋርማሲ ሱቅ እንደ ጥቅስ ይደርሳሉ።"),
        ("Check the paid status, give the medicines and confirm the delivery.", "የክፍያ ሁኔታውን ያረጋግጡ፣ መድኃኒቶቹን ይስጡ፣ ማድረሱን ያረጋግጡ።"),
        ("Stock goes down by itself. Use the batch with the nearest expiry first.", "ክምችት በራሱ ይቀንሳል። ቀድሞ የሚያበቃውን ባች በመጀመሪያ ይጠቀሙ።")],
       ("Explain how to take each medicine before the patient leaves.", "ታካሚው ከመሄዱ በፊት እያንዳንዱን መድኃኒት እንዴት እንደሚወስድ ያስረዱ።"),
       roles=["Shone Pharmacist"], lesson="pharmacy")
screen("odoo-stock", r"^/never-matches-odoo-stock$",
       ("Drug store and stock (Odoo)", "የመድኃኒት መጋዘንና ክምችት (Odoo)"),
       [("Receive deliveries in Inventory → Receipts, with batch numbers and expiry dates.", "ገቢ ዕቃዎችን በክምችት → ገቢዎች ከባች ቁጥርና ማብቂያ ቀን ጋር ይቀበሉ።"),
        ("Move stock to the pharmacy with an internal transfer.", "ክምችትን በውስጣዊ ዝውውር ወደ ፋርማሲ ያዛውሩ።"),
        ("The ? panel and the portal show items below their minimum. Order before they run out.", "? ፓነሉና ፖርታሉ ከዝቅተኛው በታች ያሉ ዕቃዎችን ያሳያሉ። ከማለቃቸው በፊት ይዘዙ።"),
        ("Count the stock every month and enter the counts in Inventory → Physical inventory.", "በየወሩ ክምችቱን ይቁጠሩና በክምችት → አካላዊ ቆጠራ ያስገቡ።")],
       ("Report expired or damaged items to the pharmacy head.", "ያበቁ ወይም የተበላሹ ዕቃዎችን ለፋርማሲ ኃላፊ ያሳውቁ።"),
       roles=["Shone Store Keeper"], lesson="stock")

JOURNEY = [
    (("Registration", "ምዝገባ"), ("Find or register, start the visit, print the card.", "ያግኙ ወይም ይመዝግቡ፣ ጉብኝት ይጀምሩ፣ ካርድ ያትሙ።")),
    (("Triage", "ትሪያጅ"), ("Vital signs, complaint, urgency.", "የሕይወት ምልክቶች፣ ቅሬታ፣ አጣዳፊነት።")),
    (("OPD or Emergency", "OPD ወይም ድንገተኛ"), ("Consultation, diagnosis, orders, medicines.", "ምክክር፣ ምርመራ፣ ትዕዛዝ፣ መድኃኒት።")),
    (("Lab and Imaging", "ላብና ምስል"), ("Samples, X-ray, ultrasound; results return to the doctor.", "ናሙና፣ ኤክስሬይ፣ አልትራሳውንድ፤ ውጤቶች ወደ ሐኪሙ ይመለሳሉ።")),
    (("Decision", "ውሳኔ"), ("Discharge, admit, theatre or refer.", "ማሰናበት፣ ማስተኛት፣ ቀዶ ሕክምና ወይም መላክ።")),
    (("Cashier", "ገንዘብ ተቀባይ"), ("Bill made from the orders; pay by cash, CBHI or credit.", "ደረሰኝ ከትዕዛዞቹ ይዘጋጃል፤ በጥሬ ገንዘብ፣ በCBHI ወይም በዱቤ ይከፈላል።")),
    (("Pharmacy", "ፋርማሲ"), ("Medicines given with instructions.", "መድኃኒት ከመመሪያ ጋር ይሰጣል።")),
    (("Ward / Theatre", "ዋርድ / ቀዶ ክፍል"), ("Bed, drug chart, surgery, discharge.", "አልጋ፣ የመድኃኒት ቻርት፣ ቀዶ ሕክምና፣ ስንብት።")),
    (("Follow-up", "ክትትል"), ("Book the next appointment.", "ቀጣዩን ቀጠሮ ይያዙ።")),
]

LESSONS = {
    "registration": ("Registration and records", "ምዝገባና መዝገብ"),
    "consultation": ("Consultation (triage, OPD, emergency)", "ምክክር (ትሪያጅ፣ OPD፣ ድንገተኛ)"),
    "ward": ("Ward, ICU, NICU and maternity", "ዋርድ፣ ICU፣ NICU እና ወሊድ"),
    "lab": ("Laboratory", "ላቦራቶሪ"),
    "imaging": ("Imaging and documents", "ምስልና ሰነዶች"),
    "theatre": ("Operating theatre", "የቀዶ ሕክምና ክፍል"),
    "appointments": ("Appointments", "ቀጠሮዎች"),
    "management": ("Reports and management", "ሪፖርትና ማኔጅመንት"),
    "admin": ("Administration", "አስተዳደር"),
    "billing": ("Billing and payments (Odoo)", "ክፍያና ደረሰኝ (Odoo)"),
    "pharmacy": ("Pharmacy dispensing (Odoo)", "የፋርማሲ መድኃኒት አሰጣጥ (Odoo)"),
    "stock": ("Drug store and stock (Odoo)", "የመድኃኒት መጋዘንና ክምችት (Odoo)"),
}
ROLE_LESSONS = {
    "Registration Clerk": ["registration", "appointments"], "Records Officer": ["registration", "imaging", "management"],
    "Triage Nurse": ["consultation"], "OPD Nurse": ["consultation"], "OPD Doctor": ["consultation", "appointments"],
    "Emergency Nurse": ["consultation", "ward"], "Emergency Doctor": ["consultation", "ward"],
    "Ward Nurse": ["ward"], "Ward Doctor": ["consultation", "ward"], "ICU Nurse": ["ward"], "NICU Nurse": ["ward"],
    "Midwife": ["ward", "consultation"], "ANC Midwife": ["consultation", "appointments"], "ART Nurse": ["consultation", "appointments"],
    "Surgeon": ["theatre", "consultation", "ward"], "Theatre Staff": ["theatre"], "Lab Technician": ["lab"], "Lab Head": ["lab", "management"],
    "Radiology Technician": ["imaging"], "Pharmacist": ["pharmacy", "stock"], "Store Keeper": ["stock"], "Cashier": ["billing", "registration"],
    "Auditor": ["management", "admin", "billing"], "HR Officer": [], "Quality Officer": ["management"], "Management": ["management"],
    "Dictionary Admin": ["admin"], "Super Admin": ["admin", "management"],
}


DEPARTMENTS = os.path.join(HERE, "..", "roles-and-access", "departments.csv")


def read_departments(path):
    """Departments come from the facility's own file, so every hospital or clinic shows its own."""
    out = []
    with open(path, encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            out.append({"name": row["location_name"], "names": {"en": row["location_name"], "am": row.get("amharic_name") or row["location_name"]},
                        "section": row.get("section", ""), "roles": [x for x in (row.get("roles_working_here") or "").split(";") if x]})
    return out


def build_content_only(departments_csv, apps_dir):
    """Rebuild only content.json (screens, roles, this facility's departments) into a config folder."""
    global DEPARTMENTS
    DEPARTMENTS = departments_csv
    return build(apps_out=apps_dir, write_words=False)


def build(apps_out=None, write_words=True):
    en, am = {}, {}
    for k, (e, a) in UI.items():
        en[f"UI_{k}"], am[f"UI_{k}"] = e, a
    import importlib.util  # the front desk, queue slip and patient card words
    spec = importlib.util.spec_from_file_location("deskwords", os.path.join(HERE, "..", "portal", "deskwords.py"))
    desk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(desk)
    for k, (e, a) in desk.WORDS.items():
        en[f"UI_DESK_{k}"], am[f"UI_DESK_{k}"] = e, a
    screens = []
    for s in S:
        key = s["id"].upper().replace("-", "_")
        en[f"S_{key}_TITLE"], am[f"S_{key}_TITLE"] = s["title"]
        steps = []
        for i, (e, a) in enumerate(s["steps"], 1):
            en[f"S_{key}_STEP{i}"], am[f"S_{key}_STEP{i}"] = e, a
            steps.append(f"S_{key}_STEP{i}")
        en[f"S_{key}_NEXT"], am[f"S_{key}_NEXT"] = s["next"]
        role_next = {}
        for role, (e, a) in s["role_next"].items():
            rk = f"S_{key}_NEXT_{role.replace('Shone ', '').upper().replace(' ', '_')}"
            en[rk], am[rk] = e, a
            role_next[role] = rk
        screens.append({"id": s["id"], "pattern": s["pattern"], "title": f"S_{key}_TITLE", "steps": steps,
                        "next": f"S_{key}_NEXT", "role_next": role_next, "roles": s["roles"], "lesson": s["lesson"]})
    journey = []
    for i, ((te, ta), (de, da)) in enumerate(JOURNEY, 1):
        en[f"J{i}_TITLE"], am[f"J{i}_TITLE"] = te, ta
        en[f"J{i}_TEXT"], am[f"J{i}_TEXT"] = de, da
        journey.append({"title": f"J{i}_TITLE", "text": f"J{i}_TEXT"})
    lessons = {}
    for k, (e, a) in LESSONS.items():
        en[f"L_{k.upper()}"], am[f"L_{k.upper()}"] = e, a
        lessons[k] = f"L_{k.upper()}"
    roles = json.load(open(os.path.join(HERE, "..", "roles-and-access", "roles.json"), encoding="utf-8"))["roles"]
    role_out = []
    for r in roles:
        rk = r["name"].replace("Shone ", "").upper().replace(" ", "_")
        en[f"R_{rk}"], am[f"R_{rk}"] = r["name"].replace("Shone ", ""), r["am"]
        en[f"R_{rk}_DOES"], am[f"R_{rk}_DOES"] = r["does"]["en"], r["does"]["am"]
        role_out.append({"name": r["name"], "label": f"R_{rk}", "does": f"R_{rk}_DOES",
                         "lessons": ROLE_LESSONS.get(r["name"].replace("Shone ", ""), [])})
    depts = read_departments(DEPARTMENTS)
    content = {"version": 4, "screens": screens, "journey": journey, "lessons": lessons, "roles": role_out, "departments": depts}
    i18n = os.path.join(OVL, "i18n", "shone-guide")
    apps = apps_out or os.path.join(OVL, "apps", "shone-guide")
    os.makedirs(apps, exist_ok=True)
    if write_words:
        os.makedirs(i18n, exist_ok=True)
        for name, data in (("locale_en.json", en), ("locale_am.json", am)):
            json.dump(data, open(os.path.join(i18n, name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(content, open(os.path.join(apps, "content.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(en)} guide words, {len(screens)} screens, {len(role_out)} roles, {len(depts)} departments")


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3:  # guide_source.py <departments.csv> <config apps/shone-guide folder>
        build_content_only(sys.argv[1], sys.argv[2])
    else:
        build()
