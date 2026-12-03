"""Grouping of the library models.

One primary category per model, by disease structure (the compartment pattern); the order below is the order shown in the library menu.
Variants and extensions are nested under the original model (``family_of``). Transmission route and added mechanisms are tags (filters),
taken from the advisor profiles, so they are stated once. Disease or application is only a search label (the model title)."""
from . import templates as T
from . import advisor as AD

CATEGORIES = [
    ("sis", "SIS family (no lasting immunity)"),
    ("sir", "SIR and SIRS (one infectious stage)"),
    ("seir", "With a latent period (SEIR family)"),
    ("quarantine", "With isolation or quarantine (SIQR family)"),
    ("environment", "Environmental transmission (bacteria or water pool)"),
    ("vector", "Vector-borne (host and vector populations)"),
    ("large", "Multi-stage and large models"),
]

# name: (category, family_of or None)
MODELS = dict(
    silal_slbi_treatment=("sis", None), silal_slbi_alternate=("sis", "silal_slbi_treatment"),
    sis_vaccination=("sis", None), siqs_mass_action=("sis", None), siqs_standard=("sis", "siqs_mass_action"), siqs_adjusted=("sis", "siqs_mass_action"),
    sir_demography=("sir", None), sir_closed=("sir", "sir_demography"), sirs_diff_mortality=("sir", None), sirs_saturated_incidence=("sir", None),
    sirs_nonlinear_hopf=("sir", None),
    seir_demography=("seir", None), erlang_seir=("seir", "seir_demography"), tb_feng_exogenous=("seir", None), tb_reinfection=("seir", "tb_feng_exogenous"),
    siqr_mass_action=("quarantine", None), siqr_standard=("quarantine", "siqr_mass_action"), siqr_adjusted=("quarantine", "siqr_mass_action"),
    cholera_tien_earn=("environment", None), cholera_two_pathways=("environment", "cholera_tien_earn"), cholera_codeco=("environment", None),
    anthrax=("environment", None),
    ross_macdonald=("vector", None), malaria_sirs_tilahun=("vector", None), malaria_partial_immunity=("vector", None),
    malaria_partial_immunity_mass_action=("vector", "malaria_partial_immunity"), malaria_chitnis=("vector", None),
    malaria_chitnis_2006=("vector", "malaria_chitnis"), dengue_esteva_vargas=("vector", None),
    hiv_anderson=("large", None), sidarthe=("large", None), ebola_legrand=("large", None), sepia_gatto=("large", None),
)


def tags(name):
    p = AD.PROFILES.get(name)
    if not p:
        return []
    t = sorted(p["pathway"]) + sorted(p.get("features", ()))
    if p.get("vaccine"):
        t.append("vaccination")
    return t


def info(name):
    cat, parent = MODELS[name]
    return dict(category=cat, category_title=dict(CATEGORIES)[cat], family_of=parent, tags=tags(name))


def categories():
    return [dict(id=i, title=t) for i, t in CATEGORIES]
