"""Questionnaire advisor: from a few plain questions to two or three starting models from the library.

Library-only by design: it never invents a model. Each library model has a profile (what it assumes); the answers are compared
with the profiles by a transparent rules table, and every suggestion says what matched and what differs, so the researcher
knows what to edit. The suggestion is a starting point, never a verdict about the disease.
"""
from . import evidence as EV
from . import templates as T
from . import glossary as G

# ---------------------------------------------------------------- questions (id, text, options, glossary terms shown with it)
QUESTIONS = [
    dict(id="pathway", text="How does the infection mainly spread?", terms=["force_of_infection", "vector_host"],
         options=[("direct", "From person to person (contact, air, droplets)"),
                  ("vector", "Through a carrier species such as a mosquito (a vector)"),
                  ("environment", "From the environment: water, soil, spores or carcasses"),
                  ("both", "Both person to person and through the environment (for example water)")]),
    dict(id="latent", text="Is there a delay between catching the infection and being able to pass it on?", terms=["infected_compartment"],
         options=[("none", "No, or the delay is negligible"),
                  ("short", "Yes, one exposed (latent) period"),
                  ("staged", "Yes, and the delay is not exponential: it is better described in several stages")]),
    dict(id="immunity", text="What happens after recovery?", terms=["compartment"],
         options=[("lifelong", "Lasting immunity"),
                  ("temporary", "Immunity that fades, so people become susceptible again"),
                  ("partial", "Partial immunity: reinfection is possible but less likely"),
                  ("none", "No immunity: people are susceptible again at once")]),
    dict(id="vaccine", text="Do you need to include vaccination that is imperfect (it does not always protect)?", terms=["compartment"],
         options=[("no", "No"), ("yes", "Yes")]),
    dict(id="population", text="Over what time span do you want to study it?", terms=["open_closed", "demography"],
         options=[("closed", "One outbreak, short enough to ignore births and deaths"),
                  ("open", "Long term, so births and deaths matter")]),
    dict(id="features", text="Does your question involve any of these (choose any)?", multi=True, terms=["incidence", "bifurcation"],
         options=[("disease_death", "Deaths caused by the disease"),
                  ("saturation", "Transmission that levels off at high infection (crowding, behaviour change)"),
                  ("reinfection", "Reinfection of people who already had the disease"),
                  ("oscillation", "Repeated waves or cycles (periodic behaviour)"),
                  ("backward", "Whether control must push R0 well below 1 (backward bifurcation)"),
                  ("quarantine", "Isolation or quarantine of some infected people")]),
]
_Q = {q["id"]: q for q in QUESTIONS}
_VALUES = {q["id"]: {o[0] for o in q["options"]} for q in QUESTIONS}


def questions():
    """The questionnaire as served to the client (options as objects, glossary ids to show beside each question)."""
    return [dict(id=q["id"], text=q["text"], multi=bool(q.get("multi")), terms=q["terms"],
                 options=[dict(value=v, label=l) for v, l in q["options"]]) for q in QUESTIONS]


# ---------------------------------------------------------------- what each library model assumes
def _p(pathway, latent, immunity, population, vaccine=False, features=(), source=""):
    return dict(pathway=set(pathway), latent=latent, immunity=immunity, population=population, vaccine=vaccine,
                features=set(features), source=source)


