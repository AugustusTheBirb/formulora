"""Curated (hand-checked) history cases. Quotes are verbatim from the cited source.
Dates for omnibus_adopted / omnibus_published are filled from the parsed EUR-Lex act (from_act).
"""


def eurlex(celex):
    return f"https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:{celex}"


def case(name, cas, outcome, celex, act, stages, sources, **kw):
    c = {"name": name, "cas": cas, "outcome": outcome, "act": act, "stages": stages,
         "sources": [{"url": u if u.startswith("http") else eurlex(u), "quote": q} for u, q in sources],
         "from_act": {"omnibus_adopted": (celex, "adopted"), "omnibus_published": (celex, "published")} if celex else {}}
    c.update(kw)
    return c


# ---------------------------------------------------------------- WTO notification sources
WTO = {
    "32024R0996": ("2023-06-08", "https://coslaw.eu/which-ingredients-will-be-restricted-in-the-european-union-by-the-end-of-2023",
                   "On June 8, 2023, the European Commission notified the World Trade Organisation (WTO) of a draft regulation changing the regulatory status of certain"),
    "32022R1176": ("2021-10-13", "https://coslaw.eu/new-restrictions-for-the-uv-filters",
                   "On October 13, 2021, the European Commission submitted to the World Trade Organization (WTO) a draft"),
    "32024R0858": ("2022-02-11", "https://coslaw.eu/12-nano-ingredients-to-be-banned-in-2022",
                   "On February 11, 2022, the European Commission notified the World Trade Organisation (WTO) of the future ban of 12 nano-ingredients."),
    "32026R0909": ("2025-07-16", "https://coslaw.eu/the-european-commission-is-restricting-the-use-of-new-cosmetic-ingredients-omnibus-act-2",
                   "On 16 July 2025, the European Commission notified the World Trade Organization (WTO) of a draft amendment to the EU Cosmetics Regulation"),
    "32022R2195": ("2022-04-12", "https://en.mnscentar.com/blog/restrictions-for-uv-filters-bht-acid-yellow",
                   "the European Commission notified the World Trade Organization (WTO) on 12 April 2022 of a draft Regu"),
    "OMNIBUS_IX": ("2026-07-08", "https://technical-barriers-trade.ec.europa.eu/en/notification/39957",
                   "G/TBT/N/EU/1219 Date of arrival: 2026 July 08 - Final date for comments: 2026 September 06"),
}


def wto(celex):
    d, u, q = WTO[celex]
    return d, (u, q)


SCCS_CASES = []

