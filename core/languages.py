"""Local search vocabulary, shared by both Urdu scripts. No query or user data is cached."""
import re
import unicodedata

# Keys are search terms, never evidence or user-facing legal answers.
_TERMS = {
    "Pakistan Penal Code": "تعزیرات پاکستان|مجموعہ تعزیرات پاکستان|tazeerat e pakistan|tazirat pakistan|تعزیرات",
    "CrPC": "ضابطہ فوجداری|ضابطہ فوجداری پاکستان|zabta faujdari|zabta e faujdari",
    "constitution": "آئین|ائین|دستور|آئینی|aain|aayin|aeen|ain e pakistan|aaini",
    "section": "دفعہ|دفع|دفعات|سیکشن|شق|dafa|dafaa|dafah|dafaah|dafaat",
    "article": "آرٹیکل|ارٹیکل|آرٹيکل",
    "law": "قانون|قانونی|قوانین|qanoon|qanooni|qanun|kanoon|kanun|qawaneen",
    "act": "ایکٹ", "ordinance": "آرڈیننس|ارڈیننس",
    "Pakistan": "پاکستان|پاکستانی", "court": "عدالت|عدالتی|adalat|adaalat",
    "high court": "ہائی کورٹ", "supreme court": "سپریم کورٹ|عدالت عظمی",
    "punishment": "سزا|سزائیں|سزائے|saza|sazaa|sza",
    "imprisonment": "قید|جیل|qaid|jail", "fine": "جرمانہ|jurmana",
    "theft": "چوری|chori|choree|chori karna", "robbery": "ڈکیتی|dakaiti",
    "qatl-i-amd": "قتل عمد|قتل عامد|qatl e amd|qatl i amd|qatl amd|qatal e amd",
    "murder": "قتل|qatl|qatal", "death": "موت|وفات|maut|wafat",
    "cheating": "دھوکا دہی|دھوکہ دہی|دھوکہ|دھوکا|dhoka dahi|dhokha dahi|dhoka|dhokha",
    "fraud": "فراڈ|فریب|fareb",
    "criminal breach of trust": "خیانت مجرمانہ|امانت میں خیانت|amanat mein khayanat|amanat me khianat|khayanat e mujrimana",
    "defamation": "ہتک عزت|بدنامی|hatak e izzat|hatak izzat|badnami",
    "cognizable": "قابل دست اندازی پولیس|قابل دست اندازی|qabil e dast andazi police|qabil e dast andazi",
    "offence": "جرم|جرائم|jurm|jaraim", "accused": "ملزم|mulzim", "trial": "مقدمہ|muqadma",
    "arrest": "گرفتاری|گرفتار|پکڑ|پکڑا|گرفتاریاں|giriftari|giraftari|giraftar|giriftar|griftari|pakar|pakad|pakra|pakda",
    "release": "رہا|رہائی|riha|rihai|reha|rehai",
    "custody": "تحویل|tahweel", "investigation": "تفتیش|تحقیقات|tafteesh|tehqeeq",
    "kidnapping": "اغوا|اغواء|aghwa", "assault": "حملہ|hamla", "injury": "چوٹ|زخم|chot|zakham",
    "threat": "دھمکی|دھمکیاں|dhamki|dhamkian", "bribery": "رشوت|rishwat",
    "detention": "حراست|نظربندی|hirasat", "police": "پولیس", "warrant": "وارنٹ|warant",
    "bail": "ضمانت|zamanat|zamaanat|zmanat|jamanat|zamanath",
    "bailable": "قابل ضمانت|qabil e zamanat|qabil zamanat",
    "non-bailable": "ناقابل ضمانت|نا قابل ضمانت|na qabil e zamanat|naqabil e zamanat|na qabil zamanat",
    "FIR": "ایف آئی آر|ایف ائی ار|ایف آئی ار", "evidence": "ثبوت|شہادت|saboot",
    "witness": "گواہ|گواہی|gawah", "lawyer": "وکیل|wakeel|vakil",
    "rights": "حقوق|حق|haq|haqq|huqooq|haqooq|huquq",
    "fundamental": "بنیادی|bunyadi|buniadi",
    "free": "مفت|مفت میں|muft", "compulsory": "لازمی|lazmi",
    "unlawful": "غیر قانونی|ناجائز|ghair qanooni|ghair qanuni|najaiz",
    "prohibited": "ممنوع|منع|mamnu|mamnoo|mana hai",
    "enforceable": "قابل نفاذ|قابل عمل|qabil e nifaz|qabil e amal",
    "invalid": "غیر معتبر|غلط|ghalat|galat",
    "protection": "تحفظ|حفاظت|tahaffuz|tahafuz|hifazat",
    "life": "جان|زندگی|jaan|zindagi", "liberty": "آزادی|ازادی|azadi|azaadi",
    "freedom of speech": "اظہار رائے کی آزادی|آزادی اظہار|اظہار رائے|izhar e raye|azadi e izhar|izhar e rai",
    "press": "صحافت|sahafat", "privacy": "رازداری|نجی زندگی|raazdari",
    "citizens": "شہری|شہریوں|shehri|shehrion|shehriyon",
    "equality": "مساوات|برابری|برابر|barabari|barabar|masawat",
    "education": "تعلیم|تعلیمی|taleem|talim", "religion": "مذہب|mazhab",
    "property": "جائیداد|جایداد|املاک|ملکیت|jaidad|jaidaad|jaydad|milkiyat",
    "land": "زمین|zameen", "compulsory acquisition": "جبری حصول|جبری طور پر حاصل|zabardasti hasil|jabri husool",
    "compensation": "معاوضہ|ہرجانہ|muawza|harjana",
    "contract": "معاہدہ|معاہدے|معاہدوں|معاہدات|muahida|moahida|muahda|muahiday|muahide|معاھدہ",
    "agreement": "اتفاق|اقرار نامہ|ایگریمنٹ", "valid": "جائز|درست|معتبر|jaiz|jaaiz|durust",
    "void": "باطل|کالعدم|batil", "conditions": "شرائط|شرط|sharait|sharaait|shart",
    "competent": "اہل|اہلیت|ahl|ehil|ahliyat|ehliat", "breach": "خلاف ورزی|خلاف ورزی کرنے|khilaf warzi",
    "consent": "رضامندی|رضا مندی|razamandi", "coercion": "جبر|زبردستی|jabar|zabardasti",
    "prohibition": "پابندی|پابندیاں|pabandi|paabandi",
    "restraint": "پابندی لگانے|پابندی لگانا|روک|pabandi lagane|paabandi lagane|pabandi lagana|rok",
    "permission": "اجازت|ijazat|ijaazat", "required": "ضروری|لازم|zaroori|zaruri|lazmi",
    "marriage": "شادی|نکاح|shaadi|shadi|nikah|nikaah",
    "registration": "رجسٹریشن|اندراج|indraj", "divorce talaq": "طلاق|talaq|talaaq|talak",
    "dower": "حق مہر|مہر|haq mehr|haq meher|haq mahr|mehar",
    "polygamy": "دوسری شادی|تعدد ازدواج|doosri shadi|dusri shaadi|dusri shadi",
    "maintenance": "نان نفقہ|خرچہ|naan nafqa|nan nafaqa|kharcha", "wife": "بیوی|biwi",
    "husband": "شوہر|shohar", "woman": "عورت|خاتون|aurat", "women": "خواتین|khawateen",
    "child": "بچہ|بچے|بچوں|bacha|bachay|bachon|bachchon|bache", "minor": "نابالغ|nabaligh",
    "inheritance": "وراثت|ورثہ|virasat|wirasat", "notice": "نوٹس",
    "company": "کمپنی", "companies": "کمپنیز|کمپنیاں", "private": "نجی|پرائیویٹ|niji",
    "public": "پبلک|عوامی", "single member": "ایک رکن|واحد رکن", "formed": "تشکیل|بنائی|banti|banai|tashkeel",
    "directors": "ڈائریکٹروں|ڈائریکٹرز|ڈائریکٹر", "duties": "فرائض|ذمہ داریاں|ذمہ داری|faraiz|zimmedariyan|zimmedari",
    "annual": "سالانہ|salana|saalana", "general meeting": "عام اجلاس|اجلاس عام|aam ijlas",
    "shares": "حصص|شیئرز", "member": "رکن|ممبر", "business": "کاروبار|karobar",
    "income tax": "انکم ٹیکس|آمدنی ٹیکس", "taxable": "قابل ٹیکس|qabil e tax",
    "income": "آمدنی|امدنی|aamdani|amdani", "tax": "ٹیکس|محصول", "salary": "تنخواہ|تنخوا|tankhwa|tankhwah|tankha",
    "return": "ریٹرن|گوشوارہ|goshwara", "furnish": "جمع کرانا|جمع کروانا|jama karana|jama karwana",
    "resident": "رہائشی|مقیم|رہائش پذیر|muqeem|rehaishi", "individual": "فرد|شخص|fard|shakhs",
    "calculation": "حساب|hisab|hisaab", "payment": "ادائیگی|ادا|adaigi|adaegi|adayegi",
    "wages": "اجرت|اجرتیں|مزدوری|ujrat|ujraat|mazdoori|mazduri",
    "minimum": "کم از کم|کم سے کم|kam az kam|kam se kam", "less than": "سے کم|سے نیچے|se kam|se neeche",
    "amount": "رقم|raqm|raqam", "pay": "دینا|دینے|dena|dene",
    "employer": "آجر|اجر|مالک|aajir", "employee": "ملازم|ملازمین|mulazim|mulaazim",
    "labour": "مشقت|مزدور|محنت|mashakkat|mushakkat|mazdoor|mehnat|mazdoori karwane|مزدوری کرانے",
    "movement": "نقل و حرکت|آمد و رفت|نقل وحرکت|naqal o harkat|naql o harkat",
    "assembly": "اجتماع|جلسہ|ijtima|jalsa", "peaceful": "پرامن|پر امن|pur aman|puraman",
    "misrepresentation": "غلط بیانی|ghalat bayani|galat bayani",
    "payable": "واجب الادا|قابل ادا|wajib ul ada|wajib ada",
    "Muslim Family Laws Ordinance": "مسلم عائلی قوانین آرڈیننس|muslim aili qawaneen ordinance",
    "employment": "ملازمت|نوکری|کام|mulazmat|naukri|kaam",
    "leave": "چھٹی|چھٹیاں|chutti|chhutti", "termination": "برطرفی|برخاستگی|bartarfi",
    "salary wages": "ماہانہ تنخواہ|mahana tankhwa", "overtime": "اوور ٹائم",
    "worker": "ورکر|محنت کش|mehnat kash", "factory": "فیکٹری|کارخانہ|karkhana",
    "procedure": "طریقہ|طریقہ کار|tariqa|tareeqa|tareeka",
    "appeal": "اپیل|apeel", "complaint": "شکایت|درخواست|shikayat|darkhwast",
    "obligation": "ذمہ|فرض|farz|zimma", "granted": "ملے گی|ملے گا|milegi|milega",
    "stealing": "چرانا|چرایا|churana|churaya",
    "rent": "کرایہ|kiraya", "tenant": "کرایہ دار|kirayedar", "loan": "قرض|qarz|karz",
    "sale": "فروخت|بیچنا|farokht|bechna", "purchase": "خریداری|خریدنا|khareedna",
    "time limit": "مدت|muddat", "days": "دن|din", "years": "سال|saal", "months": "ماہ|مہینے|mahine",
    "definition": "تعریف|مطلب|معنی|tareef|tareefen|matlab|matlb|maani", "difference": "فرق|farq|farak",
    "without": "بغیر|بلا|baghair|bina|bghair", "not": "نہیں|نہ|nahi|nahin|nhi", "after": "بعد|baad",
    "before": "پہلے|سامنے|samne|samnay|pehle", "and": "اور|aur", "or": "یا|ya",
    "when": "کب|kab|kb", "how": "کیسے|کس طرح|kaise|kesay|kaisy|kese|kis tarah",
    "who": "کون|کس|kaun|kon|kis", "what": "کیا|کون سی|kya|kia|konsi", "how much": "کتنی|کتنا|کتنے|kitni|kitna|kitne",
}