_HZS = "Hethcote, Zhien & Shengbing (2002), Math. Biosci. 180:141-160"
PROFILES = dict(
    sir_closed=_p({"direct"}, "none", "lifelong", "closed", source="Kermack & McKendrick (1927)"),
    sir_demography=_p({"direct"}, "none", "lifelong", "open", source="Hethcote (2000), The mathematics of infectious diseases"),
    seir_demography=_p({"direct"}, "short", "lifelong", "open", source="Hethcote (2000), The mathematics of infectious diseases"),
    erlang_seir=_p({"direct"}, "staged", "lifelong", "open", source="Wearing, Rohani & Keeling (2005), PLoS Med 2:e174"),
    silal_slbi_treatment=_p({"direct"}, "staged", "none", "closed", source="Silal, Little, Barnes & White, Health Systems 5(3):178-191 (2016), Model 3"),
    silal_slbi_alternate=_p({"direct"}, "staged", "none", "closed", source="Silal, Little, Barnes & White, Health Systems 5(3):178-191 (2016), Model 6"),
    sis_vaccination=_p({"direct"}, "none", "none", "open", vaccine=True, features={"backward"},
                       source="Kribs-Zaleta & Velasco-Hernandez (2000); Arino et al. (2004)"),
    tb_feng_exogenous=_p({"direct"}, "staged", "partial", "open", features={"reinfection", "disease_death", "backward"},
                         source="Feng, Castillo-Chavez & Capurro, Theor. Popul. Biol. 57 (2000)"),
    tb_reinfection=_p({"direct"}, "staged", "partial", "open", features={"reinfection", "disease_death", "backward"},
                      source="Wangari & Stone, PLoS ONE 13(3):e0194256 (2018)"),
    sirs_diff_mortality=_p({"direct"}, "none", "temporary", "open", features={"disease_death"}, source="arXiv:1112.2662"),
    sirs_saturated_incidence=_p({"direct"}, "none", "temporary", "open", features={"saturation", "disease_death"},
                                source="Nonlinear Analysis paper, system (1)"),
    sirs_nonlinear_hopf=_p({"direct"}, "none", "temporary", "open", features={"saturation", "oscillation"},
                           source="Tang, Huang, Ruan & Zhang, SIAM J. Appl. Math. 69 (2008)"),
    cholera_tien_earn=_p({"direct", "environment"}, "none", "lifelong", "open", source="Tien & Earn (2010), Bull. Math. Biol. 72:1506-1533"),
    cholera_two_pathways=_p({"direct", "environment"}, "none", "lifelong", "open", source="Tien & Earn (2010); van den Driessche (2017)"),
    anthrax=_p({"environment"}, "none", "none", "open", features={"disease_death"}, source="van den Driessche (2017), Sec. 7"),
    ross_macdonald=_p({"vector"}, "none", "none", "open", source="Iiyambo (2017)"),
    malaria_sirs_tilahun=_p({"vector"}, "none", "temporary", "open", features={"disease_death", "backward"},
                            source="Tilahun, arXiv:1707.00924"),
    malaria_partial_immunity=_p({"vector"}, "none", "partial", "open", features={"backward"}, source="Partial-immunity malaria model, standard incidence"),
    malaria_partial_immunity_mass_action=_p({"vector"}, "none", "partial", "open", features={"backward"},
                                            source="Partial-immunity malaria model, mass action"),
    cholera_codeco=_p({"environment"}, "none", "lifelong", "open", source="Codeco (2001), BMC Infect. Dis. 1:1"),
    dengue_esteva_vargas=_p({"vector"}, "none", "lifelong", "open", source="Esteva & Vargas (1998), Math. Biosci. 150:131-151"),
    hiv_anderson=_p({"direct"}, "none", "none", "open", features={"disease_death"},
                    source="Anderson, Medley, May & Johnson (1986), IMA J. Math. Appl. Med. Biol. 3:229-263"),
    sepia_gatto=_p({"direct"}, "short", "lifelong", "closed", features={"disease_death", "quarantine"},
                   source="Gatto et al. (2020), PNAS 117:10484-10491 (one-community version)"),
    sidarthe=_p({"direct"}, "none", "lifelong", "closed", features={"disease_death"},
                source="Giordano et al. (2020), Nature Medicine 26:855-860"),
    ebola_legrand=_p({"direct"}, "short", "lifelong", "closed", features={"disease_death"},
                     source="Legrand, Grais, Boelle, Valleron & Flahault (2007), Epidemiol. Infect. 135:610-621"),
    malaria_chitnis=_p({"vector"}, "short", "temporary", "open", features={"disease_death", "backward"}, source="Chitnis (thesis, 2005)"),
    malaria_chitnis_2006=_p({"vector"}, "short", "temporary", "open", features={"disease_death", "backward"}, source="Chitnis, Cushing & Hyman (2006), SIAM J. Appl. Math. 67:24-45"),
    siqs_mass_action=_p({"direct"}, "none", "none", "open", features={"quarantine"}, source=_HZS),
    siqs_standard=_p({"direct"}, "none", "none", "open", features={"quarantine"}, source=_HZS),
    siqs_adjusted=_p({"direct"}, "none", "none", "open", features={"quarantine"}, source=_HZS),
    siqr_mass_action=_p({"direct"}, "none", "lifelong", "open", features={"quarantine"}, source=_HZS),
    siqr_standard=_p({"direct"}, "none", "lifelong", "open", features={"quarantine"}, source=_HZS),
    siqr_adjusted=_p({"direct"}, "none", "lifelong", "open", features={"quarantine", "oscillation"}, source=_HZS),
)