# ---- Regulation (EU) 2024/996 (Vitamin A, arbutins, potential EDs)
A = "32024R0996"
ACT = "Commission Regulation (EU) 2024/996"
w, ws = wto(A)
FN2 = "From 1 February 2025 cosmetic products containing that substance and not complying with the conditions shall not be placed on the Union market."
FN1 = "From 1 May 2025 products containing that substance shall not be placed on the Union market. From 1 May 2026 cosmetic products containing that substance shall not be made available on the Union market"
FN3 = "From 1 November 2025 cosmetic products containing that substance and not complying with the conditions shall not be placed on the Union market."
FN4 = "Cosmetic products containing that substance that do not comply with the conditions may, provided that they comply with the conditions applicable on 23 April 2024, be placed on the Union market until 31 December 2024"
SCCS_CASES += [
    case("Vitamin A (Retinol, Retinyl Acetate, Retinyl Palmitate)", ["68-26-8", "127-47-9", "79-81-2"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2022-10-25", "wto_notified": w, "ban_applies": "2025-11-01"},
         [(A, "On 24-25 October 2022, the SCCS adopted a revised scientific opinion on vitamin A (3) concluding that vitamin A is safe in cosmetic products up to concentrations of 0,05 % Retinol Equivalent (RE) in body lotion and 0,3 %"), (A, FN3), ws],
         substance_id="retinol", notes="SCCS earlier opinion 6 October 2016; ban_applies = placing-on-market deadline (footnote *3; mapping footnote->entry from annex layout)."),
    case("Alpha-Arbutin", ["84380-01-8"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2023-01-31", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "On 31 January 2023, the SCCS adopted an opinion on the safety of Alpha-Arbutin and Arbutin in cosmetic products (6) confirming its previous conclusion"), (A, FN2), ws],
         substance_id="alpha-arbutin"),
    case("Arbutin", ["497-76-7"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2023-01-31", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "On 31 January 2023, the SCCS adopted an opinion on the safety of Alpha-Arbutin and Arbutin in cosmetic products (6) confirming its previous conclusion"), (A, FN2), ws],
         substance_id="arbutin"),
    case("4-Methylbenzylidene Camphor", ["36861-47-9"], "annex_ii_ban", A, ACT,
         {"sccs_final": "2022-04-29", "wto_notified": w, "ban_applies": "2025-05-01"},
         [(A, "In its opinion of 29 April 2022 (7), the SCCS could not conclude on the safety of 4-Methylbenzylidene Camphor because the information provided was insufficient to fully evaluate potential genotoxicity"), (A, FN1), ws],
         substance_id="4-methylbenzylidene-camphor"),
    case("Genistein", ["446-72-0"], "annex_iii_restriction", A, ACT,
         {"sccs_preliminary": "2022-01-12", "sccs_final": "2022-09-16", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "Scientific opinion on genistein and daidzein, preliminary version of 12 January 2022, final version of 16 September 2022, corrigendum of 11 October 2022, SCCS/1641/22."), (A, FN2), ws],
         substance_id="genistein"),
    case("Daidzein", ["486-66-8"], "annex_iii_restriction", A, ACT,
         {"sccs_preliminary": "2022-01-12", "sccs_final": "2022-09-16", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "Scientific opinion on genistein and daidzein, preliminary version of 12 January 2022, final version of 16 September 2022, corrigendum of 11 October 2022, SCCS/1641/22."), (A, FN2), ws],
         substance_id="daidzein"),
    case("Kojic Acid", ["501-30-4"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2022-03-16", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "opinion of 15-16 March 2022 (9) that Kojic Acid is safe when used as a skin lightening agent in cosmetic products up to a maximum concentration of 1 %"), (A, FN2), ws],
         substance_id="kojic-acid"),
    case("Triclosan", ["3380-34-5"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2022-10-25", "wto_notified": w, "ban_applies": "2025-01-01"},
         [(A, "The SCCS concluded in a scientific advice on Triclosan adopted on 24-25 October 2022 (10) that use of Triclosan as a preservative in dermally applied cosmetic products is safe up to a maximum concentration of 0,3 %"), (A, FN4), ws],
         substance_id="triclosan", imputed=["ban_applies"], notes="ban_applies = day after 'placed on the Union market until 31 December 2024'."),
    case("Triclocarban", ["101-20-2"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2022-10-25", "wto_notified": w, "ban_applies": "2025-01-01"},
         [(A, "The SCCS concluded in a scientific advice on Triclocarban adopted on 24-25 October 2022 (11) that the use of Triclocarban as a preservative up to a maximum concentration of 0,2 % is safe in dermally applied cosmetic products"), (A, FN4), ws],
         substance_id="triclocarban", imputed=["ban_applies"], notes="ban_applies = day after 'placed on the Union market until 31 December 2024'."),
]

# ---- Regulation (EU) 2022/1176 (BP-3, Octocrylene)
A = "32022R1176"; ACT = "Commission Regulation (EU) 2022/1176"; w, ws = wto(A)
FN = "27 July 2022 may be placed on the Union market until 28 January 2023 and be made available on"
SCCS_CASES += [
    case("Benzophenone-3 (Oxybenzone)", ["131-57-7"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2021-03-31", "wto_notified": w, "ban_applies": "2023-01-28"},
         [(A, "opinion of 30-31 March 2021 (2) that Benzophenone-3 is not safe for the consumer when used as a UV filter up to the current maximum concentration of 6 % in sunscreen products"), (A, FN), ws],
         substance_id="benzophenone-3", notes="Restriction in Annex VI (UV filter); also 2017/238 earlier restriction. SCCS 'not safe' at current use level -> tightened limit, not ban."),
    case("Octocrylene", ["6197-30-4"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2021-03-31", "wto_notified": w, "ban_applies": "2023-01-28"},
         [(A, "opinion of 30-31 March 2021 (3) that Octocrylene is safe as a UV-filter at concentrations up to 10 % in cosmetic products when used individually"), (A, FN), ws],
         substance_id="octocrylene"),
]

# ---- Regulation (EU) 2022/2195 (BHT, Acid Yellow 3, Homosalate)
A = "32022R2195"; ACT = "Commission Regulation (EU) 2022/2195"; w, ws = wto(A)
SCCS_CASES += [
    case("Homosalate", ["118-56-9"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2021-06-25", "wto_notified": w, "ban_applies": "2025-01-01"},
         [(A, "opinion of 24-25 June 2021 ( 4 ) that Homosalate is not safe when used as a UV-filter in cosmetic products at concentrations of up to 10 %"),
          (A, "From 1 January 2025 cosmetic products containing that substance and not complying with the conditions shall not be placed on the Union market."), ws],
         substance_id="homosalate"),
    case("Butylated Hydroxytoluene", ["128-37-0"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2021-12-02", "wto_notified": w, "ban_applies": "2023-07-01"},
         [(A, "opinion of 2 December 2021 ( 2 ) that Butylated Hydroxytoluene is safe as an ingredient up to a maximum concentration of 0,001 % in mouthwash, 0,1 % in toothpaste and 0,8 % in other leave-on and rinse-off products"),
          (A, "From 1 July 2023 cosmetic products containing that substance and not complying with the restrictions shall not be placed on the Union market."), ws],
         substance_id="bht"),
    case("Acid Yellow 3", ["8004-92-0"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2021-07-23", "wto_notified": w, "ban_applies": "2023-07-01"},
         [(A, "opinion of 23 July 2021 ( 3 ) that Acid Yellow 3 is safe when used in such products at on-head concentrations of up to 0,5 %"),
          (A, "From 1 July 2023 non-oxidative hair dye products containing that substance and not complying with the restrictions shall not be placed on the Union market."), ws],
         substance_id="acid-yellow-3"),
]

# ---- Regulation (EU) 2024/858 (nanomaterials)
A = "32024R0858"; ACT = "Commission Regulation (EU) 2024/858"; w, ws = wto(A)
FNB = "From 1 February 2025 cosmetic products containing that substance shall not be placed on the Union market."
SCCS_CASES += [
    case("Styrene/Acrylates copolymer (nano)", [], "annex_ii_ban", A, ACT,
         {"sccs_final": "2021-01-08", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "On 8 January 2021 the SCCS adopted a Scientific advice on the safety of nanomaterials in cosmetics (2)"), (A, FNB), ws],
         substance_id="styrene-acrylates-copolymer-nano", annex_entry="Annex II entry 1725"),
    case("Copper (nano), Colloidal Copper (nano)", ["7440-50-8"], "annex_ii_ban", A, ACT,
         {"sccs_final": "2021-03-05", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "On 5 March 2021, the SCCS adopted an Opinion on Copper (nano) and Colloidal Copper (nano) (3) (CAS No 7440-50-8), concluding that it is not possible to carry out a safety assessment"), (A, FNB), ws],
         substance_id="copper-nano", annex_entry="Annex II entry 1726"),
    case("Gold (nano), Colloidal Gold (nano)", ["7440-57-5"], "annex_ii_ban", A, ACT,
         {"sccs_final": "2021-06-25", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "On 25 June 2021, the SCCS adopted an Opinion (4) on Gold (nano), Colloidal Gold (nano) (CAS No 7440-57-5)"), (A, FNB), ws],
         substance_id="gold-nano", annex_entry="Annex II entry 1728"),
    case("Hydroxyapatite (nano)", ["1306-06-5"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2023-03-22", "wto_notified": w, "ban_applies": "2025-02-01"},
         [(A, "On 22 March 2023, the SCCS adopted an Opinion on Hydroxyapatite (nano) (6) (CAS No 1306-06-5/12167-74-7)"),
          (A, "From 1 February 2025 cosmetic products containing that substance and not complying with the restrictions shall not be placed on the Union market."), ws],
         substance_id="hydroxyapatite-nano", annex_entry="Annex III entry 372",
         notes="WTO date is the original notification (G/TBT/N/EU/872); revised notification 23 May 2023 added hydroxyapatite restriction."),
]

# ---- Regulation (EU) 2026/909 ('Omnibus 2 on ingredients')
A = "32026R0909"; ACT = "Commission Regulation (EU) 2026/909 (ingredient Omnibus 2)"; w, ws = wto(A)
FN = "From 1 January 2027 cosmetic products containing Triphenyl Phosphate and not complying with the restrictions shall not be placed on the Union market."
GEN = (A, "From 1 January 2027 cosmetic products containing that substance and not complying with the restrictions shall not be placed on the Union market.")
SCCS_CASES += [
    case("Triphenyl Phosphate", ["115-86-6"], "annex_ii_ban", A, ACT,
         {"sccs_final": "2024-07-25", "wto_notified": w, "ban_applies": "2027-01-01"},
         [(A, "In its opinion of 25 July 2024 (3), the SCCS could not conclude on the safety of Triphenyl Phosphate because the information provided by industry was insufficient to fully evaluate it and exclude potential genotoxicity"), (A, FN), ws],
         substance_id="triphenyl-phosphate", annex_entry="Annex II entry 1767 (after corrigendum)"),
    case("Citral", ["5392-40-5"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2024-07-29", "wto_notified": w, "ban_applies": "2027-01-01"},
         [(A, "On 29 July 2024, the SCCS adopted an opinion (11), concluding that Citral can be considered safe in relation to the induction of sensitisation at the concentrations proposed by the industry"), GEN, ws],
         substance_id="citral"),
    case("Benzyl Salicylate", ["118-58-1"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2023-10-26", "wto_notified": w, "ban_applies": "2027-01-01"},
         [(A, "opinion of 26 October 2023 (2) that Benzyl Salicylate is safe for use in cosmetic products up to the maximum concentrations provided in the submissions by industry"), GEN, ws],
         substance_id="benzyl-salicylate", notes="Benzyl salicylate also had a RAC opinion (15 March 2019, ATP 17) but was not classified CMR in the end."),
    case("Water-soluble zinc salts (oral care)", ["557-34-6", "7646-85-7", "4468-02-4", "546-46-3", "7733-02-0"], "annex_iii_restriction", A, ACT,
         {"sccs_preliminary": "2023-07-03", "sccs_final": "2023-10-26", "wto_notified": w, "ban_applies": "2027-01-01"},
         [(A, "Opinion on water soluble zinc salts used in oral hygiene products – Submission II, preliminary version of 3 July 2023, final version of 26 October 2023, SCCS/1657/23."), GEN, ws],
         substance_id="zinc-salts-water-soluble"),
    case("Aluminium and aluminium-containing ingredients", ["7429-90-5"], "annex_iii_restriction", A, ACT,
         {"sccs_preliminary": "2023-12-14", "sccs_final": "2024-03-27", "wto_notified": w, "ban_applies": "2027-01-01"},
         [(A, "Opinion on the safety of aluminium in cosmetic products – Submission IV, preliminary version of 14 December 2023, final version of 27 March 2024, SCCS/1662/23."), GEN, ws],
         substance_id="aluminium"),
    case("Acetylated Vetiver Oil", ["84082-84-8"], "annex_iii_restriction", A, ACT,
         {"sccs_final": "2024-10-25", "wto_notified": w, "ban_applies": "2027-01-01"},
         [(A, "opinion of 25 October 2024 (10), the SCCS concluded that acetylated vetiver oil can also be considered safe when used in sprayable products that may lead to inhalation exposure"), GEN, ws],
         substance_id="acetylated-vetiver-oil", notes="First SCCS opinion 20-21 June 2019."),
]

# ---- older SCCS-route acts
SCCS_CASES += [
    case("Methyl-N-methylanthranilate", ["85-91-6"], "annex_iii_restriction", "32022R0135", "Commission Regulation (EU) 2022/135",
         {"sccs_final": "2011-12-14", "ban_applies": "2022-08-21"},
         [("32022R0135", "Scientific Committee on Consumer Safety, Opinion on methyl-N-methylanthranilate, 13-14 December 2011"),
          ("32022R0135", "From 21 August 2022 cosmetic products containing that substance and not complying with the restrictions shall not be placed on the Union market.")],
         substance_id="methyl-n-methylanthranilate"),
    case("Dihydroxyacetone", ["96-26-4"], "annex_iii_restriction", "32021R1099", "Commission Regulation (EU) 2021/1099",
         {"sccs_final": "2020-03-04", "ban_applies": "2022-01-26"},
         [("32021R1099", "Scientific Committee on Consumer Safety), Opinion on Dihydroxyacetone – DHA, 3-4 March 2020, SCCS/1612/19."),
          ("32021R1099", "From 26 January 2022 hair dye and self-tanning products containing that substance and not complying")],
         substance_id="dihydroxyacetone"),
    case("2-Chloro-p-Phenylenediamine (eyebrow/eyelash dyes)", ["615-66-7"], "annex_ii_ban", "32019R0681", "Commission Regulation (EU) 2019/681",
         {"sccs_final": "2013-09-19", "ban_applies": "2019-11-22"},
         [("32019R0681", "opinion of 19 September 2013 (2) ('the SCCS opinion') that no sufficient margin of safety could be deduced for the use of 2-Chloro-p-Phenylenediamine in oxidative hair dye formulations for eyebrows and eyelashes"),
          ("32019R0681", "From 22 November 2019 hair dye products, including eyebrow dye products, and eyelash dye products con")],
         substance_id="2-chloro-p-phenylenediamine"),
    case("Hydroxyisohexyl 3-Cyclohexene Carboxaldehyde (HICC)", ["31906-04-4", "51414-25-6"], "annex_ii_ban", "32017R1410", "Commission Regulation (EU) 2017/1410",
         {"sccs_final": "2012-06-27", "ban_applies": "2019-08-23"},
         [("32017R1410", "opinion of 26–27 June 2012 (2) that 3- and 4-(4-Hydroxy-4-methylpentyl) cyclohex-3-ene-1-carbaldehyde (HICC), with the INCI name of Hydroxyisohexyl 3-Cyclohexene Carboxaldehyde, 2,6-Dihydroxy-4-methyl-benzaldehyde (atranol) an"),
          ("32017R1410", "From 23 August 2019 cosmetic products containing that substance shall not be placed on the Union ma")],
         substance_id="hicc-lyral"),
    case("Atranol", ["526-37-4"], "annex_ii_ban", "32017R1410", "Commission Regulation (EU) 2017/1410",
         {"sccs_final": "2012-06-27", "ban_applies": "2019-08-23"},
         [("32017R1410", "opinion of 26-27 June 2012 that atranol and chloroatranol are natural components of oak tree moss (Evernia prunastri) and treemoss (Evernia furfuracea) extracts"),
          ("32017R1410", "From 23 August 2019 cosmetic products containing one or more of the substances prohibited by this R")],
         substance_id="atranol"),
    case("Chloroatranol", ["57074-21-2"], "annex_ii_ban", "32017R1410", "Commission Regulation (EU) 2017/1410",
         {"sccs_final": "2012-06-27", "ban_applies": "2019-08-23"},
         [("32017R1410", "opinion of 26-27 June 2012 that atranol and chloroatranol are natural components of oak tree moss (Evernia prunastri) and treemoss (Evernia furfuracea) extracts"),
          ("32017R1410", "From 23 August 2019 cosmetic products containing one or more of the substances prohibited by this R")],
         substance_id="chloroatranol"),
    case("o-Phenylphenol (preservative limits)", ["90-43-7"], "annex_iii_restriction", "32018R1847", "Commission Regulation (EU) 2018/1847",
         {"sccs_final": "2015-12-15", "ban_applies": "2019-06-17"},
         [("32018R1847", "Opinion on o-Phenylphenol, Sodium o-phenylphenate and Potassium o-phenylphenate, 25 June 2015, SCCS/1555/15, revision of 15 December 2015"),
          ("32018R1847", "From 17 June 2019 cosmetic products containing Biphenyl-2-ol and not complying with the condition")],
         substance_id="o-phenylphenol-2018", notes="Separate 2026 CMR exemption event exists for o-Phenylphenol."),
    case("HEMA / di-HEMA-TMHDC (nail systems)", ["868-77-9"], "annex_iii_restriction", "32020R1682", "Commission Regulation (EU) 2020/1682",
         {"sccs_final": "2018-06-22", "ban_applies": "2021-06-03"},
         [("32020R1682", "opinion of 21-22 June 2018 (2) that 'HEMA and di-HEMA-TMHDC, when applied appropriately to the nail plate (…) as part of an artificial nail modelling system, are not likely to pose a risk of sensitisation"),
          ("32020R1682", "From 3 June 2021 products containing that substance and not complying with those conditions shal")],
         substance_id="hema"),
]

# ---- Omnibus IX SCCS-driven bans (draft notified to WTO, not yet adopted)
w, ws = wto("OMNIBUS_IX")
OIX = ("https://criticalcatalyst.com/european-union-will-ban-and-restrict-new-substances-in-cosmetics-omnibus-act-ix",
       "On 8 July 2026, the European Commission notified the World Trade Organization (WTO) about the draft Omnibus Act IX, proposing amendments to Annexes II, III, and V of the EU Cosmetics Regulation.")
for nm, cas, sid in [("Benzophenone-1 (2,4-dihydroxybenzophenone)", ["131-56-6"], "benzophenone-1"),
                     ("Benzophenone-2 (2,2',4,4'-tetrahydroxybenzophenone)", ["131-55-5"], "benzophenone-2"),
                     ("Basic Brown 16", ["26381-41-9"], "basic-brown-16"),
                     ("Basic Blue 99", ["68123-13-7"], "basic-blue-99"),
                     ("Prostaglandins and their analogues", [], "prostaglandin-analogues")]:
    SCCS_CASES.append(case(nm, cas, "annex_ii_ban", None, "Draft Commission Regulation G/TBT/N/EU/1219 (Omnibus IX / ingredient Omnibus 3)",
                           {"wto_notified": w}, [ws, OIX], substance_id=sid, status="pending_adoption",
                           notes="Draft; ban applies 12 months after entry into force (placing) - date unknown until adoption."))

# ---------------------------------------------------------------- CMR cases needing curation
CMR_EXTRA = [
    case("Salicylic acid", ["69-72-7"], "exemption", "32019R1966", "Commission Regulation (EU) 2019/1966 (CMR Omnibus II)",
         {"sccs_final": "2018-12-21", "ban_applies": "2020-05-01", "clp_atp_applies": "2020-05-01"},
         [("32019R1966", "With regard to the substance 2-hydroxy-benzoic acid, with the International Nomenclature of Cosmetic Ingredients (INCI) name Salicylic acid, which has been classified as a CMR substance of category 2, a request for the application of the second sentence of Article 15(1)"),
          ("32019R1966", "On 21 December 2018, the SCCS issued a scientific opinion on Salicylic acid"),
          ("32019R1966", "This Regulation covers the substances classified as CMR substances by Commission Regulation (EU) 2018/1480 (5), which will apply from 1 May 2020.")],
         substance_id="salicylic-acid", atp="Commission Regulation (EU) 2018/1480 (ATP 13)", atp_celex="32018R1480",
         notes="Repr. 2; exemption granted (kept in Annex III/V with restrictions)."),
    case("Titanium dioxide (powder, respirable)", ["13463-67-7"], "exemption", "32021R0850", "Commission Regulation (EU) 2021/850 (CMR Omnibus III)",
         {"rac_opinion": "2017-09-14", "sccs_final": "2020-10-06", "wto_notified": "2020-11-12", "ban_applies": "2021-10-01", "clp_atp_applies": "2021-10-01"},
         [("32020R0217", "In its scientific opinion of 14 September 2017 on the substance titanium dioxide, RAC proposed to classify that substance as carcinogen category 2 by inhalation"),
          ("32021R0850", "Following the classification of titanium dioxide as a CMR substance, a request for its use in cosmetic products by way of exception pursuant to the second sentence of Article 15(1) of Regulation (EC) No 1223/2009 was submitted on 28 January 2020."),
          ("32021R0850", "On 6 October 2020, the Scientific Committee on Consumer Safety (SCCS) adopted"),
          ("https://bps.dti.gov.ph/images/WTONewsletter/Newsletter__07-13_November_2020_Vol_06_Issue_45.pdf", "12/11/2020 G/TBT/N/EU/757 Cosmetics"),
          ("32021R0850", "By Commission Delegated Regulation (EU) 2020/217 (3), which is to apply from 1 October 2021, certain substances have been classified as CMR substances")],
         substance_id="titanium-dioxide", atp="Commission Delegated Regulation (EU) 2020/217 (ATP 14)", atp_celex="32020R0217",
         notes="Carc. 2 (inhalation); exemption: restricted in Annex III (not in spray applications)."),
    case("Methyl salicylate", ["119-36-8"], "exemption", "32022R1531", "Commission Regulation (EU) 2022/1531 (CMR Omnibus V)",
         {"sccs_final": "2021-10-27", "wto_notified": "2022-02-03", "ban_applies": "2022-12-17"},
         [("32022R1531", "a request for the application of Article 15(1), second sentence, of Regulation (EC) No 1223/2009 was submitted on 25 May 2021 concerning use of that substance as a fragrance ingredient in various cosmetic products."),
          ("32022R1531", "The SCCS concluded in its opinion of 26–27 October 2021 (4) that Methyl Salicylate can be considered safe as an ingredient in cosmetic products up to the maximum concentrations provided by the applicant."),
          ("http://coslaw.eu/omnibus-v-draft-notified-to-the-wto-upcoming-restrictions", "On February 3, 2022, the European Commission notified the World Trade Organization (WTO) of the Omnibus Act V draft."),
          ("32022R1531", "This Regulation covers substances classified as CMR substances of categories 1A, 1B or 2 by Commission Delegated Regulation (EU) 2021/849 (3), which will apply from 17 December 2022.")],
         substance_id="methyl-salicylate", atp="Commission Delegated Regulation (EU) 2021/849 (ATP 17)", atp_celex="32021R0849",
         rac_from_atp=("32021R0849", r"^methyl salicylate"), notes="Repr. 2; exemption -> Annex III entry."),
    case("Silver (powder; massive and nano banned)", ["7440-22-4"], "exemption", "32026R0078", "Commission Regulation (EU) 2026/78 (CMR Omnibus VIII)",
         {"sccs_preliminary": "2024-03-27", "sccs_final": "2024-06-20", "wto_notified": "2025-05-21", "ban_applies": "2026-05-01"},
         [("32026R0078", "SCCS (Scientific Committee on Consumer Safety), Opinion on the safety of Silver (CAS/EC No 7440-22-4/231-131-3) used in cosmetic products, preliminary version of 27 March 2024, final version of 20 June, SCCS/1665/24."),
          ("32026R0078", "In May 2023, a request for the application of Article 15(1), second sentence, of Regulation (EC) No 1223/2009 was submitted concerning only the use of micron-sized particulate silver in cosmetic products."),
          ("32026R0078", "It shall apply from 1 May 2026."),
          ("https://cirs-group.com/en/cosmetics/eu-proposes-cosmetics-regulation-amendment-15-cmr-substances-to-be-banned-and-annexes-iii-v-to-be-revised", "On May 21, 2025, the European Union notified the WTO (G/TBT/N/EU/1140) of its proposal to amend the EU Cosmetics Regulation (EC) No 1223/2009.")],
         substance_id="silver", atp="Commission Delegated Regulation (EU) 2024/2564 (ATP 22)", atp_celex="32024R2564",
         rac_from_atp=("32024R2564", r"^silver powder"), annex_entry="Annex III entry 379; Annex II entry 1727 (nano, massive)",
         notes="Repr. 2; micron-sized powder exempted (Annex III/IV), nano and massive forms banned (Annex II 1727)."),
    case("Hexyl Salicylate", ["6259-76-3"], "exemption", "32026R0078", "Commission Regulation (EU) 2026/78 (CMR Omnibus VIII)",
         {"sccs_preliminary": "2024-07-26", "sccs_final": "2024-10-25", "wto_notified": "2025-05-21", "ban_applies": "2026-05-01"},
         [("32026R0078", "Addendum to the Scientific Opinion on Hexyl Salicylate SCCS/1658/23 (CAS/EC No 6259-76-3/228-408-6) – children exposure 0-3 y.o., SCCS/1668/24, preliminary version of 26 July 2024, final version of 25 October 2024, corrigendum of 18 December 2024."),
          ("32026R0078", "In December 2022, a request for the application of Article 15(1), second sentence, of Regulation (EC) No 1223/2009 was submitted concerning the use of Hexyl Salicylate in cosmetic products."),
          ("32026R0078", "It shall apply from 1 May 2026.")],
         substance_id="hexyl-salicylate", atp="Commission Delegated Regulation (EU) 2024/2564 (ATP 22)", atp_celex="32024R2564",
         rac_from_atp=("32024R2564", r"^hexyl salicylate"), annex_entry="Annex III entry 380", notes="Repr. 2; exemption -> Annex III entry 380."),
    case("o-Phenylphenol (Biphenyl-2-ol)", ["90-43-7"], "exemption", "32026R0078", "Commission Regulation (EU) 2026/78 (CMR Omnibus VIII)",
         {"sccs_preliminary": "2024-07-31", "sccs_final": "2024-10-25", "wto_notified": "2025-05-21", "ban_applies": "2026-05-01"},
         [("32026R0078", "Opinion on the safety of 'Biphenyl-2-ol' and 'Sodium 2-biphenylolate' (CAS/EC No 90-43-7/201-993-5 and 132-27-4/205-055-6) used in cosmetic products, preliminary version of 31 July 2024, final version of 25 October 2024, SCCS/1669/24."),
          ("32026R0078", "In December 2023, a request for the application of Article 15(1), second sentence, of Regulation (EC) No 1223/2009 was submitted concerning the use of o-Phenylphenol as a preservative in cosmetic products."),
          ("32026R0078", "It shall apply from 1 May 2026.")],
         substance_id="o-phenylphenol", atp="Commission Delegated Regulation (EU) 2024/2564 (ATP 22)", atp_celex="32024R2564",
         rac_from_atp=("32024R2564", r"^biphenyl-2-ol"), annex_entry="Annex V entry 7", notes="Carc. 2; exemption -> stays in Annex V."),
]

# Omnibus IX CMR block (ATP 23 = Delegated Regulation (EU) 2025/1222): draft, WTO-notified 8 Jul 2026, bans from 1 Feb 2027.
OIX_CMR = [
    ("2-ethylhexanoic acid, monoester with propane-1,2-diol", ["85114-00-7"], r"^2-ethylhexanoic acid, monoester"),
    ("α,α'-propylenedinitrilodi-o-cresol", ["94-91-7"], r"propylenedinitrilodi"),
    ("Ozone", ["10028-15-6"], r"^ozone"),
    ("Dinitrogen oxide", ["10024-97-2"], r"^dinitrogen oxide"),
    ("9-octadecenoic acid (Z)-, sulfonated, potassium salts", ["68609-93-8", "67968-63-2"], r"^9-octadecenoic"),
    ("2,3-epoxypropyl isopropyl ether", ["4016-14-2"], r"^2,3-epoxypropyl isopropyl"),
    ("Tetrahydrofurfuryl methacrylate", ["2455-24-5"], r"^tetrahydrofurfuryl methacrylate"),
    ("Trimethyl phosphate", ["512-56-1"], r"^trimethyl phosphate"),
    ("Fluoroethylene", ["75-02-5"], r"^fluoroethylene"),
    ("2-bromo-3,3,3-trifluoroprop-1-ene", ["1514-82-5"], r"^2-bromo-3,3,3"),
    ("2-phenylpropene (α-methylstyrene)", ["98-83-9"], r"^2-phenylpropene"),
]
for nm, cas, pat in OIX_CMR:
    CMR_EXTRA.append(case(nm, cas, "annex_ii_ban", None, "Draft Commission Regulation G/TBT/N/EU/1219 (CMR Omnibus IX)",
                          {"wto_notified": w, "ban_applies": "2027-02-01"},
                          [ws, ("https://technical-barriers-trade.ec.europa.eu/en/notification/comment/eu%201219%20-%20eu%20reply%20to%20comments%20from%20china%2017-11-2026-en-b5d532baf9804f1014f4f97991f9d8f9.pdf",
                                "For the substances classified as CMR under Commission Delegated Regulation (EU) 2025/1222, the amendments to the Cosmetics Regulation are intended to apply from 1 February 2027")],
                          atp="Commission Delegated Regulation (EU) 2025/1222 (ATP 23)", atp_celex="32025R1222",
                          rac_from_atp=("32025R1222", pat), status="pending_adoption",
                          notes="Draft not yet adopted as of 2026-12-03; ban_applies is the planned date (= ATP 23 application date)."))

REACH_CASES = []

# SCCS conclusion class (from the act recitals quoted above):
#   unsafe = 'not safe' / 'no sufficient margin of safety' at current/proposed use
#   inconclusive = 'could not conclude' / 'not possible to carry out a safety assessment' (data gap)
#   safe_with_limits = safe up to stated concentrations/conditions
SCCS_CONCLUSION = {
    "retinol": "safe_with_limits", "alpha-arbutin": "safe_with_limits", "arbutin": "safe_with_limits",
    "4-methylbenzylidene-camphor": "inconclusive", "genistein": "safe_with_limits", "daidzein": "safe_with_limits",
    "kojic-acid": "safe_with_limits", "triclosan": "unsafe", "triclocarban": "unsafe",
    "benzophenone-3": "unsafe", "octocrylene": "safe_with_limits", "homosalate": "unsafe",
    "bht": "safe_with_limits", "acid-yellow-3": "safe_with_limits",
    "styrene-acrylates-copolymer-nano": "inconclusive", "copper-nano": "inconclusive", "gold-nano": "inconclusive",
    "hydroxyapatite-nano": "safe_with_limits", "triphenyl-phosphate": "inconclusive", "citral": "safe_with_limits",
    "benzyl-salicylate": "safe_with_limits", "zinc-salts-water-soluble": "safe_with_limits",
    "aluminium": "safe_with_limits", "acetylated-vetiver-oil": "safe_with_limits",
    "methyl-n-methylanthranilate": "safe_with_limits", "dihydroxyacetone": "safe_with_limits",
    "2-chloro-p-phenylenediamine": "unsafe", "hicc-lyral": "unsafe", "atranol": "unsafe", "chloroatranol": "unsafe",
    "o-phenylphenol-2018": "unsafe", "hema": "safe_with_limits",
    # CMR exemption requests (Art. 15) assessed by SCCS
    "salicylic-acid": "safe_with_limits", "titanium-dioxide": "safe_with_limits", "methyl-salicylate": "safe_with_limits",
    "silver": "safe_with_limits", "hexyl-salicylate": "safe_with_limits", "o-phenylphenol": "safe_with_limits",
}

# ---------------------------------------------------------------- REACH restrictions affecting cosmetics
# Contract stage mapping: rac_opinion = RAC opinion on the Annex XV dossier, omnibus_adopted/published = the
# Annex XVII amending regulation. Extra stage keys: annex_xv_request, annex_xv_submitted, seac_opinion.
R1, R2, R3 = "32018R0035", "32024R1328", "32023R2055"
REACH_CASES = [
    case("D4 and D5 in wash-off cosmetics", ["556-67-2", "541-02-6"], "reach_restriction", R1, "Commission Regulation (EU) 2018/35 (REACH Annex XVII entry 70)",
         {"rac_opinion": "2016-03-10", "seac_opinion": "2016-06-09", "ban_applies": "2020-02-01"},
         [(R1, "On 10 March 2016, the Agency's Risk Assessment Committee ('RAC') adopted its opinion"),
          (R1, "On 9 June 2016, the Agency's Socio-Economic Assessment Committee ('SEAC') adopted its opinion"),
          (R1, "Shall not be placed on the market in wash-off cosmetic products in a concentration equal to or greater than 0,1 % by weight of either substance, after 31 January 2020.")],
         substance_id="d4-d5-wash-off", notes="ban_applies = day after 'after 31 January 2020'. Annex XV dossier by UK (2015) not dated in act."),
    case("D4 and D5 in leave-on cosmetics", ["556-67-2", "541-02-6"], "reach_restriction", R2, "Commission Regulation (EU) 2024/1328 (REACH Annex XVII entry 70)",
         {"annex_xv_request": "2016-12-15", "annex_xv_submitted": "2019-03-20", "rac_opinion": "2019-11-28", "seac_opinion": "2020-03-12", "ban_applies": "2027-06-07"},
         [(R2, "on 15 December 2016, the Commission requested (3) the Agency to prepare a dossier pursuant to Article 69(1) of Regulation (EC) No 1907/2006 (the 'Annex XV dossier')"),
          (R2, "On 20 March 2019, the Agency submitted the Annex XV dossier (5)"),
          (R2, "On 28 November 2019, RAC adopted its opinion (6)"),
          (R2, "On 12 March 2020, the Agency's Socio-Economic Assessment Committee ('SEAC') adopted its opinion (7)"),
          (R2, "for all cosmetic products other than the ones mentioned in paragraph 3(a), paragraph 1 shall apply after 6 June 2027")],
         substance_id="d4-d5-leave-on", notes="ban_applies = day after 'after 6 June 2027'."),
    case("D6 (dodecamethylcyclohexasiloxane) in cosmetics", ["540-97-6"], "reach_restriction", R2, "Commission Regulation (EU) 2024/1328 (REACH Annex XVII entry 70)",
         {"annex_xv_request": "2018-02-05", "annex_xv_submitted": "2019-03-20", "rac_opinion": "2019-11-28", "seac_opinion": "2020-03-12", "ban_applies": "2026-06-07"},
         [(R2, "On 5 February 2018, the Commission requested (4) the Agency to include D6 in the Annex XV dossier."),
          (R2, "On 28 November 2019, RAC adopted its opinion (6)"),
          (R2, "in a concentration equal to or greater than 0,1 % by weight of the respective substance after 6 June 2026.")],
         substance_id="d6-cyclohexasiloxane", notes="Wash-off cosmetics from 7 June 2026; leave-on cosmetics after 6 June 2027."),
    case("Synthetic polymer microparticles in rinse-off cosmetics", [], "reach_restriction", R3, "Commission Regulation (EU) 2023/2055 (REACH Annex XVII entry 78, microplastics)",
         {"annex_xv_request": "2017-11-09", "annex_xv_submitted": "2019-01-29", "rac_opinion": "2020-06-03", "seac_opinion": "2020-12-10", "ban_applies": "2027-10-17"},
         [(R3, "On 9 November 2017, the Commission asked (9) the European Chemicals Agency ('the Agency'), pursuant to Article 69(1) of Regulation (EC) No 1907/2006, to prepare a dossier"),
          (R3, "On 29 January 2019, the Agency published the Annex XV dossier (10)"),
          (R3, "On 3 June 2020, the Agency's Committee for Risk Assessment (RAC) adopted an opinion (22)"),
          (R3, "On 10 December 2020, the Agency's Committee for Socioeconomic Analysis (SEAC) adopted an opinion"),
          (R3, "from 17 October 2027 for “rinse-off products” as defined in point (1)(a) of the Preamble to Annexes II to VI to Regulation (EC) No 1223/2009")],
         substance_id="microplastics-rinse-off"),
    case("Synthetic polymer microparticles in leave-on cosmetics", [], "reach_restriction", R3, "Commission Regulation (EU) 2023/2055 (REACH Annex XVII entry 78, microplastics)",
         {"annex_xv_request": "2017-11-09", "annex_xv_submitted": "2019-01-29", "rac_opinion": "2020-06-03", "seac_opinion": "2020-12-10", "ban_applies": "2029-10-17"},
         [(R3, "On 3 June 2020, the Agency's Committee for Risk Assessment (RAC) adopted an opinion (22)"),
          (R3, "from 17 October 2029 for leave-on products, as defined in point (1)(b) of the Preamble to Annexes II to VI to Regulation")],
         substance_id="microplastics-leave-on", notes="Lip products 17 October 2035; make-up/nail 2035; loose glitter 17 October 2023."),
]

# ---- 2014-2017 SCCS-route classics (parabens, triclosan, MI, 3-benzylidene camphor)
P1, P2 = "32014R0358", "32014R1004"
SCCS_CASES += [
    case("Isopropyl-, isobutyl-, phenyl-, benzyl-, pentylparaben", ["4191-73-5", "4247-02-3", "17696-62-7", "94-18-8", "6521-29-6"], "annex_ii_ban", None,
         "Commission Regulation (EU) No 358/2014",
         {"sccs_final": "2010-12-01", "omnibus_adopted": "2014-04-09", "omnibus_published": "2014-04-10", "ban_applies": "2014-10-30"},
         [(P1, "The SCCS adopted an opinion on parabens in December 2010 ( 5 ) , followed by a clarification of October 2011"),
          (P1, "the SCCS noted that limited or no information was submitted by industry for the safety evaluation of isopropylparaben, isobutylparaben, phenylparaben, benzylparaben and pentylparaben."),
          (P1, "REGULATION (EU) No 358/2014 of 9 April 2014"),
          (P1, "From 30 October 2014 only cosmetic products which comply with this Regulation shall be placed on the Union market")],
         substance_id="long-chain-parabens-banned", imputed=["sccs_final"], notes="SCCS date month-level (December 2010) -> day imputed as 01.",
         sccs_conclusion_override="inconclusive"),
    case("Triclosan (2014 restriction)", ["3380-34-5"], "annex_iii_restriction", None, "Commission Regulation (EU) No 358/2014",
         {"sccs_final": "2011-03-01", "omnibus_adopted": "2014-04-09", "omnibus_published": "2014-04-10", "ban_applies": "2014-10-30"},
         [(P1, "adopted an opinion on the safety of triclosan for human health in January 2009 ( 3 ) , followed by an addendum of March 2011 ( 4 ) ."),
          (P1, "From 30 October 2014 only cosmetic products which comply with this Regulation shall be placed on the Union market")],
         substance_id="triclosan-2014", imputed=["sccs_final"], notes="SCCS addendum month-level (March 2011)."),
    case("Propylparaben and Butylparaben", ["94-13-3", "94-26-8"], "annex_iii_restriction", None, "Commission Regulation (EU) No 1004/2014",
         {"sccs_final": "2013-05-01", "omnibus_adopted": "2014-09-18", "omnibus_published": "2014-09-26", "ban_applies": "2015-04-16"},
         [(P2, "The conclusions of 2010 and 2011 were confirmed by the SCCS in an additional opinion of May 2013 (6)"),
          (P2, "REGULATION (EU) No 1004/2014 of 18 September 2014"),
          (P2, "From 16 April 2015 only cosmetic products which comply with this Regulation shall be placed on the Union market")],
         substance_id="propylparaben-butylparaben", imputed=["sccs_final"], notes="SCCS date month-level (May 2013)."),
    case("Methylisothiazolinone (leave-on ban)", ["2682-20-4"], "annex_iii_restriction", "32016R1198", "Commission Regulation (EU) 2016/1198",
         {"sccs_final": "2013-12-12", "ban_applies": "2017-02-12"},
         [("32016R1198", "The Scientific Committee on Consumer Safety (SCCS) adopted an opinion on the safety of methylisothiazolinone (sensitisation only) on 12 December 2013 (2)."),
          ("32016R1198", "From 12 February 2017 only cosmetic products which comply with this Regulation shall be placed and made available on the Union market")],
         substance_id="methylisothiazolinone-leave-on", notes="Removed from Annex V for leave-on products (de facto ban in leave-on)."),
    case("Methylisothiazolinone (rinse-off limit 0.0015%)", ["2682-20-4"], "annex_iii_restriction", "32017R1224", "Commission Regulation (EU) 2017/1224",
         {"sccs_final": "2015-12-15", "ban_applies": "2018-01-27"},
         [("32017R1224", "The Scientific Committee on Consumer Safety (SCCS) adopted an opinion on the safety of Methylisothiazolinone on 15 December 2015 (2)."),
          ("32017R1224", "From 27 January 2018 only cosmetic products which comply with this Regulation shall be placed on the Union market")],
         substance_id="methylisothiazolinone-rinse-off"),
    case("3-Benzylidene Camphor", ["15087-24-8"], "annex_ii_ban", "32015R1298", "Commission Regulation (EU) 2015/1298",
         {"sccs_final": "2013-06-18", "ban_applies": "2016-02-18"},
         [("32015R1298", "concluded in its opinion of 18 June 2013 that, due to a margin of safety below 100, the use of 3-Benzylidene Camphor as a UV filter in cosmetic products in a concentration up to 2,0 % is considered unsafe."),
          ("32015R1298", "From 18 February 2016 only cosmetic products which comply with this Regulation shall be placed and made available on the Union market")],
         substance_id="3-benzylidene-camphor"),
]
SCCS_CONCLUSION.update({"long-chain-parabens-banned": "inconclusive", "triclosan-2014": "unsafe",
                        "propylparaben-butylparaben": "safe_with_limits", "methylisothiazolinone-leave-on": "unsafe",
                        "methylisothiazolinone-rinse-off": "safe_with_limits", "3-benzylidene-camphor": "unsafe"})
