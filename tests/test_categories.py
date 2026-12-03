"""T30: every library model has one category; variants nest under an existing original; tags come from the advisor profiles."""
import epimodelstudio as E
from epimodelstudio import categories as C

def test_every_template_has_exactly_one_known_category():
    assert set(C.MODELS) == set(E.TEMPLATES)
    ids = {c["id"] for c in C.categories()}
    assert all(cat in ids for cat, _ in C.MODELS.values())

def test_every_category_is_used():
    assert {cat for cat, _ in C.MODELS.values()} == {c["id"] for c in C.categories()}

def test_variants_nest_under_an_original_in_the_same_category():
    for n, (cat, parent) in C.MODELS.items():
        if parent:
            assert parent in C.MODELS and C.MODELS[parent][1] is None and C.MODELS[parent][0] == cat, n

def test_tags_come_from_profiles():
    assert "backward" in C.tags("tb_feng_exogenous") and "direct" in C.tags("tb_feng_exogenous")
    assert "vaccination" in C.tags("sis_vaccination") and "environment" in C.tags("cholera_tien_earn")

def test_advisor_shows_category():
    from epimodelstudio import advisor as A
    r = A.recommend(dict(pathway="environment"))["suggestions"]
    assert r and all(s["category_title"] for s in r)

def test_api_lists_categories_grouped(tmp_path):
    from fastapi.testclient import TestClient
    from epimodelstudio_api import Config, create_app
    c = TestClient(create_app(Config(data_dir=str(tmp_path / "data"), web_dir=None)))
    rows = c.get("/api/templates").json()
    assert all("category" in r and "tags" in r for r in rows)
    cats = [r["category"] for r in rows]; assert cats == sorted(cats, key=[x["id"] for x in c.get("/api/categories").json()].index)
    i = [r["name"] for r in rows]; assert i.index("tb_reinfection") == i.index("tb_feng_exogenous") + 1
