"""Words of the front desk, the queue slip and the patient card.

English and Amharic are complete. Oromo, Tigrinya and Somali have draft words for
what the patient reads (slip and card); a fluent speaker must check them. Every word
can be changed in the portal's language dictionary (screen "shone-guide", keys
UI_DESK_...), and the dictionary wins over what is written here.
"""
WORDS = {  # key: (English, Amharic)
    "title": ("Front desk", "መቀበያ"), "patient": ("Patient", "ታካሚ"), "queue": ("Queue", "ወረፋ"),
    "board": ("Waiting screen", "የመጠበቂያ ማሳያ"), "report": ("Monthly report", "ወርሃዊ ሪፖርት"), "back": ("Back", "ተመለስ"),
    "find": ("Find", "ፈልግ"), "scan": ("Scan card", "ካርድ ቃኝ"), "search": ("Name or card number, or scan the card", "ስም ወይም የካርድ ቁጥር"),
    "sendTo": ("Send to", "ወደ"), "urgent": ("Urgent", "አስቸኳይ"), "card": ("Print card", "ካርድ አትም"), "add": ("Add to queue", "ወረፋ አስይዝ"),
    "none": ("No patient found.", "ታካሚ አልተገኘም።"), "next": ("Call next", "ቀጣይ ጥራ"), "call": ("Call", "ጥራ"), "done": ("Done", "ተጠናቋል"),
    "cancel": ("Remove", "አስወግድ"), "empty": ("Nobody is waiting here.", "እዚህ የሚጠብቅ የለም።"), "full": ("Full screen", "ሙሉ ማሳያ"),
    "nothing": ("No tickets yet today.", "ዛሬ ወረፋ የለም።"), "added": ("Ticket number", "የወረፋ ቁጥር"), "show": ("Show", "አሳይ"),
    "csv": ("Download spreadsheet", "ሰንጠረዥ አውርድ"), "et": ("Ethiopian calendar", "የኢትዮጵያ ዘመን አቆጣጠር"),
    "gc": ("European calendar", "የአውሮፓ ዘመን አቆጣጠር"), "visits": ("Visits", "ጉብኝቶች"), "diagnoses": ("Diagnoses", "ምርመራ ውጤቶች"),
    "total": ("Total", "ድምር"), "nodata": ("Nothing recorded in this month.", "በዚህ ወር የተመዘገበ የለም።"),
    "note": ("A working tally from the records. Check it against the Ministry's current form before sending.",
             "ከመዝገቡ የተቆጠረ ማጠቃለያ ነው። ከመላክዎ በፊት ከሚኒስቴሩ ቅጽ ጋር ያመሳክሩ።"),
    "signin": ("Sign in to the hospital system first, then open this page again.", "መጀመሪያ ወደ ሆስፒታሉ ሲስተም ይግቡ።"),
    "up": ("Move up", "ወደ ላይ"), "down": ("Move down", "ወደ ታች"), "slip": ("Print slip", "ትኬት አትም"),
    "autoprint": ("Print slip", "ትኬት አትም"), "language": ("Language", "ቋንቋ"), "paper": ("Paper size", "የወረቀት መጠን"),
    "width": ("Width in mm", "ስፋት በሚ.ሜ"), "paperAuto": ("Printer's own size", "የአታሚው መጠን"), "custom": ("Other width", "ሌላ ስፋት"),
    "keep": ("Set as hospital default", "ለሆስፒታሉ ነባሪ አድርግ"), "kept": ("Saved as the hospital default.", "ነባሪ ሆኖ ተቀምጧል።"),
    'times': ('Times and delays', 'ጊዜ እና መዘግየት'),
    'lateNow': ('Taking longer than it should, now', 'አሁን ከሚገባው በላይ እየቆዩ ያሉ'),
    'noLate': ('Nothing is late.', 'የዘገየ የለም።'),
    'waiting': ('waiting', 'በመጠበቅ ላይ'),
    'serving': ('being served', 'በአገልግሎት ላይ'),
    'expected': ('expected', 'የሚጠበቀው'),
    'min': ('min', 'ደቂቃ'),
    'whole': ('in hospital', 'በሆስፒታሉ'),
    'why': ('Why?', 'ምክንያት?'),
    'from': ('From', 'ከ'),
    'to': ('To', 'እስከ'),
    'goals': ('Target times (minutes)', 'የዒላማ ጊዜ (ደቂቃ)'),
    'waitT': ('Waiting', 'መጠበቅ'),
    'serveT': ('Service', 'አገልግሎት'),
    'save': ('Save', 'አስቀምጥ'),
    'saved': ('Saved.', 'ተቀምጧል።'),
    'sendNext': ('Send to…', 'ወደ … ላክ'),
    'discharge': ('Discharge', 'አሰናብት'),
    'about': ('about', 'በግምት'),
    'general': ('General', 'አጠቃላይ'),
    'departments': ('Departments', 'ክፍሎች'),
    'cases': ('Cases', 'ሕመሞች'),
    'patientsT': ('Patients', 'ታካሚዎች'),
    'visitsN': ('Visits', 'ጉብኝቶች'),
    'avg': ('Average', 'አማካይ'),
    'med': ('Middle', 'መካከለኛ'),
    'longest': ('Longest', 'ረጅሙ'),
    'over': ('Over target', 'ከዒላማ በላይ'),
    'slowest': ('Takes longest', 'ረጅም ጊዜ የሚወስደው'),
    'dep': ('Department', 'ክፍል'),
    'n': ('Patients', 'ታካሚዎች'),
    'aw': ('Avg wait', 'አማካይ ጥበቃ'),
    'as': ('Avg service', 'አማካይ አገልግሎት'),
    'at': ('Avg total', 'አማካይ ድምር'),
    'target': ('Target', 'ዒላማ'),
    'latep': ('Late %', 'የዘገየ %'),
    'mostly': ('Time goes on', 'ጊዜ የሚጠፋው'),
    'reasons': ('Reasons given', 'የተሰጡ ምክንያቶች'),
    'cse': ('Case', 'ሕመም'),
    'usual': ('Longer than usual', 'ከተለመደው በላይ'),
    'open': ('not finished', 'አልተጠናቀቀም'),
    'lateTag': ('late', 'ዘግይቷል'),
    'arrivedT': ('Arrived', 'የደረሱበት'),
    'inDep': ('In department', 'በክፍሉ'),
    'noSteps': ('Did not pass through the queue.', 'በወረፋ አላለፉም።'),
    # what the patient reads
    "queueNumber": ("Queue number", "የወረፋ ቁጥር"), "before": ("Waiting before you", "ከእርስዎ በፊት የሚጠብቁ"),
    "wait": ("Please wait until your number is called.", "ቁጥርዎ እስኪጠራ ይጠብቁ።"),
    "sex": ("Sex", "ጾታ"), "born": ("Born", "የትውልድ ዘመን"), "bring": ("Bring this card every visit.", "በመጡ ቁጥር ይህን ካርድ ይዘው ይምጡ።"),
    "st_card_office": ("Card office", "ካርድ ክፍል"), "st_triage": ("Triage", "ትሪያጅ"), "st_opd_1": ("OPD 1", "ተመላላሽ 1"),
    "st_opd_2": ("OPD 2", "ተመላላሽ 2"), "st_opd_3": ("OPD 3", "ተመላላሽ 3"), "st_emergency": ("Emergency", "ድንገተኛ"),
    "st_laboratory": ("Laboratory", "ላብራቶሪ"), "st_radiology": ("Radiology", "ራዲዮሎጂ"), "st_pharmacy": ("Pharmacy", "ፋርማሲ"),
    "st_cashier": ("Cashier", "ገንዘብ ተቀባይ"),
}
_PATIENT = ["urgent", "queueNumber", "before", "wait", "sex", "born", "bring", "st_card_office", "st_triage",
            "st_emergency", "st_laboratory", "st_radiology", "st_pharmacy", "st_cashier"]
