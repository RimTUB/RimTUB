"""Language catalogs and human-friendly aliases for translation providers."""


LANGUAGE_NAMES = {
    "af": "африкаанс", "sq": "албанский", "am": "амхарский", "ar": "арабский",
    "hy": "армянский", "az": "азербайджанский", "eu": "баскский", "be": "белорусский",
    "bn": "бенгальский", "bs": "боснийский", "bg": "болгарский", "ca": "каталанский",
    "ceb": "себуанский", "ny": "ньянджа", "zh-CN": "китайский (упрощённый)",
    "zh-TW": "китайский (традиционный)", "co": "корсиканский", "hr": "хорватский",
    "cs": "чешский", "da": "датский", "nl": "нидерландский", "en": "английский",
    "eo": "эсперанто", "et": "эстонский", "tl": "филиппинский", "fi": "финский",
    "fr": "французский", "fy": "фризский", "gl": "галисийский", "ka": "грузинский",
    "de": "немецкий", "el": "греческий", "gu": "гуджарати", "ht": "гаитянский",
    "ha": "хауса", "haw": "гавайский", "he": "иврит", "hi": "хинди", "hmn": "хмонг",
    "hu": "венгерский", "is": "исландский", "ig": "игбо", "id": "индонезийский",
    "ga": "ирландский", "it": "итальянский", "ja": "японский", "jw": "яванский",
    "kn": "каннада", "kk": "казахский", "km": "кхмерский", "rw": "киньяруанда",
    "ko": "корейский", "ku": "курдский", "ky": "киргизский", "lo": "лаосский",
    "la": "латинский", "lv": "латышский", "lt": "литовский", "lb": "люксембургский",
    "mk": "македонский", "mg": "малагасийский", "ms": "малайский", "ml": "малаялам",
    "mt": "мальтийский", "mi": "маори", "mr": "маратхи", "mn": "монгольский",
    "my": "мьянманский", "ne": "непальский", "no": "норвежский", "or": "ория",
    "ps": "пушту", "fa": "персидский", "pl": "польский", "pt": "португальский",
    "pa": "панджаби", "ro": "румынский", "ru": "русский", "sm": "самоанский",
    "gd": "гэльский", "sr": "сербский", "st": "сесото", "sn": "шона", "sd": "синдхи",
    "si": "сингальский", "sk": "словацкий", "sl": "словенский", "so": "сомалийский",
    "es": "испанский", "su": "суданский", "sw": "суахили", "sv": "шведский",
    "tg": "таджикский", "ta": "тамильский", "tt": "татарский", "te": "телугу",
    "th": "тайский", "tr": "турецкий", "tk": "туркменский", "uk": "украинский",
    "ur": "урду", "ug": "уйгурский", "uz": "узбекский", "vi": "вьетнамский",
    "cy": "валлийский", "xh": "коса", "yi": "идиш", "yo": "йоруба", "zu": "зулу",
}

GOOGLE_LANGUAGES = set(LANGUAGE_NAMES)
MYMEMORY_LANGUAGES = set(LANGUAGE_NAMES)
DEEPL_FALLBACK_LANGUAGES = {
    "bg", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr", "hu", "id", "it",
    "ja", "ko", "lt", "lv", "nl", "pl", "pt", "ro", "ru", "sk", "sl", "sv", "tr",
    "uk", "zh", "en-gb", "en-us", "pt-br", "pt-pt",
}


# Aliases intentionally include ISO-639 codes, ISO-639-2 codes, common
# abbreviations and native-language names for popular languages.
POPULAR_ALIASES = {
    "ru": "ру рус rus русский russian", "en": "ен англ eng английский english",
    "uk": "ук укр ua ukr украинский українська ukrainian", "be": "бел белорусский беларуская belarusian",
    "de": "де нем ger deu немецкий deutsch german", "fr": "фр fra французский français french",
    "es": "эс исп spa испанский español spanish", "it": "ит ita итальянский italiano italian",
    "pl": "пл pol польский polski polish", "cs": "чеш cz ces чешский čeština czech",
    "sk": "словацкий slovak slovencina", "en-gb": "британский британскийанглийский british",
    "pt": "пор португальский português portuguese", "nl": "гол dut нидерландский nederlands dutch",
    "tr": "тур турецкий türkçe turkish", "el": "греч греческий ελληνικά greek",
    "zh-CN": "кит китайский 中文 zh cn simplified", "zh-TW": "традиционныйкитайский traditional",
    "ja": "яп японский 日本語 japanese", "ko": "кор корейский 한국어 korean",
    "ar": "араб арабский العربية arabic", "he": "ивр иврит עברית hebrew",
    "fa": "перс персидский فارسی persian farsi", "hi": "хинди हिन्दी hindi",
    "bn": "бенг бенгальский বাংলা bengali", "ur": "урду اردو urdu",
    "kk": "каз казахский қазақша kazakh", "uz": "узб узбекский oʻzbek uzbek",
    "tg": "тадж таджикский тоҷикӣ tajik", "ky": "кир киргизский кыргызча kyrgyz",
    "az": "азер азербайджанский azərbaycan azeri", "ka": "груз грузинский ქართული georgian",
    "hy": "арм армянский հայերեն armenian", "ro": "рум румынский română romanian",
    "hu": "вен венгерский magyar hungarian", "sv": "швед шведский svenska swedish",
    "no": "норв норвежский norsk norwegian", "da": "дат датский dansk danish",
    "fi": "фин финский suomi finnish", "et": "эст эстонский eesti estonian",
    "lv": "лат латышский latviešu latvian", "lt": "лит литовский lietuvių lithuanian",
    "sl": "слов словенский slovenščina slovenian", "hr": "хорв хорватский hrvatski croatian",
    "sr": "серб сербский српски serbian", "bg": "болг болгарский български bulgarian",
    "th": "тай тайский ไทย thai", "vi": "вьет вьетнамский tiếng vietnamese",
    "id": "индонез индонезийский bahasa indonesian", "ms": "мал малайский melayu malay",
    "sw": "суах суахили kiswahili swahili", "af": "афр африкаанс afrikaans",
}