_PATHWAY_WORDS = {"direct": "person-to-person spread", "vector": "spread through a vector", "environment": "spread through the environment"}
_ANSWER_PATHWAY = {"direct": {"direct"}, "vector": {"vector"}, "environment": {"environment"}, "both": {"direct", "environment"}}
_FEATURE_WORDS = {"disease_death": "deaths caused by the disease", "saturation": "transmission that levels off",
                  "reinfection": "reinfection", "oscillation": "repeated waves", "backward": "backward bifurcation",
                  "quarantine": "isolation or quarantine of infected people"}
_FEATURE_TERMS = {"saturation": ("incidence",), "oscillation": ("hopf",), "backward": ("backward_bifurcation",)}
_IMMUNITY_WORDS = {"lifelong": "lasting immunity", "temporary": "immunity that fades", "partial": "partial immunity", "none": "no immunity"}
_LATENT_WORDS = {"none": "no delay before infectiousness", "short": "one latent period", "staged": "a latent period in several stages"}


def check_answers(answers):
    """Validate the answers (ValueError with a readable message). Returns a clean dict; a missing or 'skip' answer is simply not used."""
    if not isinstance(answers, dict):
        raise ValueError("The answers must be an object of question -> answer.")
    clean = {}
    for k, v in answers.items():
        if k not in _Q:
            raise ValueError(f"Unknown question '{str(k)[:40]}'.")
        if v in (None, "", "skip", []):
            continue
        if _Q[k].get("multi"):
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v) or not set(v) <= _VALUES[k]:
                raise ValueError(f"Question '{k}' needs a list of listed options.")
            clean[k] = sorted(set(v))
        else:
            if not isinstance(v, str) or v not in _VALUES[k]:
                raise ValueError(f"Question '{k}' needs one of its listed options.")
            clean[k] = v
    return clean


