from app.inci import Matcher, key, parse_and_match, split_inci

SUBS = [
    {"id": "tpo", "name": "Trimethylbenzoyl diphenylphosphine oxide", "inci_names": ["Trimethylbenzoyl Diphenylphosphine Oxide"],
     "synonyms": ["TPO"], "cas": ["75980-60-8"]},
    {"id": "lilial", "name": "Butylphenyl methylpropional", "inci_names": ["Butylphenyl Methylpropional"], "synonyms": ["Lilial"], "cas": ["80-54-6"]},
    {"id": "iron-oxide", "name": "Iron oxides", "inci_names": ["CI 77491", "Iron Oxides"], "synonyms": [], "cas": []},
    {"id": "zpt", "name": "Zinc pyrithione", "inci_names": ["Zinc Pyrithione"], "synonyms": [], "cas": ["13463-41-7"]},
    {"id": "bhc", "name": "beta-hydroxy carotene", "inci_names": ["Beta-Hydroxy Carotene"], "synonyms": [], "cas": []},
    {"id": "sal", "name": "Salicylic acid", "inci_names": ["Salicylic Acid"], "synonyms": [], "cas": ["69-72-7"]},
]
M = Matcher(SUBS)


def ids(text):
    return [m.substance_id for m in parse_and_match(text, M)]


def test_split_basic():
    t = split_inci("Ingredients: Aqua (Water), Glycerin, Parfum (Fragrance)*, Tocopherol 0.5%.")
    assert t == ["Aqua (Water)", "Glycerin", "Parfum (Fragrance)", "Tocopherol"]


def test_split_may_contain_and_newlines():
    t = split_inci("Aqua\nGlycerin; Mica\n[+/- CI 77491, CI 77492]")
    assert t == ["Aqua", "Glycerin", "Mica", "CI 77491", "CI 77492"]
    t = split_inci("Talc, Mica. May contain: CI 77491, CI 77891")
    assert "CI 77491" in t and "CI 77891" in t and "Mica" in t


def test_parentheses_not_split():
    assert split_inci("Aqua (Water, Eau), Glycerin") == ["Aqua (Water, Eau)", "Glycerin"]


def test_key_normalisation():
    assert key("Butylphenyl-Methylpropional") == key("BUTYLPHENYL METHYLPROPIONAL")
    assert key("β-Hydroxy Carotene") == key("Beta-Hydroxy Carotene")
    assert key("C.I. 77491") == key("CI 77491") == "ci77491"


def test_exact_synonym_cas_ci():
    assert ids("Aqua, Butylphenyl Methylpropional") == [None, "lilial"]
    assert ids("Lilial") == ["lilial"]
    assert ids("TPO (75980-60-8)") == ["tpo"]
    assert ids("Iron oxides (CI 77491)") == ["iron-oxide"]
    assert ids("C.I. 77491") == ["iron-oxide"]
    assert ids("β-hydroxy carotene") == ["bhc"]


def test_salt_and_fuzzy():
    m = parse_and_match("Sodium Salicylic Acid", M)[0]
    assert m.substance_id == "sal" and m.method == "salt_stripped" and m.confidence < 1
    m = parse_and_match("Butylphenyl Methylpropionol", M)[0]      # OCR typo
    assert m.substance_id == "lilial" and m.method == "fuzzy" and 0.6 <= m.confidence < 0.9
    # zinc is not stripped as a salt (zinc pyrithione != other pyrithiones)
    assert parse_and_match("Sodium Pyrithione", M)[0].substance_id is None


def test_and_split_only_when_needed():
    assert ids("Zinc Pyrithione and Butylphenyl Methylpropional") == ["zpt", "lilial"]


def test_unmatched_explicit():
    m = parse_and_match("Glycerin", M)[0]
    assert m.substance_id is None and m.method == "none" and m.confidence == 0.0


def test_ocr_noise():
    assert ids("Aqua , , Glycerin** ,Butylphenyl  Methylpropional¹ ,") == [None, None, "lilial"]