DRAFTS = {
    "om": ["Ariifachiisaa", "Lakkoofsa tarree", "Isin dura kan eegan", "Hanga lakkoofsi keessan waamamutti eegaa.", "Saala",
           "Bara dhalootaa", "Yeroo dhuftan hunda kaardii kana fidaa.", "Kutaa kaardii", "Tiriyaajii", "Hatattama",
           "Laaboraatorii", "Raadiyooloojii", "Faarmaasii", "Kaashiyeera"],
    "ti": ["ህጹጽ", "ቁጽሪ ወረፋ", "ቅድሜኹም ዝጽበዩ", "ቁጽርኹም ክሳብ ዝጽዋዕ በጃኹም ተጸበዩ።", "ጾታ", "ዓመተ ትውልዲ",
           "ኣብ ነፍሲ ወከፍ ምጽኣት ነዚ ካርድ ሒዝኩም ምጹ።", "ክፍሊ ካርድ", "ትሪያጅ", "ህጹጽ ሓገዝ", "ላቦራቶሪ", "ራድዮሎጂ",
           "ፋርማሲ", "ተቀባሊ ገንዘብ"],
    "so": ["Degdeg", "Lambarka safka", "Dadka kaa horreeya", "Fadlan sug ilaa lambarkaaga laga yeedho.", "Jinsi",
           "Sannadka dhalashada", "Kaarkan keen mar kasta oo aad timaaddo.", "Xafiiska kaarka", "Kala saarista", "Degdegga",
           "Shaybaarka", "Raajada", "Farmashiyaha", "Khasnajiga"],
}


def words(lang, published=None):
    """English, then the built-in words for the language, then the hospital's dictionary."""
    out = {k: v[0] for k, v in WORDS.items()}
    if lang == "am":
        out.update({k: v[1] for k, v in WORDS.items()})
    out.update(zip(_PATIENT, DRAFTS.get(lang, [])))
    for k, v in (published or {}).items():
        if k.startswith("UI_DESK_") and k[8:] in out and isinstance(v, str) and v.strip():
            out[k[8:]] = v
    return out
