"""Dhaka areas with their spelling variants in Bangla script and romanized form."""

from __future__ import annotations

from talkpilot.language.text import fold

# canonical English name -> (Bangla name, variants)
AREAS: dict[str, tuple[str, list[str]]] = {
    "Dhanmondi": ("ধানমন্ডি", ["dhanmondi", "danmondi", "dhanmandi", "dhanmundi", "ধানমণ্ডি"]),
    "Mirpur": ("মিরপুর", ["mirpur", "mirpoor", "mirpur", "মীরপুর"]),
    "Gulshan": ("গুলশান", ["gulshan", "gulsan", "gulshon"]),
    "Banani": ("বনানী", ["banani", "bonani", "বনানি"]),
    "Uttara": ("উত্তরা", ["uttara", "uttora", "utora", "uttra"]),
    "Mohammadpur": (
        "মোহাম্মদপুর",
        ["mohammadpur", "mohammodpur", "mohamadpur", "muhammadpur", "মোহাম্মাদপুর"],
    ),
    "Mohakhali": ("মহাখালী", ["mohakhali", "mohakhli", "mahakhali", "মহাখালি"]),
    "Badda": ("বাড্ডা", ["badda", "bada", "বাড্ডা"]),
    "Rampura": ("রামপুরা", ["rampura", "rampora"]),
    "Bashundhara": ("বসুন্ধরা", ["bashundhara", "basundhara", "boshundhora", "bosundhora"]),
    "Motijheel": ("মতিঝিল", ["motijheel", "motijhil", "motijeel"]),
    "Farmgate": ("ফার্মগেট", ["farmgate", "farmget", "farm gate"]),
    "Tejgaon": ("তেজগাঁও", ["tejgaon", "tejgao", "tejgaw", "তেজগাও"]),
    "Lalbagh": ("লালবাগ", ["lalbagh", "lalbag"]),
    "Jatrabari": ("যাত্রাবাড়ী", ["jatrabari", "jatrabary", "যাত্রাবাড়ি"]),
    "Khilgaon": ("খিলগাঁও", ["khilgaon", "khilgao", "খিলগাও"]),
    "Malibagh": ("মালিবাগ", ["malibagh", "malibag"]),
    "Shyamoli": ("শ্যামলী", ["shyamoli", "shamoli", "syamoli", "শ্যামলি"]),
    "Kawran Bazar": ("কারওয়ান বাজার", ["kawran bazar", "karwan bazar", "kawranbazar", "কাওরান বাজার"]),
    "Shahbag": ("শাহবাগ", ["shahbag", "shahbagh", "sahbag"]),
    "Wari": ("ওয়ারী", ["wari", "oari", "ওয়ারি"]),
    "Old Dhaka": ("পুরান ঢাকা", ["old dhaka", "puran dhaka", "puran dhaka"]),
    "Banasree": ("বনশ্রী", ["banasree", "banasri", "bonoshree", "bonosri"]),
    "Mugda": ("মুগদা", ["mugda", "mugdha"]),
    "Agargaon": ("আগারগাঁও", ["agargaon", "agargao", "আগারগাও"]),
    "Kalabagan": ("কলাবাগান", ["kalabagan", "kolabagan"]),
    "Lalmatia": ("লালমাটিয়া", ["lalmatia", "lalmatiya"]),
    "Baridhara": ("বারিধারা", ["baridhara", "baridara"]),
    "Niketan": ("নিকেতন", ["niketan", "niketon"]),
    "Savar": ("সাভার", ["savar", "shavar"]),
    "Keraniganj": ("কেরানীগঞ্জ", ["keraniganj", "keranigonj", "কেরানিগঞ্জ"]),
    "Narayanganj": ("নারায়ণগঞ্জ", ["narayanganj", "narayangonj", "narayongonj", "নারায়নগঞ্জ"]),
    "Gazipur": ("গাজীপুর", ["gazipur", "gajipur", "গাজিপুর"]),
}

# Areas outside the Dhaka city delivery zone.
OUTSIDE_DHAKA_CITY = {"Savar", "Keraniganj", "Narayanganj", "Gazipur"}

AREA_INDEX: dict[tuple[str, ...], str] = {}
for _canon, (_bn, _variants) in AREAS.items():
    for _v in [_canon, _bn, *_variants]:
        AREA_INDEX[tuple(fold(_v).split())] = _canon

MAX_AREA_WORDS = max(len(k) for k in AREA_INDEX)

# Address part markers
ROAD_WORDS = {fold(w) for w in ["road", "rd", "rod", "রোড", "সড়ক", "lane", "len", "লেন"]}
HOUSE_WORDS = {
    fold(w)
    for w in ["house", "basha", "basa", "bari", "baari", "holding", "বাসা", "বাড়ি", "হাউস", "হোল্ডিং"]
}
BLOCK_WORDS = {fold(w) for w in ["block", "blok", "ব্লক"]}
SECTOR_WORDS = {fold(w) for w in ["sector", "sektor", "সেক্টর", "section", "seksan", "সেকশন"]}
FLAT_WORDS = {fold(w) for w in ["flat", "flate", "ফ্ল্যাট", "ফ্লাট", "floor", "tola", "তলা"]}
NEAR_WORDS = {
    fold(w)
    for w in [
        "near",
        "pashe",
        "paashe",
        "kache",
        "samne",
        "opposite",
        "beside",
        "উল্টো",
        "পাশে",
        "কাছে",
        "সামনে",
        "ultodike",
        "behind",
        "pichone",
        "পিছনে",
    ]
}