_SCRIPT = re.compile(r"[\u0621-\u063a\u0641-\u064a\u066e-\u06d3\u06fa-\u06ff]")
_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹يكۀةہى", "01234567890123456789یکہہہی")
_COMMON = set("""
کی کا کے کو سے میں پر تحت مطابق لیے لئے بارے کس طرح ہوتا ہوتی ہوتے ہے ہیں تھا بھی ہو سکتا سکتی سکتے جاتا جاتی
کن طور کرتا جا ہونا ہونی کرانے دے kin tor karta ja hona honi karwane de
اگر اپنے مجھے میری میرے ہم ہمارا آپ یہ وہ تو بھی والا والے لیا لے نے کسی ایک ہر متعلق کہتی سمجھا ہونے
agar apna apni apne mujhe mujhay mere meri mera ap aap yeh woh wo to wale waale ne hoon
le liya pe kisi har hone honge hongay andar kehlata karna krna mutaliq murad
جاتے کرے کرنا کر کرتے کرنے چاہیے ملتی لگتا لگانے والا کہتا شمار بارے بتائیں بتاؤ دو براہ کرم
ke ki ka ko k kay se mein main me mai men mn pr par tehat tahat mutabiq liye lie bare baare hota hoti hotay
hote hai hain hy ha hey he hen hein h han kar karne kr krne krna sakta sakti sakte skta jata jati chahiye
milti lagta lagane wala kehta mana batain batao btao batayein e is
""".split())
_GRAMMAR = set("hai hain hy hein kya kyaa kaise kaisy kesay kab kitna kitni hota hoti tehat tahat mutabiq chahiye btao batao".split())
_ROMAN = set("chori choree saza sazaa qanoon qanooni shaadi shadi talaq zamanat giraftari giriftari dafa dafaa dafah ujrat mazdoori huqooq aain aeen".split())


