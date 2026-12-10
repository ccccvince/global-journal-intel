"""Country metadata, UN M49 regions, World Bank income groups, North/South schemes, and study-country extraction."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

# (iso2): (name_zh, name_en, m49_region, wb_income, is_global_north)
# m49_region keys:
#   north_america, europe, oceania, east_asia, south_asia, southeast_asia,
#   latin_america, sub_saharan_africa, mena, central_asia
M49_REGION_LABELS: Dict[str, str] = {
    "north_america": "北美",
    "europe": "欧洲",
    "oceania": "大洋洲",
    "east_asia": "东亚",
    "south_asia": "南亚",
    "southeast_asia": "东南亚",
    "latin_america": "拉丁美洲与加勒比",
    "sub_saharan_africa": "撒哈拉以南非洲",
    "mena": "中东与北非",
    "central_asia": "中亚与高加索",
    "other": "其他/跨区域",
}

COUNTRY_CATALOG: Dict[str, Tuple[str, str, str, str, bool]] = {
    # North America
    "US": ("美国", "United States", "north_america", "high_income", True),
    "CA": ("加拿大", "Canada", "north_america", "high_income", True),
    # Europe (Global North)
    "GB": ("英国", "United Kingdom", "europe", "high_income", True),
    "DE": ("德国", "Germany", "europe", "high_income", True),
    "FR": ("法国", "France", "europe", "high_income", True),
    "NL": ("荷兰", "Netherlands", "europe", "high_income", True),
    "ES": ("西班牙", "Spain", "europe", "high_income", True),
    "IT": ("意大利", "Italy", "europe", "high_income", True),
    "CH": ("瑞士", "Switzerland", "europe", "high_income", True),
    "SE": ("瑞典", "Sweden", "europe", "high_income", True),
    "NO": ("挪威", "Norway", "europe", "high_income", True),
    "DK": ("丹麦", "Denmark", "europe", "high_income", True),
    "FI": ("芬兰", "Finland", "europe", "high_income", True),
    "BE": ("比利时", "Belgium", "europe", "high_income", True),
    "AT": ("奥地利", "Austria", "europe", "high_income", True),
    "IE": ("爱尔兰", "Ireland", "europe", "high_income", True),
    "PT": ("葡萄牙", "Portugal", "europe", "high_income", True),
    "PL": ("波兰", "Poland", "europe", "high_income", True),
    "CZ": ("捷克", "Czechia", "europe", "high_income", True),
    "HU": ("匈牙利", "Hungary", "europe", "high_income", True),
    "GR": ("希腊", "Greece", "europe", "high_income", True),
    "RO": ("罗马尼亚", "Romania", "europe", "high_income", True),
    "BG": ("保加利亚", "Bulgaria", "europe", "high_income", True),
    "HR": ("克罗地亚", "Croatia", "europe", "high_income", True),
    "SI": ("斯洛文尼亚", "Slovenia", "europe", "high_income", True),
    "SK": ("斯洛伐克", "Slovakia", "europe", "high_income", True),
    "EE": ("爱沙尼亚", "Estonia", "europe", "high_income", True),
    "LV": ("拉脱维亚", "Latvia", "europe", "high_income", True),
    "LT": ("立陶宛", "Lithuania", "europe", "high_income", True),
    "IS": ("冰岛", "Iceland", "europe", "high_income", True),
    "LU": ("卢森堡", "Luxembourg", "europe", "high_income", True),
    "MT": ("马耳他", "Malta", "europe", "high_income", True),
    "CY": ("塞浦路斯", "Cyprus", "europe", "high_income", True),
    "RS": ("塞尔维亚", "Serbia", "europe", "upper_middle", True),
    "UA": ("乌克兰", "Ukraine", "europe", "upper_middle", True),
    "RU": ("俄罗斯", "Russia", "europe", "high_income", True),
    "BY": ("白俄罗斯", "Belarus", "europe", "upper_middle", True),
    "BA": ("波黑", "Bosnia and Herzegovina", "europe", "upper_middle", True),
    "AL": ("阿尔巴尼亚", "Albania", "europe", "upper_middle", True),
    "MK": ("北马其顿", "North Macedonia", "europe", "upper_middle", True),
    "MD": ("摩尔多瓦", "Moldova", "europe", "upper_middle", True),
    # Oceania
    "AU": ("澳大利亚", "Australia", "oceania", "high_income", True),
    "NZ": ("新西兰", "New Zealand", "oceania", "high_income", True),
    "FJ": ("斐济", "Fiji", "oceania", "upper_middle", False),
    "PG": ("巴布亚新几内亚", "Papua New Guinea", "oceania", "lower_middle", False),
    # East Asia
    "CN": ("中国", "China", "east_asia", "upper_middle", False),
    "HK": ("中国香港", "Hong Kong", "east_asia", "high_income", False),
    "TW": ("中国台湾", "Taiwan", "east_asia", "high_income", False),
    "MO": ("中国澳门", "Macao", "east_asia", "high_income", False),
    "JP": ("日本", "Japan", "east_asia", "high_income", True),
    "KR": ("韩国", "South Korea", "east_asia", "high_income", True),
    "MN": ("蒙古", "Mongolia", "east_asia", "upper_middle", False),
    # Southeast Asia
    "SG": ("新加坡", "Singapore", "southeast_asia", "high_income", False),
    "MY": ("马来西亚", "Malaysia", "southeast_asia", "upper_middle", False),
    "ID": ("印度尼西亚", "Indonesia", "southeast_asia", "upper_middle", False),
    "TH": ("泰国", "Thailand", "southeast_asia", "upper_middle", False),
    "VN": ("越南", "Vietnam", "southeast_asia", "lower_middle", False),
    "PH": ("菲律宾", "Philippines", "southeast_asia", "lower_middle", False),
    "KH": ("柬埔寨", "Cambodia", "southeast_asia", "lower_middle", False),
    "MM": ("缅甸", "Myanmar", "southeast_asia", "lower_middle", False),
    "BN": ("文莱", "Brunei", "southeast_asia", "high_income", False),
    "LA": ("老挝", "Laos", "southeast_asia", "lower_middle", False),
    # South Asia
    "IN": ("印度", "India", "south_asia", "lower_middle", False),
    "PK": ("巴基斯坦", "Pakistan", "south_asia", "lower_middle", False),
    "BD": ("孟加拉国", "Bangladesh", "south_asia", "lower_middle", False),
    "LK": ("斯里兰卡", "Sri Lanka", "south_asia", "lower_middle", False),
    "NP": ("尼泊尔", "Nepal", "south_asia", "lower_middle", False),
    "AF": ("阿富汗", "Afghanistan", "south_asia", "low_income", False),
    "BT": ("不丹", "Bhutan", "south_asia", "lower_middle", False),
    # MENA
    "IL": ("以色列", "Israel", "mena", "high_income", True),
    "TR": ("土耳其", "Turkey", "mena", "upper_middle", False),
    "IR": ("伊朗", "Iran", "mena", "upper_middle", False),
    "SA": ("沙特阿拉伯", "Saudi Arabia", "mena", "high_income", False),
    "AE": ("阿联酋", "United Arab Emirates", "mena", "high_income", False),
    "EG": ("埃及", "Egypt", "mena", "lower_middle", False),
    "QA": ("卡塔尔", "Qatar", "mena", "high_income", False),
    "KW": ("科威特", "Kuwait", "mena", "high_income", False),
    "OM": ("阿曼", "Oman", "mena", "high_income", False),
    "BH": ("巴林", "Bahrain", "mena", "high_income", False),
    "JO": ("约旦", "Jordan", "mena", "lower_middle", False),
    "LB": ("黎巴嫩", "Lebanon", "mena", "lower_middle", False),
    "MA": ("摩洛哥", "Morocco", "mena", "lower_middle", False),
    "TN": ("突尼斯", "Tunisia", "mena", "lower_middle", False),
    "DZ": ("阿尔及利亚", "Algeria", "mena", "upper_middle", False),
    "IQ": ("伊拉克", "Iraq", "mena", "upper_middle", False),
    "PS": ("巴勒斯坦", "Palestine", "mena", "lower_middle", False),
    "YE": ("也门", "Yemen", "mena", "low_income", False),
    "SY": ("叙利亚", "Syria", "mena", "low_income", False),
    "LY": ("利比亚", "Libya", "mena", "upper_middle", False),
    # Latin America & Caribbean
    "BR": ("巴西", "Brazil", "latin_america", "upper_middle", False),
    "MX": ("墨西哥", "Mexico", "latin_america", "upper_middle", False),
    "AR": ("阿根廷", "Argentina", "latin_america", "upper_middle", False),
    "CL": ("智利", "Chile", "latin_america", "high_income", False),
    "CO": ("哥伦比亚", "Colombia", "latin_america", "upper_middle", False),
    "PE": ("秘鲁", "Peru", "latin_america", "upper_middle", False),
    "EC": ("厄瓜多尔", "Ecuador", "latin_america", "upper_middle", False),
    "UY": ("乌拉圭", "Uruguay", "latin_america", "high_income", False),
    "CR": ("哥斯达黎加", "Costa Rica", "latin_america", "upper_middle", False),
    "CU": ("古巴", "Cuba", "latin_america", "upper_middle", False),
    "VE": ("委内瑞拉", "Venezuela", "latin_america", "upper_middle", False),
    "BO": ("玻利维亚", "Bolivia", "latin_america", "lower_middle", False),
    "PY": ("巴拉圭", "Paraguay", "latin_america", "upper_middle", False),
    "PA": ("巴拿马", "Panama", "latin_america", "high_income", False),
    "GT": ("危地马拉", "Guatemala", "latin_america", "upper_middle", False),
    "DO": ("多米尼加", "Dominican Republic", "latin_america", "upper_middle", False),
    "JM": ("牙买加", "Jamaica", "latin_america", "upper_middle", False),
    "TT": ("特立尼达和多巴哥", "Trinidad and Tobago", "latin_america", "high_income", False),
    "PR": ("波多黎各", "Puerto Rico", "latin_america", "high_income", True),
    # Sub-Saharan Africa
    "ZA": ("南非", "South Africa", "sub_saharan_africa", "upper_middle", False),
    "NG": ("尼日利亚", "Nigeria", "sub_saharan_africa", "lower_middle", False),
    "KE": ("肯尼亚", "Kenya", "sub_saharan_africa", "lower_middle", False),
    "GH": ("加纳", "Ghana", "sub_saharan_africa", "lower_middle", False),
    "ET": ("埃塞俄比亚", "Ethiopia", "sub_saharan_africa", "low_income", False),
    "UG": ("乌干达", "Uganda", "sub_saharan_africa", "low_income", False),
    "TZ": ("坦桑尼亚", "Tanzania", "sub_saharan_africa", "lower_middle", False),
    "ZW": ("津巴布韦", "Zimbabwe", "sub_saharan_africa", "lower_middle", False),
    "BW": ("博茨瓦纳", "Botswana", "sub_saharan_africa", "upper_middle", False),
    "SN": ("塞内加尔", "Senegal", "sub_saharan_africa", "lower_middle", False),
    "CM": ("喀麦隆", "Cameroon", "sub_saharan_africa", "lower_middle", False),
    "RW": ("卢旺达", "Rwanda", "sub_saharan_africa", "low_income", False),
    "ZM": ("赞比亚", "Zambia", "sub_saharan_africa", "lower_middle", False),
    "MW": ("马拉维", "Malawi", "sub_saharan_africa", "low_income", False),
    "MZ": ("莫桑比克", "Mozambique", "sub_saharan_africa", "low_income", False),
    "NA": ("纳米比亚", "Namibia", "sub_saharan_africa", "upper_middle", False),
    "CI": ("科特迪瓦", "Côte d'Ivoire", "sub_saharan_africa", "lower_middle", False),
    "SD": ("苏丹", "Sudan", "sub_saharan_africa", "low_income", False),
    "MU": ("毛里求斯", "Mauritius", "sub_saharan_africa", "upper_middle", False),
    "AO": ("安哥拉", "Angola", "sub_saharan_africa", "lower_middle", False),
    "CD": ("刚果（金）", "DR Congo", "sub_saharan_africa", "low_income", False),
    "BJ": ("贝宁", "Benin", "sub_saharan_africa", "lower_middle", False),
    "ML": ("马里", "Mali", "sub_saharan_africa", "low_income", False),
    "BF": ("布基纳法索", "Burkina Faso", "sub_saharan_africa", "low_income", False),
    # Central Asia & Caucasus
    "KZ": ("哈萨克斯坦", "Kazakhstan", "central_asia", "upper_middle", False),
    "UZ": ("乌兹别克斯坦", "Uzbekistan", "central_asia", "lower_middle", False),
    "AZ": ("阿塞拜疆", "Azerbaijan", "central_asia", "upper_middle", False),
    "GE": ("格鲁吉亚", "Georgia", "central_asia", "upper_middle", False),
    "AM": ("亚美尼亚", "Armenia", "central_asia", "upper_middle", False),
    "KG": ("吉尔吉斯斯坦", "Kyrgyzstan", "central_asia", "lower_middle", False),
    # Synthetic macro-regions for study_object extraction when no single country is named
    "REG_AFRICA": ("非洲（区域）", "Africa (Region)", "sub_saharan_africa", "lower_middle", False),
    "REG_LATAM": ("拉丁美洲（区域）", "Latin America (Region)", "latin_america", "upper_middle", False),
    "REG_GSOUTH": ("全球南方（宏观）", "Global South (Macro)", "other", "lower_middle", False),
    "REG_GNORTH": ("全球北方（宏观）", "Global North (Macro)", "other", "high_income", True),
    "REG_EU": ("欧洲/欧盟（区域）", "Europe / EU (Region)", "europe", "high_income", True),
    "REG_MENA": ("中东与阿拉伯世界", "Arab World / MENA", "mena", "lower_middle", False),
    "REG_SEASIA": ("东南亚（区域）", "Southeast Asia (Region)", "southeast_asia", "lower_middle", False),
    "REG_EASIA": ("东亚（区域）", "East Asia (Region)", "east_asia", "upper_middle", False),
}


def get_country_info(code: str) -> Dict[str, str]:
    c = (code or "").strip().upper()
    row = COUNTRY_CATALOG.get(c)
    if not row:
        return {
            "code": c or "UNKNOWN",
            "name_zh": c or "未标注",
            "name_en": c or "Unknown",
            "m49_region": "other",
            "m49_label": M49_REGION_LABELS["other"],
            "wb_income": "unspecified",
            "is_global_north": False,
        }
    name_zh, name_en, m49, wb, is_north = row
    return {
        "code": c,
        "name_zh": name_zh,
        "name_en": name_en,
        "m49_region": m49,
        "m49_label": M49_REGION_LABELS.get(m49, m49),
        "wb_income": wb,
        "is_global_north": is_north,
    }


def classify_analytical_group(code: str, scheme: str = "china_separate") -> str:
    c = (code or "").strip().upper()
    row = COUNTRY_CATALOG.get(c)
    if not row:
        return "other_or_unspecified"
    _, _, _, wb, is_north = row
    if scheme == "wb_income":
        return "high_income" if wb == "high_income" else "middle_low_income"
    if scheme == "unctad_binary":
        return "global_north" if is_north else "global_south"
    # Default: china_separate
    if c in {"CN", "HK", "MO"}:
        return "china"
    return "global_north" if is_north else "global_south_excluding_china"


def is_south_group(group: str) -> bool:
    return group in {"global_south", "global_south_excluding_china", "middle_low_income"}


def is_north_group(group: str) -> bool:
    return group in {"global_north", "high_income"}


# Study-object country / macro-region gazetteer (case-aware where needed to avoid false positives).
# Tuple: (code, pattern_str, case_sensitive)
_STUDY_COUNTRY_RULES: List[Tuple[str, str, bool]] = [
    ("CN", r"\bChina\b|\bChinese\b|\bPRC\b|中国(?!台湾|香港|澳门)", False),
    ("HK", r"\bHong Kong\b|中国香港|香港", False),
    ("TW", r"\bTaiwan(?:ese)?\b|台湾", False),
    ("US", r"\bUnited States\b|\bU\.S\.A?\.?\b|\bAmerican\s+(?:publishing|publishers?|journals?|book|university press)|美国", False),
    ("GB", r"\bUnited Kingdom\b|\bBritain\b|\bBritish\b|\bEngland\b|\bScotland\b|\bUK\s+(?:publishing|publishers?|journals?|academic|universit|book|market|research)|英国", False),
    ("CA", r"\bCanada\b|\bCanadian\b|加拿大", False),
    ("DE", r"\bGermany\b|\bGerman\b|德国", False),
    ("FR", r"\bFrance\b|\bFrench\b|法国", False),
    ("NL", r"\bNetherlands\b|\bDutch\b|荷兰", False),
    ("ES", r"\bSpain\b|\bSpanish\s+(?:publishing|journals?|book|publishers?|academic)|西班牙", False),
    ("IT", r"\bItaly\b|\bItalian\b|意大利", False),
    ("CH", r"\bSwitzerland\b|\bSwiss\b|瑞士", False),
    ("SE", r"\bSweden\b|\bSwedish\b|瑞典", False),
    ("NO", r"\bNorway\b|\bNorwegian\b|挪威", False),
    ("DK", r"\bDenmark\b|\bDanish\b|丹麦", False),
    ("FI", r"\bFinland\b|\bFinnish\b|芬兰", False),
    ("PL", r"\bPoland\b|\bPolish\b|波兰", False),
    ("PT", r"\bPortugal\b|\bPortuguese\s+(?:publishing|journals?|book)|葡萄牙", False),
    ("RU", r"\bRussia(?:n)?\b|俄罗斯", False),
    ("UA", r"\bUkraine\b|\bUkrainian\b|乌克兰", False),
    ("AU", r"\bAustralia(?:n)?\b|澳大利亚", False),
    ("NZ", r"\bNew Zealand\b|新西兰", False),
    ("JP", r"\bJapan(?:ese)?\b|日本", False),
    ("KR", r"\bSouth Korea(?:n)?\b|\bKorea(?:n)?\b|韩国", False),
    ("SG", r"\bSingapore(?:an)?\b|新加坡", False),
    ("IN", r"\bIndia\b(?!na\b)|\bIndian\s+(?:journals?|publishing|publishers?|academic|book|scholars?|research)|印度", False),
    ("PK", r"\bPakistan(?:i)?\b|巴基斯坦", False),
    ("BD", r"\bBangladesh(?:i)?\b|孟加拉", False),
    ("LK", r"\bSri Lanka(?:n)?\b|斯里兰卡", False),
    ("ID", r"\bIndonesia(?:n)?\b|印度尼西亚|印尼", False),
    ("MY", r"\bMalaysia(?:n)?\b|马来西亚", False),
    ("TH", r"\bThailand\b|\bThai\b|泰国", False),
    ("VN", r"\bVietnam(?:ese)?\b|越南", False),
    ("PH", r"\bPhilippines\b|\bFilipino\b|菲律宾", False),
    ("BR", r"\bBrazil(?:ian)?\b|\bBrasil(?:eir[ao]s?)?\b|巴西", False),
    ("MX", r"\bM[eé]xico\b|\bMexican[ao]?s?\b|墨西哥", False),
    ("AR", r"\bArgentina\b|\bArgentin[ao]s?\b|\bArgentine\b|阿根廷", False),
    ("CL", r"\bChile(?:an)?\b|\bChilen[ao]s?\b|智利", False),
    ("CO", r"\bColombia(?:n)?\b|\bColombian[ao]s?\b|哥伦比亚", False),
    ("PE", r"\bPer[uú](?:vian)?\b|\bPeruan[ao]s?\b|秘鲁", False),
    ("CR", r"\bCosta\s+Rica\b|\bCostarricenses?\b|哥斯达黎加", False),
    ("CU", r"\bCuba(?:n)?\b|\bCuban[ao]s?\b|古巴", False),
    ("ZA", r"\bSouth Africa(?:n)?\b|南非", False),
    ("NG", r"\bNigeria(?:n)?\b|尼日利亚", False),
    ("KE", r"\bKenya(?:n)?\b|肯尼亚", False),
    ("GH", r"\bGhana(?:ian)?\b|加纳", False),
    ("ET", r"\bEthiopia(?:n)?\b|埃塞俄比亚", False),
    ("UG", r"\bUganda(?:n)?\b|乌干达", False),
    ("TZ", r"\bTanzania(?:n)?\b|坦桑尼亚", False),
    ("ZW", r"\bZimbabwe(?:an)?\b|津巴布韦", False),
    ("EG", r"\bEgypt(?:ian)?\b|埃及", False),
    ("IR", r"\bIran(?:ian)?\b|伊朗", False),
    ("TR", r"\bTurkey\b|\bTürkiye\b|\bTurkish\b|土耳其", True),
    ("SA", r"\bSaudi Arabia(?:n)?\b|沙特", False),
    ("AE", r"\bUnited Arab Emirates\b|\bUAE\b|阿联酋", False),
    ("IL", r"\bIsrael(?:i)?\b|以色列", False),
    ("LT", r"\bLithuania(?:n)?\b|立陶宛", False),
    ("HR", r"\bCroatia(?:n)?\b|克罗地亚", False),
    ("RS", r"\bSerbia(?:n)?\b|塞尔维亚", False),
    ("CZ", r"\bCzech(?:ia|\s+Republic)\b|捷克", False),
    ("IE", r"\bIreland\b|\bIrish\b|爱尔兰", False),
    ("BE", r"\bBelgium\b|\bBelgian\b|比利时", False),
    ("AT", r"\bAustria(?:n)?\b|奥地利", False),
    ("GR", r"\bGreece\b|\bGreek\b|希腊", False),
    ("RO", r"\bRomania(?:n)?\b|罗马尼亚", False),
    ("HU", r"\bHungary\b|\bHungarian\b|匈牙利", False),
    ("KZ", r"\bKazakhstan\b|哈萨克斯坦", False),
    # Macro-region signals (captured when papers analyze a region or Global South/North directly)
    ("REG_AFRICA", r"\bSub-?Saharan Africa\b|\bAfrican\s+(?:journals?|publishing|publishers?|scholars?|academic|books?|research)\b|\bAJOL\b|非洲", False),
    ("REG_LATAM", r"\bLatin America(?:n)?\b|\bAm[eé]rica\s+Latina\b|\bLatinoam[eé]rica(?:n[ao]s?)?\b|\bIbero-?Am[eé]rica(?:n[ao]s?)?\b|\bSciELO\b|\bRedalyc\b|\bAmeliCA\b|\bLatindex\b|拉丁美洲|拉美", False),
    ("REG_GSOUTH", r"\bGlobal South\b|\bSur\s+Global\b|\bSul\s+Global\b|\bdeveloping\s+(?:countries|nations|world)\b|\blow-? and middle-?income\b|\bLMICs?\b|全球南方|发展中国家", False),
    ("REG_GNORTH", r"\bGlobal North\b|\bWestern\s+(?:publishers?|journals?|publishing)\b|全球北方", False),
    ("REG_EU", r"\bEuropean Union\b|\bEuropean\s+(?:publishing|journals?|publishers?|open access|Commission|book)\b|\bNordic\s+(?:countries|publishing|journals?)\b|欧盟", False),
    ("REG_MENA", r"\bArab\s+(?:world|countries|journals?|publishing)\b|\bMiddle East\b|\bMENA\b|中东|阿拉伯", False),
    ("REG_SEASIA", r"\bSoutheast Asia(?:n)?\b|\bASEAN\b|东南亚", False),
    ("REG_EASIA", r"\bEast Asia(?:n)?\b|东亚", False),
]

_COMPILED_STUDY_RULES = [
    (code, re.compile(pat, 0 if cs else re.IGNORECASE))
    for code, pat, cs in _STUDY_COUNTRY_RULES
]


def extract_study_countries(title: str, abstract: str = "") -> List[Dict[str, str]]:
    """Extract study-object countries/macro-regions from title & abstract with evidence terms."""
    title_text = (title or "").strip()
    abs_text = (abstract or "").strip()
    found: Dict[str, Dict[str, str]] = {}

    for code, pattern in _COMPILED_STUDY_RULES:
        m_title = pattern.search(title_text) if title_text else None
        m_abs = pattern.search(abs_text) if (not m_title and abs_text) else None
        match = m_title or m_abs
        if not match:
            continue
        info = get_country_info(code)
        found[code] = {
            "country_code": code,
            "region_code": info["m49_region"],
            "analytical_group": classify_analytical_group(code, "china_separate"),
            "evidence_term": match.group(0).strip()[:80],
            "confidence": 0.9 if m_title else 0.72,
            "method": "title_gazetteer" if m_title else "abstract_gazetteer",
        }
    return list(found.values())
