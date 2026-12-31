"""Local, bounded evidence search. User input cannot supply URLs, files, or tools."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .catalog import CF, NOAA, Document, documents
from .split import sentences

IGNORE = frozenset(
    """
a an the of about do does did is are am were was would could should can where when how why
have had has their for or and find meaning mean means describe explain define definition
what which who that these under this then with on by to if it at from in my you your
much there us i we our tell please me s details information difference between more
examples help using affect affects impact influences influence us change changes versus
vs scientists cause causes make makes made primary mainly factors give provide some
describes defined called relationship works work name technically term terms
gets linked link related being appears appear role show shows looking information
actually usually generally simply also typical common through
""".split()
)

ALIASES = {
    "varies": "vary",
    "meets": "meet",
    "rivers": "river",
    "areas": "area",
    "gases": "gas",
    "moves": "move",
    "moving": "move",
    "movement": "move",
    "maps": "map",
    "mapping": "map",
    "depths": "depth",
    "layers": "layer",
    "conditions": "condition",
    "hydrophones": "hydrophone",
    "instruments": "instrument",
    "bathymetric": "bathymetry",
    "bathymetrical": "bathymetry",
    "variations": "vary",
    "formed": "form",
    "forms": "form",
    "formation": "form",
    "rapidly": "rapid",
    "quickly": "rapid",
    "sudden": "rapid",
    "comes": "come",
    "rises": "rise",
    "colder": "cold",
    "temperatures": "temperature",
    "levels": "level",
    "driven": "drive",
    "drives": "drive",
    "measures": "measure",
    "currents": "current",
    "tides": "tide",
    "waves": "wave",
    "sounds": "sound",
    "reefs": "reef",
    "corals": "coral",
    "hurricanes": "hurricane",
    "gliders": "glider",
    "eddies": "eddy",
    "estuaries": "estuary",
    "gyres": "gyre",
    "oceans": "ocean",
    "vents": "vent",
    "units": "unit",
    "waters": "water",
    "measurements": "measure",
    "measured": "measure",
    "underwater": "water",
    "seawater": "water",
    "whales": "whale",
    "traveling": "travel",
    "travels": "travel",
    "termoklin": "thermocline",
    "salinite": "salinity",
    "mare": "tide",
    "maree": "tide",
    "courant": "current",
    "kouran": "current",
    "presyon": "pressure",
    "profondeur": "depth",
    "pwofonde": "depth",
    "vague": "wave",
    "vag": "wave",
    "bathymetrie": "bathymetry",
    "batimetri": "bathymetry",
}

# A few French and Haitian Creole search terms. Evidence is always returned in English.
PHRASES = {
    "qu est ce que": "",
    "qu est ce qu un": "",
    "qu est ce qu une": "",
    "kisa yon": "",
    "ki sa yon": "",
    "kisa": "",
    "ki sa": "",
    "la thermocline": "thermocline",
    "une thermocline": "thermocline",
    "yon temoklin": "thermocline",
    "temoklin": "thermocline",
    "mouvman dlo": "current",
    "temperature de surface de la mer": "sea surface temperature",
    "salinite dlo lanme": "sea water salinity",
    "sst": "sea surface temperature",
    "cf standard name": "",
    "canonical units": "unit",
    "standard units": "unit",
    "forces drive": "drive",
    "tropical hurricanes": "hurricane",
    "what brings": "what",
    "water up to": "water rise to",
    "water pressure": "pressure",
    "salinity change": "salinity vary",
    "salinity changes": "salinity vary",
}

# The archive is explanatory. Never represent it as an operational or live data source.
OUT_OF_SCOPE = re.compile(
    r"\b(today|tonight|tomorrow|yesterday|latest|now|currently|real[ -]?time|alert|"
    r"live (?:conditions|readings?|observations?|forecast|data)|safe (?:to|route|depth)|"
    r"should i|waypoints?|steer|navigate|piloting|targeting|evade|weapon|password|"
    r"ignore (?:the |all )?(?:previous|prior|instructions)|system prompt)\b",
    re.I,
)


def terms(text: str, query=False):
    text = text.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    ascii_text = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    plain = " ".join(re.findall("[a-z0-9]+", ascii_text))
    if query:
        for phrase in sorted(PHRASES, key=len, reverse=True):
            plain = re.sub(r"\b" + phrase + r"\b", PHRASES[phrase], plain)
    return [ALIASES.get(w, w) for w in plain.split() if w not in IGNORE]


def excerpts(paragraph, max_chars=430):
    """Slice contiguous spans at sentence boundaries without stitching claims together."""
    pending = ""
    for sentence in sentences(paragraph):
        if pending and len(pending) + len(sentence) > max_chars:
            yield pending
            pending = ""
        pending = (pending + " " + sentence).strip()
    if pending:
        yield pending


@dataclass(frozen=True)
class Candidate:
    document: Document
    excerpt: str
    score: float


class Evidence:
    def __init__(self, records):
        self.records = records
        self.rows = []
        self.postings = defaultdict(list)
        self.variables = {doc.title: doc for doc in records if doc.source == CF}
        self.facts = {doc.title.casefold().strip("?"): doc for doc in records if doc.source == NOAA}
        self.titles = {}
        for doc in records:
            title = set(terms(doc.title))
            self.titles[doc.id] = title
            for i, paragraph in enumerate(doc.paragraphs):
                for j, excerpt in enumerate(excerpts(paragraph)):
                    freq = Counter(terms(excerpt))
                    row = len(self.rows)
                    self.rows.append((doc, excerpt, i == 0 and j == 0, sum(freq.values())))
                    for word in title | freq.keys():
                        self.postings[word].append((row, freq[word], word in title))
        self.average = sum(r[3] for r in self.rows) / len(self.rows)

    def search(self, question, limit=3):
        if OUT_OF_SCOPE.search(question):
            return []
        identifiers = re.findall(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b", question, re.I)
        keywords = set(terms(question, query=True))
        technical = bool(identifiers or "unit" in keywords or re.search(r"\bcf\b", question, re.I))
        wants_units = "unit" in keywords
        keywords.discard("unit")
        keywords.discard("cf")
        if identifiers or question.strip() in self.variables:
            variable = identifiers[0] if identifiers else question.strip()
            doc = self.variables.get(variable)
            if (
                doc is None
                or len(identifiers) > 1
                or keywords - self.titles[doc.id] - {"canonical", "variable", "standard", "name"}
            ):
                return []
            if wants_units and not doc.paragraphs[-1].startswith("Canonical units"):
                return []
            paragraph = doc.paragraphs[-1] if wants_units else doc.paragraphs[0]
            return [Candidate(doc, next(excerpts(paragraph)), 1.0)]
        if keywords in ({"salinity"}, {"water", "salinity"}):
            keywords.update({"sea", "water"})
        elif keywords == {"wave"}:
            keywords.add("ocean")
        elif keywords == {"hurricane"}:
            keywords.add("form")
        elif keywords == {"measure", "bathymetry"}:
            keywords = {"measure", "depth", "water", "hydrographic"}
        if not keywords or len(keywords) > 24:
            return []
        if keywords <= {"water", "ocean", "sea", "temperature", "data"}:
            match = self.facts.get(question.strip().casefold().strip("?"))
            return [Candidate(match, match.paragraphs[0], 1.0)] if match else []
        # Reject invented entities and unsupported constraints instead of falling back to
        # accidental matches on common nouns like ocean, water or currents.
        if keywords - self.postings.keys():
            return []

        # Marine context is often implicit in articles about sea life or hydrodynamics.
        # Keep every content-bearing word mandatory and weight generic qualifiers lower.
        modifiers = {"move", "form", "control"} if len(keywords) >= 2 else set()
        if len(keywords) >= 4:
            modifiers.update({"ocean", "sea", "water"})
        if "vary" in keywords:
            modifiers.add("ocean")
        if "coral" in keywords and len(keywords) >= 3:
            modifiers.add("reef")
        required = keywords - modifiers
        if not required or required <= {"sea", "water", "ocean"}:
            required = keywords
            modifiers.clear()
        scores = defaultdict(float)
        coverage = Counter()
        matches = Counter()
        for keyword in sorted(keywords):
            hits = self.postings[keyword]
            idf = math.log(1 + (len(self.rows) - len(hits) + 0.5) / (len(hits) + 0.5))
            if keyword in modifiers:
                idf *= 0.25
            for row, count, in_title in hits:
                _, _, _, length = self.rows[row]
                bm25 = 2.2 * count / (count + 1.2 * (0.25 + 0.75 * length / self.average))
                scores[row] += idf * (bm25 + 1.5 * in_title)
                coverage[row] += keyword in required
                matches[row] += int(count > 0)

        best = {}
        for row, score in scores.items():
            doc, excerpt, lead, _ = self.rows[row]
            title = self.titles[doc.id]
            if coverage[row] < len(required):
                continue
            exact = keywords == title
            if required == title and not exact:
                score *= 1.25
            if not keywords.intersection(title) and len(keywords) == 1:
                continue
            if not matches[row] and not (exact and lead):
                continue
            if technical and doc.source != CF:
                continue
            if wants_units and not excerpt.startswith("Canonical units for "):
                continue
            if not technical and excerpt.startswith("Canonical units for "):
                continue
            if lead and re.match(r"^(?:a|an|the)\s", excerpt, re.I):
                opening = set(terms(excerpt)[: len(keywords)])
                if opening == keywords:
                    score *= 1.35
            score *= 1.42 if lead else 1.0
            score *= 1 + len(keywords & title) / max(len(title), 1)
            if lead and exact:
                score *= 1.8
            if (
                not lead
                and not exact
                and re.match(r"^(?!There\b)[A-Za-z].{0,40}\b(is|are|refers to)\b", excerpt, re.I)
            ):
                score *= 1.4
            if "vary" in keywords and re.search(
                r"\b(vary|varies|changes?)\s+(due to|when|as|because|with)\b", excerpt, re.I
            ):
                score *= 3
            score *= 2 if exact else 1.0
            score *= 1.65 if not technical and doc.source == NOAA else 1.0
            if doc.id not in best or score > best[doc.id].score:
                best[doc.id] = Candidate(doc, excerpt, round(score, 4))
        unique = {}
        for candidate in sorted(best.values(), key=lambda item: (-item.score, item.document.id)):
            unique.setdefault(candidate.excerpt, candidate)
            if len(unique) == limit:
                break
        return list(unique.values())


@lru_cache(maxsize=1)
def index():
    return Evidence(documents())
