"""Producer-name gate. Every insert must pass validate_producer_name()."""
import re

WINERY_SIGNALS = {
    "domaine", "château", "chateau", "tenuta", "podere", "fattoria", "cantina", "cantine",
    "bodega", "bodegas", "quinta", "weingut", "abbazia", "castello", "mas", "clos", "cave",
    "caves", "maison", "villa", "azienda", "estate", "vineyard", "winery", "distillery",
    "dominio", "vigneti", "vigne", "vigna", "vina", "finca", "hacienda", "schloss",
    "produttori", "cooperativa", "champagne",
}

HARD_REJECT = [
    r"^\s*$", r"^\d+$", r"^\d{4}[\s\-]", r".{121,}", r"\n|\r", r"\|{2,}",
    r"^\W+$", r"^\s*[+|(\[<]", r"@", r"\+\d{2}", r"https?://", r"www\.",
    r"\.(com|net|org|edu|html|php|aspx)",
    r"(slot|gacor|casino|situs|judi|togel|poker|betting|bonanza|menjadi)",
    r"(qu'est-ce|alors\s+que|c'est\s+)",
    r"(apply for|scholarship|phd|funding|privacy policy|terms of use|cookie)",
    r"(click here|read more|sign up|log in|subscribe|add to cart|buy now)",
    r"(tasting note|serving suggestion|food pairing|\d+\s*oz|\d+\s*ml)",
    r"^(about|about us|contact|contact us|shop|home|search|login|register|cart|menu|wine|wines|"
    r"red|white|ros[eé]|orange|natural|organic|art|arts|distilled|diva|"
    r"divine|direct|discover|display|dismiss|dispatch|award|awards|"
    r"available|archive|article|all|find|winery|our products|specials|"
    r"featured wines|more wines|wine club|your account|pay an invoice|"
    r"clearing service|regions|tradition|craftsmanship)$",
    r"[\u0600-\u06FF\u4E00-\u9FFF\uAC00-\uD7AF\u0900-\u097F]",
    r"^(Become a |Join |Find |Learn |Get |See |Discover |View |Follow |Share |"
    r"Download |Sign |Browse |Order |Explore |Request |Enter |Reserve |Buy |Enjoy )",
    r"(under construction|espace r[eé]serv|age l[eé]gal|\u00e2ge l[eé]gal|"
    r"most searched|welcome to|click to|page \d+)",
    r"^(skip to |draft beer|bottled beer|sake brands|sake education|"
    r"sake producers|sake portfolio|individual sake)",
]

LEGAL_SUFFIXES = re.compile(
    r"\s*[\-\u2013]\s*(s\.s\.|s\.r\.l\.|srl|s\.p\.a\.|spa|s\.a\.|sa\b|llc|ltd|"
    r"inc|gmbh|societ\xe0 agricola|azienda agricola|soci\xe9t\xe9 agricole|& co\.?)\s*$",
    re.IGNORECASE,
)

# Trailing suffixes without a dash, e.g. "Domaine X S.A.R.L."
LEGAL_SUFFIXES_TRAILING = re.compile(
    r"\s+(s\.s\.|s\.r\.l\.|srl|s\.p\.a\.|spa|s\.a\.r\.l\.|sarl|s\.a\.|llc|ltd|"
    r"inc\.?|gmbh|societ[aà] agricola|azienda agricola|soci[eé]t[eé] agricole)\s*$",
    re.IGNORECASE,
)


def clean_producer_name(name: str) -> str:
    """Strip legal-entity suffixes and collapse whitespace."""
    if not name:
        return name
    name = LEGAL_SUFFIXES.sub("", name).strip()
    name = LEGAL_SUFFIXES_TRAILING.sub("", name).strip()
    return re.sub(r"\s+", " ", name)


def validate_producer_name(name: str, *, allow_single_word: bool = False) -> bool:
    """Return True only if name looks like a legitimate winery/estate name.

    allow_single_word: use for human-confirmed portfolios (uploaded books,
    manually curated lists) where names like "Zusslin" are valid.
    """
    if not name or not isinstance(name, str):
        return False
    name = name.strip()
    for pat in HARD_REJECT:
        if re.search(pat, name, re.IGNORECASE):
            return False
    words = name.split()
    if len(words) == 1 and not allow_single_word:
        lowered = name.lower()
        if lowered not in WINERY_SIGNALS and not any(s in lowered for s in WINERY_SIGNALS):
            return False
    return True
