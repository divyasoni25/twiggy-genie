"""Hindi support: read Devanagari with the same rules as Hinglish, and answer in the user's language."""
import re
import unicodedata

WORDS = {
    "peanut": "मूंगफली मूँगफली पीनट", "dairy": "डेयरी", "milk": "दूध", "egg": "अंडा अंडे अंडों अण्डा एग", "gluten": "ग्लूटेन", "wheat": "गेहूं गेहूँ", "soy": "सोया सोय",
    "cashew": "काजू", "almond": "बादाम", "nuts": "मेवा मेवे नट्स", "prawn": "झींगा झींगे प्रॉन", "shellfish": "शेलफिश", "allergy": "एलर्जी अलर्जी", "allergic": "एलर्जिक",
    "vegetarian": "शाकाहारी वेजिटेरियन", "veg": "वेज", "non": "नॉन", "nonveg": "मांसाहारी नॉनवेज", "jain": "जैन",
    "biryani": "बिरयानी बिरियानी", "paneer": "पनीर", "chicken": "चिकन मुर्गा", "mutton": "मटन", "fish": "मछली फिश", "dosa": "डोसा दोसा डोसे", "idli": "इडली", "vada": "वड़ा वडा", "sambar": "सांभर सांबर",
    "masala": "मसाला", "mysore": "मैसूर", "rava": "रवा", "upma": "उपमा", "medu": "मेदु मेदू", "butter": "बटर मक्खन", "dal": "दाल", "makhani": "मखनी", "naan": "नान", "roti": "रोटी", "rice": "चावल राइस", "jeera": "जीरा",
    "fried": "फ्राइड", "noodles": "नूडल्स नूडल", "manchurian": "मंचूरियन", "momos": "मोमो मोमोज", "pav": "पाव", "bhaji": "भाजी", "puri": "पूरी पुरी", "pani": "पानी", "bhel": "भेल", "samosa": "समोसा समोसे", "chole": "छोले", "bhature": "भटूरे",
    "aloo": "आलू", "paratha": "पराठा परांठा", "thali": "थाली", "curry": "करी", "salad": "सलाद", "gulab": "गुलाब", "jamun": "जामुन", "rasmalai": "रसमलाई", "kulfi": "कुल्फी", "chinese": "चाइनीज चाइनीज़",
    "south": "साउथ", "north": "नॉर्थ", "indian": "इंडियन", "dessert": "डेज़र्ट डेजर्ट", "meetha": "मीठा मीठे मिठाई", "teekha": "तीखा तीखी चटपटा मसालेदार", "spicy": "स्पाइसी", "halka": "हल्का हलका", "healthy": "हेल्दी", "sasta": "सस्ता सस्ती",
    "ek": "एक", "do": "दो", "teen": "तीन", "char": "चार", "paanch": "पांच पाँच", "das": "दस", "mujhe": "मुझे मुझको", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे", "kuch": "कुछ", "chahiye": "चाहिए चाहिये", "ke": "के", "ka": "का", "ki": "की", "ko": "को",
    "se": "से", "hai": "है हैं", "mein": "में", "aur": "और", "liye": "लिए लिये", "andar": "अंदर अन्दर", "kam": "कम", "rupees": "रुपये रुपए रुपया", "log": "लोग लोगों", "minute": "मिनट", "khana": "खाना", "bhook": "भूख", "lagi": "लगी", "order": "ऑर्डर आर्डर",
    "cancel": "कैंसिल रद्द", "haan": "हाँ हां हा", "ji": "जी", "theek": "ठीक", "nahi": "नहीं नही ना", "mat": "मत", "kar": "कर", "karo": "करो कीजिए", "bina": "बिना", "hatao": "हटाओ हटा", "badal": "बदल बदलो", "lekin": "लेकिन मगर", "ruko": "रुको", "yes": "यस", "ok": "ओके", "kahan": "कहाँ कहां", "main": "मैं", "hoon": "हूँ हूं",
}
_plain = lambda s: unicodedata.normalize("NFD", s).replace("\u093c", "")
LATIN = {_plain(h): en for en, forms in WORDS.items() for h in forms.split()}
DEVANAGARI = re.compile(r"[\u0900-\u097f]")
HINGLISH = re.compile(r"\b(?:mujhe|chahiye|chahie|kuch|kya|hai|hain|nahi|nahin|bhook|khana|mera|meri|andar|karo|kardo|kar do|dikhao|batao|accha|acha|teekha|haan|bhai|yaar|liye|kitna|kahan)\b", re.I)