def _tokens(text):
    text = unicodedata.normalize("NFKC", text).lower().translate(_MAP)
    text = re.sub(r"[\u0640\u064b-\u065f\u0670\u200c\u200d]", "", text)
    return re.findall(r"[^\W_]+", text)


_VOCAB = {tuple(_tokens(alias)): term for term, aliases in _TERMS.items() for alias in aliases.split("|")}
_WIDTH = max(map(len, _VOCAB))


def detect(text):
    tokens = _tokens(text)
    if any(_SCRIPT.search(t) for t in tokens):
        return "ur"
    unique = set(tokens)
    if unique & {"what", "when", "where", "why", "which", "how", "explain", "define", "under",
                 "does", "should", "can", "could", "please"} and not unique & {"hai", "hain", "kya"}:
        return "en"
    # Loanwords by themselves do not turn an English legal question into Roman Urdu.
    if unique & _GRAMMAR or unique & _ROMAN or ("kia" in unique and unique & _COMMON):
        return "ur-Latn"
    if len(unique & {"ki", "ka", "ke", "ko", "mein", "se", "aur", "par", "kis", "kitne", "nahi", "kr"}) >= 2:
        return "ur-Latn"
    return "en"


def search_text(query):
    """English lexical bridge for English indexes. Preserve unknown terms and references."""
    if detect(query) == "en":
        return query
    tokens = _tokens(query)
    parts = []
    i = 0
    while i < len(tokens):
        for size in range(min(len(tokens) - i, _WIDTH), 0, -1):
            phrase = _VOCAB.get(tuple(tokens[i:i + size]))
            if phrase:
                parts.append(phrase)
                i += size
                break
        else:
            if tokens[i] not in _COMMON:
                parts.append(tokens[i])
            i += 1
    for word in ("how much", "how", "when", "who", "what"):
        if word in parts:
            parts.remove(word)
            if word not in ("how", "who") or len(parts) < 4:
                parts.insert(0, word + " is")
            break
    result = " ".join(parts)
    suffixes = {"الف": "a", "اے": "a", "بی": "b", "سی": "c"}
    result = re.sub(r"\b(section|article) (\d+) ?(الف|اے|بی|سی|[a-z])\b",
                    lambda m: f"{m[1]} {m[2]}-{suffixes.get(m[3], m[3])}", result)
    return result or query


