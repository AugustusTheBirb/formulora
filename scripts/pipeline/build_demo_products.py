"""Write data/demo_products.json: composed (not real-product) INCI lists that each hit >=1 pipeline substance.
Checks that every expected hit id exists in data/substances.json and that its INCI appears in the list."""
import json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
subs = {s["id"]: s for s in json.loads((ROOT / "data/substances.json").read_text())["substances"]}
P = [
 {"id": "spf50-fluid", "name": "Daily Shield SPF 50 Sun Fluid", "category": "sunscreen",
  "inci_text": "Aqua, Homosalate, Octocrylene, Ethylhexyl Salicylate, Butyl Methoxydibenzoylmethane, Diethylamino Hydroxybenzoyl Hexyl Benzoate, Cyclopentasiloxane, Glycerin, Alcohol Denat., Silica, C12-15 Alkyl Benzoate, Tocopheryl Acetate, Carbomer, Aminomethyl Propanol, Phenoxyethanol, Ethylhexylglycerin, Parfum, Benzyl Salicylate, Disodium EDTA",
  "expected_hits": ["octocrylene", "dhhb", "d5-cyclopentasiloxane", "aminomethyl-propanol", "benzyl-salicylate"]},
 {"id": "body-mist", "name": "Lemon Blossom Eau de Parfum / Body Mist", "category": "fragrance",
  "inci_text": "Alcohol Denat., Parfum, Aqua, Benzophenone-2, Butylated Hydroxytoluene, Benzyl Salicylate, Citral, Geraniol, Limonene, Linalool, Hydroxycitronellal, Coumarin, CI 14700, CI 19140",
  "expected_hits": ["benzophenone-2", "benzyl-salicylate", "citral", "geraniol", "hydroxycitronellal"],
  "notes": "Fragrance-compound constituents such as Heliotropine, Hexamethylindanopyran (Galaxolide), Acetyl Hexamethyl Tetralin (Tonalide), Cyclamen Aldehyde or Acetophenone hide inside 'Parfum' on EU labels and require the perfumer's composition statement."},
 {"id": "uv-gel-polish", "name": "Long-Wear UV/LED Gel Nail Colour", "category": "nail gel",
  "inci_text": "Di-HEMA Trimethylhexyl Dicarbamate, Tetrahydrofurfuryl Methacrylate, Hydroxypropyl Methacrylate, Isobornyl Methacrylate, Ethyl Trimethylbenzoyl Phenylphosphinate, Ethylhexyl Dimethyl PABA, Silica, Benzophenone-1, Triphenyl Phosphate, Polyethylene Terephthalate, CI 77891, CI 15850",
  "expected_hits": ["tetrahydrofurfuryl-methacrylate", "padimate-o", "benzophenone-1", "triphenyl-phosphate", "microplastics", "titanium-dioxide"]},
 {"id": "semi-permanent-dye", "name": "Copper Glow Semi-Permanent Colour Mask", "category": "hair dye",
  "inci_text": "Aqua, Cetearyl Alcohol, Behentrimonium Chloride, Glycerin, Basic Brown 16, Basic Blue 99, HC Blue No. 2, HC Yellow No. 2, Hydroxyethylcellulose, Aminomethyl Propanol, Citric Acid, Phenoxyethanol, Parfum, Citral",
  "expected_hits": ["basic-brown-16", "basic-blue-99", "aminomethyl-propanol", "citral"]},
 {"id": "tea-tree-night-cream", "name": "Clear Skin Tea Tree & Retinol Night Cream", "category": "moisturiser",
  "inci_text": "Aqua, Caprylic/Capric Triglyceride, Glycerin, Cetearyl Alcohol, Melaleuca Alternifolia (Tea Tree) Leaf Oil, Retinol, Phytonadione Epoxide, Cannabidiol, Cyclopentasiloxane, Dimethicone, Carbomer, Aminomethyl Propanol, BHA, Methylparaben, Butylparaben, Tocopherol, Parfum",
  "expected_hits": ["tea-tree-oil", "retinol", "phytonadione-epoxide", "cannabidiol", "d5-cyclopentasiloxane", "aminomethyl-propanol", "butylated-hydroxyanisole", "methylparaben", "butylparaben"]},
 {"id": "lash-serum", "name": "Lash Boost Growth Serum", "category": "eyelash serum",
  "inci_text": "Aqua, Glycerin, Pentylene Glycol, Isopropyl Cloprostenate, Biotinoyl Tripeptide-1, Hydroxyethylcellulose, Sodium Hyaluronate, Panthenol, Phenoxyethanol, Ethylhexylglycerin",
  "expected_hits": ["prostaglandin-analogues"]},
]
for p in P:
    p["origin"] = "composed"
    p["origin_note"] = "Composed for the demo from typical formulations in the category; not copied from a real product."
    low = p["inci_text"].lower()
    for h in p["expected_hits"]:
        assert h in subs, h
        assert any(n.lower() in low for n in subs[h]["inci_names"]), (p["id"], h)
(ROOT / "data/demo_products.json").write_text(json.dumps({"products": P}, indent=1, ensure_ascii=False))
print("ok", len(P))