def _score(profile, a):
    """Rules table. Returns (points, asked, matched, matches, differences, terms)."""
    pts, asked, matched, matches, diffs, terms = 0, 0, 0, [], [], []
    def hit(points, text, *t):
        nonlocal pts, matched
        pts += points; matched += 1; matches.append(text); terms.extend(t)
    def miss(points, text, *t):
        nonlocal pts
        pts += points; diffs.append(text); terms.extend(t)

    if "pathway" in a:
        asked += 1
        want, have = _ANSWER_PATHWAY[a["pathway"]], profile["pathway"]
        if want == have:
            hit(4, f"It models {_PATHWAY_WORDS[next(iter(have))] if len(have) == 1 else 'both person-to-person and environmental spread'}, as you described.", "vector_host" if "vector" in have else "force_of_infection")
        elif want & have:
            miss(1, "It also includes a second route of spread that you did not mention; remove it by setting its rate to zero or deleting that flow.", "force_of_infection")
        else:
            miss(-6, f"It models {' and '.join(sorted(_PATHWAY_WORDS[x] for x in have))}, not what you described.", "vector_host")
    if "latent" in a:
        asked += 1
        if a["latent"] == profile["latent"]:
            hit(3, f"It has {_LATENT_WORDS[a['latent']]}, as you described.", "infected_compartment")
        else:
            near = {a["latent"], profile["latent"]} == {"short", "staged"}
            miss(-1 if near else -2, f"It has {_LATENT_WORDS[profile['latent']]}; you described {_LATENT_WORDS[a['latent']]}. You can add or remove exposed compartments on the canvas.", "infected_compartment")
    if "immunity" in a:
        asked += 1
        if a["immunity"] == profile["immunity"]:
            hit(3, f"It assumes {_IMMUNITY_WORDS[a['immunity']]} after recovery, as you described.", "compartment")
        else:
            miss(-2, f"It assumes {_IMMUNITY_WORDS[profile['immunity']]}; you described {_IMMUNITY_WORDS[a['immunity']]}.", "compartment")
    if "vaccine" in a:
        if a["vaccine"] == "yes":
            asked += 1
            if profile["vaccine"]:
                hit(4, "It includes imperfect vaccination.")
            else:
                miss(-1, "It has no vaccination; you would add a vaccinated compartment yourself.")
        elif profile["vaccine"]:
            miss(-2, "It includes vaccination, which you did not ask for; set the vaccination rate to zero to remove its effect.")
    if "population" in a:
        asked += 1
        if a["population"] == profile["population"]:
            hit(2, "It treats births and deaths as you described." if a["population"] == "open" else "It ignores births and deaths, as you described.", "open_closed")
        else:
            miss(-2, "It includes births and deaths; you wanted a single outbreak." if a["population"] == "closed" else "It ignores births and deaths; you wanted a long-term view.", "demography")
    for f in a.get("features", []):
        asked += 1
        if f in profile["features"]:
            hit(2, f"It includes {_FEATURE_WORDS[f]}, which your question involves.", *_FEATURE_TERMS.get(f, ()))
        else:
            miss(-1, f"It does not include {_FEATURE_WORDS[f]}.")
    if "quarantine" in profile["features"] and "quarantine" not in a.get("features", []):
        miss(-1, "It includes quarantine of infected people, which you did not ask for; set the quarantine rate delta to zero to remove its effect.")
    seen, uniq = set(), []
    for t in terms:
        if t not in seen and t in G.BY_ID:
            seen.add(t); uniq.append(t)
    return pts, asked, matched, matches, diffs, uniq


def recommend(answers, limit=3):
    """Rank the library models for the answers. Returns dict(asked, suggestions=[...], note)."""
    a = check_answers(answers)
    out = []
    for name, prof in PROFILES.items():
        pts, asked, matched, matches, diffs, terms = _score(prof, a)
        if asked and pts > 0:
            m = T.TEMPLATES[name]()
            out.append(dict(name=name, title=m.name, compartments=list(m.compartments), points=pts, asked=asked, matched=matched,
                            matches=matches, differences=diffs, terms=terms, source=prof["source"],
                            evidence=EV.record(name)))
    out.sort(key=lambda r: (-r["points"], r["evidence"]["evidence"] == "thesis", len(r["compartments"]), r["name"]))     # on equal scores a thesis version ranks after the journal paper
    from . import categories as C
    for r in out:
        r["category_title"] = C.info(r["name"])["category_title"]
        del r["points"]                                 # the ranking is the output; the raw score is not meaningful to a researcher
    note = ("Answer at least one question to see suggestions." if not a else
            "No library model fits these answers. Start from the simplest SIR template and edit it on the canvas." if not out else
            "These are starting points from the library, not a judgement about your disease. Check every assumption against your own knowledge and sources.")
    return dict(asked=len(a), suggestions=out[:limit], note=note)