def matches_language(text, lang):
    """Check the script and common function words, leaving meaning to review."""
    urdu = len(_SCRIPT.findall(text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if lang == "ur":
        return urdu >= 4 and urdu > latin
    markers = set(_tokens(text)) & (_GRAMMAR | set(
        "ke ki ka ko se par mein nahi nahin aur ya liye sakta sakti hoti lazmi zaroori".split()))
    return not urdu and latin >= 5 and bool(markers)


_QUANTITIES = {
    "2": "دو do", "3": "تین teen tin", "4": "چار char chaar", "5": "پانچ paanch panch",
    "6": "چھ chhay chhe", "7": "سات saat", "8": "آٹھ aath", "9": "نو nau",
    "10": "دس das", "12": "بارہ barah", "14": "چودہ chaudah", "15": "پندرہ pandrah",
    "20": "بیس bees", "24": "چوبیس chaubees", "30": "تیس tees", "50": "پچاس pachas pachaas",
    "60": "ساٹھ", "90": "نوے nabbe", "100": "سو sau", "1000": "ہزار hazar hazaar",
}
_DIGITS = {word: value for value, forms in _QUANTITIES.items() for word in forms.split()}


def translated_numbers(value, expected):
    numbers = re.findall(r"\d+(?:[.,]\d+)*%?", value.translate(_MAP))
    for token in _tokens(value):
        if token in _DIGITS:
            numbers.append(_DIGITS[token])
        elif token in ("ایک", "aik", "ek") and "1" in expected and "1" not in numbers:
            numbers.append("1")
    return sorted(numbers) == sorted(expected)


# Keep the most consequential distinctions explicit even after model review.
_GUARDS = (
    (r"other than|except(?:ing)?|excluding|not including", r"سوائے|علاوہ|مستثنی|شامل نہیں|کے سوا|siwa|ilawa|alawa|mustasna|shamil nah|exclude|except"),
    (r"minor", r"نابالغ|نا بالغ|کم عمر|na ?bali[gq]|kam um[ar]|minor"),
    (r"void", r"باطل|کالعدم|بے اثر|batil|baatil|kaladam|void"),
    (r"fine", r"جرمان|jurmana|jurmanay|jurmane|fine"),
    (r"imprisonment", r"قید|جیل|qaid|jail|saza.e.qa[iy]d"),
    (r"employees?|employment", r"ملازم|mulaz|mulaaz|naukr|employee|employment|nokri"),
    (r"agreements?|contracts?", r"معاہد|ایگریمنٹ|اقرار|عقد|muah|moah|muaah|mu'aah|agreement|contract"),
    (r"or (?:with )?both", r"یا دونوں|یا پھر دونوں|ya (?:phir )?dono"),
    (r"may extend to|up to|not exceeding", r"تک|زیادہ سے زیادہ|زیادہ نہ|\btak\b|zyada se zyada|maximum"),
    (r"must not|shall not|may not|cannot", r"نہیں|نہ|ممنوع|منع|\b(?:nahi|nahin|na|mana|nhi)\b"),
    (r"working days?", r"کام کے|کام کا|کاری دن|kaam ke|kaam ka|working day"),
    (r"hours?", r"گھنٹ|ghant|hour"),
    (r"days?", r"دن|din|day"),
    (r"months?", r"ماہ|مہین|maah|mahin|maheen|month"),
    (r"years?", r"سال|saal|sal|year"),
)


def preserves_terms(english, translation):
    if (re.search(r"\bor (?:with )?both\b", english, re.I)
            and re.search(r"دونوں میں سے|dono[n]? (?:mein|main|me) se", translation, re.I)):
        return False
    return all(not re.search(r"\b(?:" + pattern + r")\b", english, re.I)
               or re.search(markers, translation, re.I) for pattern, markers in _GUARDS)


_MESSAGES = {
    "local_only": ("نجی تلاش میں صرف مقامی دستاویزات کے اقتباسات دکھائے جاتے ہیں۔",
                   "Niji talash mein sirf maqami dastavez ke iqtibas dikhaye jate hain."),
    "no_evidence": ("منتخب دستاویزات میں متعلقہ مواد نہیں ملا۔",
                    "Muntakhib dastavez mein mutaliqa mawaad nahin mila."),
    "weak_evidence": ("ملنے والے اقتباسات جواب کے لیے کافی نہیں ہیں۔ اصل متن دیکھیں۔",
                      "Milne wale iqtibas jawab ke liye kafi nahin hain. Asal matn dekhein."),
    "unsupported": ("ان اقتباسات سے اس سوال کا جواب ثابت نہیں ہوتا۔ قانون یا دفعہ واضح کریں۔",
                    "In iqtibas se jawab sabit nahin hota. Qanoon ya dafa wazeh karein."),
    "unverified": ("اصل متن سے جواب کی تصدیق نہیں ہو سکی۔ براہ کرم حوالہ جات دیکھیں۔",
                   "Asal matn se jawab ki tasdeeq nahin ho saki. Hawalay dekhein."),
    "unavailable": ("فی الحال جواب دستیاب نہیں ہے۔ آپ اصل متن دیکھ سکتے ہیں۔",
                    "Filhal jawab dastiyab nahin hai. Aap asal matn dekh sakte hain."),
    "partial": ("جزوی جواب", "Juzvi jawab"),
    "incomplete": ("مواد سے سوال کے صرف ایک حصے کا جواب ملتا ہے۔",
                   "Mawaad se sawal ke sirf aik hissay ka jawab milta hai."),
    "missing": ("ان کا احاطہ نہیں ہوا", "In ka jawab shamil nahin"),
    "conditions": ("ممکنہ شرائط یا استثنا کے لیے یہ اقتباسات دیکھیں", "Mumkina sharaait ya istisna ke liye yeh iqtibas dekhein"),
    "clauses": ("مزید شقوں کے لیے یہ اقتباسات دیکھیں", "Mazeed shiqon ke liye yeh iqtibas dekhein"),
}


def message(key, lang):
    return _MESSAGES[key][0 if lang == "ur" else 1]