def to_latin(text: str) -> str:
    """Known Hindi words become their romanised form, Hindi digits become 0-9 and unknown words stay as they are."""
    text = "".join(str(unicodedata.digit(c)) if "०" <= c <= "९" else c for c in str(text or ""))
    return re.sub(r"[\u0900-\u0963\u0970-\u097f]+", lambda m: LATIN.get(_plain(m[0]), m[0]), text).replace("।", ".")


def language(text: str, before: str = "en") -> str:
    """hi, hinglish or en. A short reply such as "yes" keeps the language of the conversation."""
    if DEVANAGARI.search(text):
        return "hi"
    if HINGLISH.search(text):
        return "hinglish"
    return before if len(text.split()) <= 2 else "en"


WARN = {"HIGH_VALUE": ("above ₹2,000", "₹2,000 se zyada", "₹2,000 से ज़्यादा"),
        "OVER_BUDGET": ("over your usual budget", "aapke budget se zyada", "आपके बजट से ज़्यादा"),
        "OVER_REQUESTED_LIMIT": ("over the limit you gave me", "aapki batayi limit se zyada", "आपकी बताई सीमा से ज़्यादा")}
AND = {"en": " and ", "hinglish": " aur ", "hi": " और "}
TEXT = {
    "price": {"en": "It comes to **₹{total}** and should reach you in about {eta} minutes.{warn} Shall I place it?",
              "hinglish": "Total **₹{total}** hai aur lagbhag {eta} minute mein pahunch jayega.{warn} Order kar doon?",
              "hi": "कुल **₹{total}** होंगे और खाना लगभग {eta} मिनट में पहुँच जाएगा।{warn} ऑर्डर कर दूँ?"},
    "warn": {"en": " That's {over}, so I'll check with you twice.", "hinglish": " Ye {over} hai, isliye main do baar poochunga.", "hi": " यह {over} है, इसलिए मैं दो बार पूछूँगा।"},
    "built": {"en": "I've put together {dishes} from {place}.", "hinglish": "{place} se {dishes} chuna hai.", "hi": "{place} से {dishes} चुना है।"},
    "placed": {"en": "Done! **{place}** has your order for ₹{total}, and it should reach you in about {eta} minutes. I'll post updates here. You can still cancel until they start cooking.",
               "hinglish": "Ho gaya! **{place}** ko aapka ₹{total} ka order mil gaya. Lagbhag {eta} minute mein pahunch jayega. Updates yahin milenge. Khana banna shuru hone tak cancel kar sakte hain.",
               "hi": "हो गया! **{place}** को आपका ₹{total} का ऑर्डर मिल गया। लगभग {eta} मिनट में पहुँच जाएगा। अपडेट यहीं मिलेंगे। खाना बनना शुरू होने तक आप कैंसिल कर सकते हैं।"},
    "sure": {"en": "Just to double-check: the total is **₹{total}**, which is {over}. Are you sure? Reply **yes** again to place it.",
             "hinglish": "Ek baar aur pooch loon: total **₹{total}** hai, jo {over} hai. Pakka? Order karne ke liye phir se **haan** boliye.",
             "hi": "एक बार और पूछ लूँ: कुल **₹{total}** है, जो {over} है। पक्का? ऑर्डर करने के लिए फिर से **हाँ** बोलिए।"},
    "change": {"en": "No problem, nothing has been ordered. What would you like to change?", "hinglish": "Koi baat nahi, kuch order nahi hua. Kya badalna hai?", "hi": "कोई बात नहीं, कुछ ऑर्डर नहीं हुआ। क्या बदलना है?"},
    "mood": {"en": "Sure! What do you feel like: something spicy, something light, or something sweet? Tell me your budget too.",
             "hinglish": "Zaroor! Kya khane ka mann hai: kuch teekha, kuch halka ya kuch meetha? Budget bhi bata dijiye.",
             "hi": "ज़रूर! क्या खाने का मन है: कुछ तीखा, कुछ हल्का या कुछ मीठा? बजट भी बता दीजिए।"},
}


def tr(key: str, lang: str = "en", **values) -> str:
    return TEXT[key][lang].format(**values)


def over_text(warnings: list[dict], lang: str) -> str:
    i = {"en": 0, "hinglish": 1, "hi": 2}[lang]
    return AND[lang].join(WARN[w["code"]][i] for w in warnings)
