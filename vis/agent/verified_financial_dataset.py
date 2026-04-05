"""verified_financial_dataset.py — Authoritative structured financial data.

This file encodes the VERIFIED structured financial dataset provided by the user.
It must be treated as authoritative and should be used for all questions about:
  - course/program fees
  - hostel charges
  - transport/bus charges
  - payments related to the above

FAISS must never override these numbers.

The dataset is intentionally deterministic (no ML) and uses best-effort matching.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _format_indian_number(amount: int) -> str:
    """Format integer in Indian numbering style (e.g., 280000 -> 2,80,000)."""
    s = str(int(amount))
    if len(s) <= 3:
        return s
    last3 = s[-3:]
    rest = s[:-3]
    parts: List[str] = []
    while len(rest) > 2:
        parts.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.insert(0, rest)
    return ",".join(parts + [last3])


def _inr(amount: int) -> str:
    return f"₹{_format_indian_number(amount)}"


def _norm(text: str) -> str:
    t = (text or "").lower().strip()
    t = t.replace("–", "-").replace("—", "-")
    t = re.sub(r"\s+", " ", t)
    return t


def _has_any(text: str, needles: Sequence[str]) -> bool:
    return any(n in text for n in needles)


def _extract_year(text: str) -> Optional[int]:
    t = _norm(text)
    if re.search(r"\b(1st|first)\s*year\b", t) or "1st" in t or "first" in t:
        return 1
    if re.search(r"\b(2nd|second)\s*year\b", t) or "2nd" in t or "second" in t:
        return 2
    if re.search(r"\b(3rd|third)\s*year\b", t) or "3rd" in t or "third" in t:
        return 3
    if re.search(r"\b(4th|fourth)\s*year\b", t) or "4th" in t or "fourth" in t:
        return 4
    return None


def _wants_per_semester(text: str) -> bool:
    t = _norm(text)
    return _has_any(t, ["per semester", "semester", "sem", "సెమిస్టర్", "सेमेस्टर"]) and not _has_any(
        t, ["per year", "yearly", "annually", "annual", "ప్రతి సంవత్సరం", "वार्षिक"]
    )


def _wants_per_year(text: str) -> bool:
    t = _norm(text)
    return _has_any(t, ["per year", "yearly", "annually", "annual", "ప్రతి సంవత్సరం", "वार्षिक"])


def _detect_ac_type(text: str) -> Optional[str]:
    t = _norm(text)
    if _has_any(t, ["non ac", "non-ac", "nonac", "without ac", "nac", "నాన్ ఏసి", "नॉन एसी"]):
        return "non_ac"
    if _has_any(t, ["ac", "a/c", "air conditioned", "ఏసి", "एसी"]):
        return "ac"
    return None


@dataclass(frozen=True)
class Component:
    label: str
    amount_inr: str


def _make_result(kind: str, label: str, components: List[Component], meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "kind": kind,
        "label": label,
        "components": [{"label": c.label, "amount": c.amount_inr} for c in components],
        "amounts": [c.amount_inr for c in components],
        "source": "verified_structured_financial_dataset",
        "meta": meta or {},
    }


# ---------------------------------------------------------------------------
# FEES (program-wise)
# ---------------------------------------------------------------------------

_BTECH_ADMISSION = 20_000

_BTECH_TUITION_GROUPS: List[Tuple[int, List[str]]] = [
    (
        280_000,
        [
            "cse",
            "cs-bs",
            "cs bs",
            "cse-ai & ml",
            "cse ai & ml",
            "cse aiml",
            "aiml",
            "cse-cyber security",
            "cyber security",
            "cse-data science",
            "data science",
            "cse-iot",
            "iot",
            "it",
        ],
    ),
    (
        200_000,
        [
            "ece",
            "ece-vlsi",
            "vlsi",
            "biomedical engineering",
            "biotechnology",
            "bioinformatics",
        ],
    ),
    (
        120_000,
        [
            "agricultural engineering",
            "chemical engineering",
            "civil engineering",
            "civil",
            "eee",
            "mechanical engineering",
            "mechanical",
            "robotics and automation",
            "robotics",
            "food technology",
        ],
    ),
    (
        100_000,
        [
            "textile technology",
            "technical textiles",
        ],
    ),
]

_OTHER_PROGRAMS: List[Tuple[str, int, int, List[str]]] = [
    ("B.Sc (Hons) Agriculture", 20_000, 180_000, ["b.sc (hons) agriculture", "bsc (hons) agriculture", "bsc agriculture", "agriculture hons"]),
    ("B.Pharmacy", 20_000, 180_000, ["b.pharmacy", "b pharmacy", "bpharmacy"]),
    ("Pharm-D", 20_000, 260_000, ["pharm-d", "pharm d", "pharmd"]),
    ("BBA / BCA", 10_000, 120_000, ["bba", "bca", "bba / bca", "bba bca"]),
    ("BBA LL.B (Hons) / BA LL.B (Hons)", 10_000, 90_000, ["bba llb", "ba llb", "llb", "law"]),
    ("B.Sc (Mathematics, Statistics, Computers, Actuarial Science)", 10_000, 80_000, ["b.sc", "bsc maths", "bsc mathematics", "statistics", "actuarial", "computers"]),
    ("MBA (Business Administration / Business Analytics)", 10_000, 200_000, ["mba", "business analytics", "business administration"]),
    ("MCA", 10_000, 140_000, ["mca"]),
    ("M.Tech / M.Pharmacy / M.Sc Agriculture", 10_000, 100_000, ["m.tech", "mtech", "m.pharmacy", "mpharmacy", "m.sc agriculture", "msc agriculture"]),
    ("M.Sc (Chemistry, Organic Chemistry, Data Science) / M.A English", 10_000, 80_000, ["m.sc", "msc chemistry", "organic chemistry", "msc data science", "m.a english", "ma english"]),
    ("Diploma CSE / Diploma ECE", 10_000, 70_000, ["diploma cse", "diploma ece", "diploma"]),
    ("Ph.D (Internal)", 10_000, 40_000, ["ph.d", "phd", "ph.d internal", "internal phd"]),
]


def lookup_fees(query: str) -> Optional[Dict[str, Any]]:
    q = _norm(query)

    # B.Tech branch matching
    if _has_any(q, ["b.tech", "btech", "b tech", "engineering", "b.tech.", "bachelor of technology"]) or _has_any(
        q,
        ["cse", "ece", "eee", "it", "aiml", "cyber", "iot", "mechanical", "civil", "biotechnology", "bioinformatics"],
    ):
        for tuition, aliases in _BTECH_TUITION_GROUPS:
            if any(a in q for a in aliases):
                # Prefer canonical label from alias.
                label = "B.Tech"
                # Build a human-friendly course label
                if "cse" in q and "aiml" in q:
                    label = "B.Tech CSE – AI & ML"
                elif "cyber" in q:
                    label = "B.Tech CSE – Cyber Security"
                elif "iot" in q:
                    label = "B.Tech CSE – IoT"
                elif "data science" in q or "ds" in q:
                    label = "B.Tech CSE – Data Science"
                elif "cs-bs" in q or "cs bs" in q:
                    label = "B.Tech CS-BS"
                elif "cse" in q:
                    label = "B.Tech CSE"
                elif "ece" in q and "vlsi" in q:
                    label = "B.Tech ECE – VLSI"
                elif "ece" in q:
                    label = "B.Tech ECE"
                elif "eee" in q:
                    label = "B.Tech EEE"
                elif "it" in q:
                    label = "B.Tech IT"
                elif "mechanical" in q:
                    label = "B.Tech Mechanical"
                elif "civil" in q:
                    label = "B.Tech Civil"
                elif "biotechnology" in q:
                    label = "B.Tech Biotechnology"
                elif "bioinformatics" in q:
                    label = "B.Tech Bioinformatics"
                elif "biomedical" in q:
                    label = "B.Tech Biomedical Engineering"

                return _make_result(
                    kind="fees",
                    label=label,
                    components=[
                        Component("Admission fee", _inr(_BTECH_ADMISSION)),
                        Component("Tuition fee per year", _inr(tuition)),
                    ],
                    meta={"program": label},
                )

    # Other programs
    for program_label, admission, tuition, aliases in _OTHER_PROGRAMS:
        if any(a in q for a in aliases):
            return _make_result(
                kind="fees",
                label=program_label,
                components=[
                    Component("Admission fee", _inr(admission)),
                    Component("Tuition fee per year", _inr(tuition)),
                ],
                meta={"program": program_label},
            )

    # If user asks only about admission fee and mentions B.Tech
    if _has_any(q, ["admission fee", "admission", "joining fee"]) and _has_any(q, ["b.tech", "btech", "engineering"]):
        return _make_result(
            kind="fees",
            label="B.Tech",
            components=[Component("Admission fee", _inr(_BTECH_ADMISSION))],
            meta={"program": "B.Tech"},
        )

    return None


# ---------------------------------------------------------------------------
# TRANSPORT (route-wise yearly fees)
# ---------------------------------------------------------------------------

_TRANSPORT_ROUTES: Dict[str, int] = {
    "guntur-lalupuram-kakani-eenadu office": 25_500,
    "vijayawada": 49_000,
    "mangalagiri": 36_000,
    "kaja": 34_000,
    "tadepalli": 40_000,
    "pedavadlapudi": 32_000,
    "revendrapadu": 29_000,
    "thummapudi": 27_500,
    "duggirala main road": 26_000,
    "pedakonduru": 41_500,
    "tenali": 19_500,
    "chilakaluripeta": 46_500,
    "bapatla": 39_000,
    "ponnur": 26_500,
    "repalle": 46_500,
    "kankipadu": 52_000,
    "ibrahimpatnam / kondapalli": 53_000,
    "ibrahimpatnam": 53_000,
    "kondapalli": 53_000,
    "narsaraopeta": 53_000,
}


def _best_transport_route(query: str) -> Optional[str]:
    q = _norm(query)
    # exact-ish substring match first
    for route in _TRANSPORT_ROUTES.keys():
        if route in q:
            return route

    # token overlap score
    q_tokens = set(re.findall(r"[a-z0-9]+", q))
    best: Optional[Tuple[int, str]] = None
    for route in _TRANSPORT_ROUTES.keys():
        r_tokens = set(re.findall(r"[a-z0-9]+", route))
        overlap = len(q_tokens & r_tokens)
        if overlap <= 0:
            continue
        if best is None or overlap > best[0]:
            best = (overlap, route)

    return best[1] if best else None


def lookup_transport(query: str) -> Optional[Dict[str, Any]]:
    route = _best_transport_route(query)
    if not route:
        return None
    amount = _TRANSPORT_ROUTES[route]

    label = route.title()
    label = label.replace("-", "–")

    return _make_result(
        kind="transport",
        label=f"Transport fee ({label})",
        components=[Component("Yearly transport fee", _inr(amount))],
        meta={"route": label},
    )


# ---------------------------------------------------------------------------
# HOSTEL (year + AC/Non-AC)
# ---------------------------------------------------------------------------

_HOSTEL_YEARLY: Dict[int, Dict[str, int]] = {
    1: {"ac": 145_000, "non_ac": 115_000},
    2: {"ac": 135_000, "non_ac": 105_000},
    3: {"ac": 131_000, "non_ac": 99_000},
    4: {"ac": 125_000, "non_ac": 95_000},
}

_HOSTEL_SEMESTER_1ST_YEAR: Dict[str, int] = {
    "ac": 70_000,
    "non_ac": 55_000,
}

_HOSTEL_1ST_YEAR_REG_FEE = 5_000


def lookup_hostel(query: str) -> Optional[Dict[str, Any]]:
    q = _norm(query)
    year = _extract_year(q) or 1  # default to 1st year if unspecified
    ac_type = _detect_ac_type(q)
    if ac_type is None:
        # Without AC/Non-AC, we can't pick a verified exact number.
        return None

    if year not in _HOSTEL_YEARLY:
        return None

    wants_sem = _wants_per_semester(q)
    wants_year = _wants_per_year(q) or not wants_sem

    components: List[Component] = []

    if year == 1:
        yearly = _HOSTEL_YEARLY[1][ac_type]
        label = "Hostel fee (1st year, AC)" if ac_type == "ac" else "Hostel fee (1st year, Non-AC)"
        if wants_year:
            # Dataset states: "per year including ₹5,000 registration fee" for 1st year
            components.append(Component("Hostel fee per year (includes ₹5,000 registration fee)", _inr(yearly)))
        if wants_sem:
            sem = _HOSTEL_SEMESTER_1ST_YEAR[ac_type]
            components.append(Component("Hostel fee per semester", _inr(sem)))

        if components:
            return _make_result(
                kind="hostel",
                label=label,
                components=components,
                meta={"year": 1, "ac_type": ac_type},
            )
        return None

    # 2nd/3rd/4th years: only per-year amounts in dataset
    yearly = _HOSTEL_YEARLY[year][ac_type]
    y_label = f"Hostel fee ({year}nd year)" if year == 2 else f"Hostel fee ({year}rd year)" if year == 3 else f"Hostel fee ({year}th year)"
    if ac_type == "ac":
        y_label += ", AC"
    else:
        y_label += ", Non-AC"

    return _make_result(
        kind="hostel",
        label=y_label,
        components=[Component("Hostel fee per year", _inr(yearly))],
        meta={"year": year, "ac_type": ac_type},
    )


# ---------------------------------------------------------------------------
# Unified entry
# ---------------------------------------------------------------------------

_FINANCIAL_INTENTS = {"fees", "hostel", "transport"}


def lookup_verified_financial(query: str, intent: str) -> Optional[Dict[str, Any]]:
    """Lookup using the embedded verified dataset.

    Returns a serialisable dict compatible with the structured_numeric contract.
    """
    q = (query or "").strip()
    if not q:
        return None

    i = (intent or "").strip().lower()

    if i == "hostel" or _has_any(_norm(q), ["hostel", "hostal", "హాస్టల్", "హాస్టెల్"]):
        return lookup_hostel(q)

    if i == "transport" or _has_any(_norm(q), ["transport", "bus fee", "bus", "route", "ట్రాన్స్పోర్ట్", "బస్"]):
        return lookup_transport(q)

    # Default: fees
    return lookup_fees(q)


def format_verified_answer(structured: Dict[str, Any], language_style: str = "english") -> str:
    """Render a natural-language answer from a structured match.

    This is used to avoid raw numeric lists and to ensure the response reads naturally.
    """
    kind = (structured.get("kind") or "").strip().lower()
    label = (structured.get("label") or "").strip()
    meta = structured.get("meta") or {}
    components = structured.get("components") or []

    _PROGRAM_TE: Dict[str, str] = {
        "B.Tech": "బీటెక్",
        "B.Tech CSE": "బీటెక్ సీఎస్ఈ",
        "B.Tech IT": "బీటెక్ ఐటీ",
        "B.Tech ECE": "బీటెక్ ఈసీఈ",
        "B.Tech EEE": "బీటెక్ ఈఈఈ",
        "B.Tech Civil": "బీటెక్ సివిల్",
        "B.Tech Mechanical": "బీటెక్ మెకానికల్",
        "B.Tech CS-BS": "బీటెక్ సీఎస్-బీఎస్",
        "B.Tech CSE – AI & ML": "బీటెక్ సీఎస్ఈ – ఏఐ & ఎంఎల్",
        "B.Tech CSE – Cyber Security": "బీటెక్ సీఎస్ఈ – సైబర్ సెక్యూరిటీ",
        "B.Tech CSE – Data Science": "బీటెక్ సీఎస్ఈ – డేటా సైన్స్",
        "B.Tech CSE – IoT": "బీటెక్ సీఎస్ఈ – ఐఓటీ",
        "MBA (Business Administration / Business Analytics)": "ఎంబీఏ",
        "MCA": "ఎంసీఏ",
        "BBA / BCA": "బీబీఏ / బీసీఏ",
        "Ph.D (Internal)": "పీహెచ్‌డీ (ఇంటర్నల్)",
        "B.Pharmacy": "బీ ఫార్మసీ",
        "Pharm-D": "ఫార్మ్-డి",
    }
    _PROGRAM_HI: Dict[str, str] = {
        "B.Tech": "बी.टेक",
        "B.Tech CSE": "बी.टेक सीएसई",
        "B.Tech IT": "बी.टेक आईटी",
        "B.Tech ECE": "बी.टेक ईसीई",
        "B.Tech EEE": "बी.टेक ईईई",
        "B.Tech Civil": "बी.टेक सिविल",
        "B.Tech Mechanical": "बी.टेक मैकेनिकल",
        "B.Tech CS-BS": "बी.टेक सीएस-बीएस",
        "B.Tech CSE – AI & ML": "बी.टेक सीएसई – एआई & एमएल",
        "B.Tech CSE – Cyber Security": "बी.टेक सीएसई – साइबर सिक्योरिटी",
        "B.Tech CSE – Data Science": "बी.टेक सीएसई – डेटा साइंस",
        "B.Tech CSE – IoT": "बी.टेक सीएसई – आईओटी",
        "MBA (Business Administration / Business Analytics)": "एमबीए",
        "MCA": "एमसीए",
        "BBA / BCA": "बीबीए / बीसीए",
        "Ph.D (Internal)": "पीएचडी (इंटरनल)",
        "B.Pharmacy": "बी फार्मेसी",
        "Pharm-D": "फार्म-डी",
    }

    _ROUTE_TE: Dict[str, str] = {
        "Guntur-Lalupuram-Kakani-Eenadu Office": "గుంటూరు–లాలూపురం–కాకాని–ఈనాడు ఆఫీస్",
        "Vijayawada": "విజయవాడ",
        "Mangalagiri": "మంగళగిరి",
        "Kaja": "కాజా",
        "Tadepalli": "తాడేపల్లి",
        "Pedavadlapudi": "పెదవడ్లపూడి",
        "Revendrapadu": "రేవేంద్రపాడు",
        "Thummapudi": "తుమ్మపూడి",
        "Duggirala Main Road": "దుగ్గిరాల మెయిన్ రోడ్",
        "Pedakonduru": "పెదకొండూరు",
        "Tenali": "తెనాలి",
        "Chilakaluripeta": "చిలకలూరిపేట",
        "Bapatla": "బాపట్ల",
        "Ponnur": "పొన్నూరు",
        "Repalle": "రేపల్లె",
        "Kankipadu": "కంకిపాడు",
        "Ibrahimpatnam / Kondapalli": "ఇబ్రహీంపట్నం / కొండపల్లి",
        "Ibrahimpatnam": "ఇబ్రహీంపట్నం",
        "Kondapalli": "కొండపల్లి",
        "Narsaraopeta": "నరసరావుపేట",
    }
    _ROUTE_HI: Dict[str, str] = {
        "Guntur-Lalupuram-Kakani-Eenadu Office": "गुंटूर–लालुपुरम–काकानी–ईनाडु ऑफिस",
        "Vijayawada": "विजयवाड़ा",
        "Mangalagiri": "मंगलगिरि",
        "Kaja": "काजा",
        "Tadepalli": "ताडेपल्ली",
        "Pedavadlapudi": "पेदावडलपुड़ी",
        "Revendrapadu": "रेवेंद्रपाडु",
        "Thummapudi": "थुम्मपुड़ी",
        "Duggirala Main Road": "दुग्गिराला मेन रोड",
        "Pedakonduru": "पेदाकोंडुरु",
        "Tenali": "तेनाली",
        "Chilakaluripeta": "चिलकलूरिपेट",
        "Bapatla": "बापटला",
        "Ponnur": "पोन्नूर",
        "Repalle": "रेपल्ले",
        "Kankipadu": "कंकिपाडु",
        "Ibrahimpatnam / Kondapalli": "इब्राहिमपट्टनम / कोंडापल्ली",
        "Ibrahimpatnam": "इब्राहिमपट्टनम",
        "Kondapalli": "कोंडापल्ली",
        "Narsaraopeta": "नरसारावपेट",
    }

    def _loc_program(p: str) -> str:
        p = (p or "").strip()
        if lang == "telugu":
            return _PROGRAM_TE.get(p, p)
        if lang == "hindi":
            return _PROGRAM_HI.get(p, p)
        return p

    def _loc_route(r: str) -> str:
        r = (r or "").strip()
        if lang == "telugu":
            return _ROUTE_TE.get(r, r)
        if lang == "hindi":
            return _ROUTE_HI.get(r, r)
        return r

    def _get(name: str) -> Optional[str]:
        for c in components:
            if (c.get("label") or "").strip().lower() == name.lower():
                return (c.get("amount") or "").strip()
        return None

    lang = (language_style or "english").strip().lower()

    # Fees: admission + tuition
    if kind == "fees":
        program = _loc_program((meta.get("program") or label or "the program").strip())
        admission = _get("Admission fee")
        tuition = _get("Tuition fee per year")

        if lang == "telugu":
            parts: List[str] = []
            if admission and tuition:
                parts.append(f"విగ్నాన్ యూనివర్సిటీలో {program} కి అడ్మిషన్ ఫీజు {admission} ఉంటుంది, అలాగే ట్యూషన్ ఫీజు {tuition} సంవత్సరానికి ఉంటుంది.")
            elif admission:
                parts.append(f"విగ్నాన్ యూనివర్సిటీలో {program} కి అడ్మిషన్ ఫీజు {admission} ఉంటుంది.")
            elif tuition:
                parts.append(f"విగ్నాన్ యూనివర్సిటీలో {program} కి ట్యూషన్ ఫీజు {tuition} సంవత్సరానికి ఉంటుంది.")
            return " ".join(parts).strip()

        if lang == "hindi":
            parts = []
            if admission and tuition:
                parts.append(f"विग्नान यूनिवर्सिटी में {program} के लिए प्रवेश शुल्क {admission} है, और ट्यूशन शुल्क {tuition} प्रति वर्ष है।")
            elif admission:
                parts.append(f"विग्नान यूनिवर्सिटी में {program} के लिए प्रवेश शुल्क {admission} है।")
            elif tuition:
                parts.append(f"विग्नान यूनिवर्सिटी में {program} के लिए ट्यूशन शुल्क {tuition} प्रति वर्ष है।")
            return " ".join(parts).strip()

        # English
        if admission and tuition:
            return f"For {program}, the admission fee is {admission}, and the tuition fee is {tuition} per year."
        if admission:
            return f"For {program}, the admission fee is {admission}."
        if tuition:
            return f"For {program}, the tuition fee is {tuition} per year."

    if kind == "hostel":
        year = meta.get("year")
        ac_type = meta.get("ac_type")
        room_te = "ఏసీ" if ac_type == "ac" else "నాన్-ఏసీ" if ac_type == "non_ac" else ""
        room_hi = "एसी" if ac_type == "ac" else "नॉन-एसी" if ac_type == "non_ac" else ""
        year_te = f"{year}వ సంవత్సరం" if isinstance(year, int) else ""
        year_hi = f"{year}वर्ष" if isinstance(year, int) else ""

        # Prefer a single hostel fee component
        yearly_including = _get("Hostel fee per year (includes ₹5,000 registration fee)")
        yearly = _get("Hostel fee per year")
        sem = _get("Hostel fee per semester")

        if lang == "telugu":
            parts = []
            if yearly_including:
                parts.append(f"విజ్ఞాన్ యూనివర్సిటీలో {year_te} {room_te} హాస్టల్ ఛార్జీలు సంవత్సరానికి {yearly_including} (రిజిస్ట్రేషన్ ఫీజు సహా) ఉంటాయి.")
            elif yearly:
                parts.append(f"విజ్ఞాన్ యూనివర్సిటీలో {year_te} {room_te} హాస్టల్ ఛార్జీలు సంవత్సరానికి {yearly} ఉంటాయి.")
            if sem:
                parts.append(f"సెమిస్టర్‌కు {sem} ఉంటుంది.")
            return " ".join(parts).strip()

        if lang == "hindi":
            parts = []
            if yearly_including:
                parts.append(f"Vignan University में {year_hi} {room_hi} हॉस्टल के लिए हॉस्टल शुल्क {yearly_including} प्रति वर्ष है (₹5,000 पंजीकरण शुल्क सहित)।")
            elif yearly:
                parts.append(f"Vignan University में {year_hi} {room_hi} हॉस्टल के लिए हॉस्टल शुल्क {yearly} प्रति वर्ष है।")
            if sem:
                parts.append(f"और प्रति सेमेस्टर {sem} है।")
            return " ".join(parts).strip()

        # English
        parts = []
        if yearly_including:
            parts.append(f"For {label}, the hostel fee is {yearly_including} per year (including ₹5,000 registration fee).")
        elif yearly:
            parts.append(f"For {label}, the hostel fee is {yearly} per year.")
        if sem:
            parts.append(f"It is {sem} per semester.")
        return " ".join(parts).strip()

    if kind == "transport":
        yearly = _get("Yearly transport fee")
        route = _loc_route((meta.get("route") or "").strip())
        if lang == "telugu" and yearly:
            return f"విగ్నాన్ యూనివర్సిటీ ట్రాన్స్‌పోర్ట్‌లో {route} రూట్‌కు సంవత్సరానికి బస్ ఫీజు {yearly} ఉంటుంది."
        if lang == "hindi" and yearly:
            return f"विग्नान यूनिवर्सिटी के ट्रांसपोर्ट में {route} रूट के लिए वार्षिक बस शुल्क {yearly} है।"
        if yearly:
            return f"For {label}, the yearly transport fee is {yearly}."

    # Fallback: join components without raw lists
    if components:
        joined = "; ".join(f"{c.get('label')}: {c.get('amount')}" for c in components if c.get("amount"))
        return f"{label}: {joined}".strip(": ")

    return ""
