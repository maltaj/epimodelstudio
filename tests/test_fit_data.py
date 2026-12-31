"""Importing a data file for fitting: mapping, dropping unmapped columns, checksums, refusals (fitting, step 2)."""
import json

import pytest

import epimodelstudio as E
from epimodelstudio import fit_data as D, settings as ST

CSV = """date,cases,deaths,patient_id,ward
2020-03-02,5,0,SECRET-ID-001,north
2020-03-09,12,1,SECRET-ID-002,south
2020-03-16,30,2,SECRET-ID-003,north
2020-03-23,61,4,SECRET-ID-004,east
"""
MAP = {"time": "date", "series": [{"column": "cases", "name": "weekly cases", "quantity": "new_infections"}]}


def _day_model():
    m = E.TEMPLATES["seir_demography"]()
    m.declare(time_unit="day")
    return m


def test_loads_mapped_columns_and_checksums():
    ds = D.load_csv(CSV, MAP)
    assert ds.time == ["2020-03-02", "2020-03-09", "2020-03-16", "2020-03-23"]
    assert ds.series[0]["values"] == [5, 12, 30, 61]
    assert len(ds.source_sha256) == 64 and len(ds.data_sha256) == 64
    assert D.load_csv(CSV, MAP).data_sha256 == ds.data_sha256                      # stable
    assert D.load_csv(CSV.replace("61", "62"), MAP).data_sha256 != ds.data_sha256   # a changed value changes both
    assert D.load_csv(CSV.replace("61", "62"), MAP).source_sha256 != ds.source_sha256


def test_unmapped_columns_never_reach_the_stored_record():
    ds = D.load_csv(CSV, MAP)
    stored = json.dumps(ds.to_dict()) + json.dumps(ds.summary())
    for secret in ["SECRET-ID", "patient_id", "ward", "north", "deaths"]:
        assert secret not in stored, secret
    assert ds.columns_dropped == 3
    assert any("3 other column" in n for n in ds.notes)


def test_summary_has_no_values_and_no_dates():
    s = json.dumps(D.load_csv(CSV, MAP).summary())
    assert "2020" not in s and "61" not in s and "weekly cases" in s


@pytest.mark.parametrize("sep", [",", ";", "\t"])
def test_delimiters_and_byte_order_mark(sep):
    text = CSV.replace(",", sep)
    ds = D.load_csv(("\ufeff" + text).encode("utf-8"), MAP)
    assert ds.series[0]["values"] == [5, 12, 30, 61]


def test_missing_values_are_kept_as_none_and_noted():
    ds = D.load_csv(CSV.replace("12", "NA"), MAP)
    assert ds.series[0]["values"] == [5, None, 30, 61]
    assert ds.summary()["series"][0]["missing"] == 1
    assert any("missing" in n for n in ds.notes)


def test_numeric_time_needs_its_unit():
    text = "week,cases\n0,5\n1,12\n2,30\n"
    m = {"time": "week", "series": [{"column": "cases", "quantity": "new_infections"}]}
    with pytest.raises(D.DataError, match="Say which unit"):
        D.load_csv(text, m)
    ds = D.load_csv(text, m, numeric_time_unit="week")
    t, _ = ds.elapsed(_day_model())
    assert t == pytest.approx([0, 7, 14])
    assert ds.series[0]["name"] == "cases"                                          # the name defaults to the column


def test_dates_give_model_time_and_a_suggested_unit():
    ds = D.load_csv(CSV, MAP)
    t, _ = ds.elapsed(_day_model())
    assert t == pytest.approx([0, 7, 14, 21])
    assert ds.suggest_time_unit()["unit"] == "week"


def test_refusals_with_a_reason():
    cases = [
        (CSV.replace("cases", "cases,cases", 1), MAP, "more than once"),
        ("date,cases\n2020-03-02,5\n2020-03-09\n", MAP, "Row 3 has 1 cell\\(s\\) but the heading row has 2"),
        ("", MAP, "empty"),
        ("date,cases\n", MAP, "at least one row"),
        (CSV.replace("5,0", "-5,0"), MAP, "negative"),
        (CSV.replace("12", '"1,5"'), MAP, "comma inside a number"), (CSV.replace("12", '"1,234"'), MAP, "comma inside a number"),
        (CSV.replace("12", "twelve"), MAP, "not a number"),
        (CSV.replace("2020-03-09", ""), MAP, "time cell is empty"),
        (CSV.replace("2020-03-09", "2020-02-01"), MAP, "strictly increasing"),
        (CSV, {"time": "date", "series": [{"column": "case", "quantity": "I"}]}, "Did you mean 'cases'"),
        (CSV, {"time": "dat", "series": [{"column": "cases", "quantity": "I"}]}, "Did you mean 'date'"),
        (CSV, {"time": "date", "series": [{"column": "date", "quantity": "I"}]}, "cannot also be a data column"),
        (CSV, {"time": "date", "series": [{"column": "cases"}]}, "what the column measures"),
        (CSV, {"time": "date", "series": [{"column": "cases", "quantity": "I", "colour": "red"}]}, "unknown field"),
        (CSV, {"time": "date", "series": []}, "at least one"),
        (CSV, {"time": "date", "series": [{"column": "cases", "quantity": "I"}, {"column": "deaths", "name": "cases", "quantity": "R"}]}, "used twice"),
        (CSV, {"time": "date", "extra": 1, "series": []}, "Unknown mapping field"),
        ("date,cases\n2020-03-02,5\n2020-03-09,NA\n2020-03-16,NA\n", MAP, "fewer than two values"),
    ]
    for text, mapping, msg in cases:
        with pytest.raises(D.DataError, match=msg):
            D.load_csv(text, mapping)


def test_not_utf8_is_refused():
    with pytest.raises(D.DataError, match="UTF-8"):
        D.load_csv("date,cases\n2020-03-02,5\n".encode("utf-16"), MAP)


def test_size_limits(monkeypatch):
    monkeypatch.setitem(ST.DATA, "max_rows", 3)
    with pytest.raises(D.DataError, match="rows of data"):
        D.load_csv(CSV, MAP)
    monkeypatch.setitem(ST.DATA, "max_rows", 5000)
    monkeypatch.setitem(ST.DATA, "max_bytes", 20)
    with pytest.raises(D.DataError, match="the limit is 20"):
        D.load_csv(CSV, MAP)
    monkeypatch.setitem(ST.DATA, "max_bytes", 2_000_000)
    monkeypatch.setitem(ST.DATA, "max_columns", 2)
    with pytest.raises(D.DataError, match="columns"):
        D.load_csv(CSV, MAP)


def test_non_integers_and_falling_cumulative_series_are_noted_not_refused():
    text = "date,total\n2020-03-02,5\n2020-03-09,12.5\n2020-03-16,10\n"
    ds = D.load_csv(text, {"time": "date", "series": [{"column": "total", "quantity": "cumulative_new_infections"}]})
    assert any("whole numbers" in n for n in ds.notes) and any("cumulative series falls" in n for n in ds.notes)


def test_round_trip_through_a_project_record_and_tamper_detection():
    ds = D.load_csv(CSV, MAP)
    back = D.Dataset.from_dict(json.loads(json.dumps(ds.to_dict())))
    assert back.to_dict() == ds.to_dict()
    bad = json.loads(json.dumps(ds.to_dict()))
    bad["series"][0]["values"][0] = 6
    with pytest.raises(D.DataError, match="checksum"):
        D.Dataset.from_dict(bad)
    for broken in [{}, dict(ds.to_dict(), format="other"), dict(ds.to_dict(), version=99)]:
        with pytest.raises(D.DataError):
            D.Dataset.from_dict(broken)
    incomplete = ds.to_dict(); del incomplete["series"]
    with pytest.raises(D.DataError, match="incomplete"):
        D.Dataset.from_dict(incomplete)


def test_series_must_match_the_model():
    m = _day_model()
    D.load_csv(CSV, MAP).validate_for_model(m)                                     # new_infections is allowed
    ok = D.load_csv(CSV, {"time": "date", "series": [{"column": "cases", "quantity": "I"}]})
    ok.validate_for_model(m)
    wrong = D.load_csv(CSV, {"time": "date", "series": [{"column": "cases", "quantity": "Infectious"}]})
    with pytest.raises(D.DataError, match="not a compartment"):
        wrong.validate_for_model(m)


def test_a_model_without_a_time_unit_cannot_convert_the_times():
    with pytest.raises(D.DataError, match="not declared"):
        D.load_csv(CSV, MAP).elapsed(E.TEMPLATES["seir_demography"]())


# ---------------------------------------------------------------------------------------------- long format (18 Dec 2026)
LONG = ("date,province,indicator,value,note\n"
        "2020-03-02,A,cases,5,x\n2020-03-02,A,deaths,1,x\n2020-03-02,B,cases,7,x\n2020-03-02,B,deaths,2,x\n"
        "2020-03-09,A,cases,6,x\n2020-03-09,A,deaths,1,x\n2020-03-09,B,cases,9,x\n2020-03-09,B,deaths,0,x\n")
LONG3 = LONG + "2020-03-16,A,cases,8,x\n2020-03-16,A,deaths,2,x\n2020-03-16,B,cases,11,x\n2020-03-16,B,deaths,1,x\n"
CASES = dict(column="value", name="cases", quantity="new_infections")


def test_a_repeated_date_explains_that_the_file_is_long_and_names_the_columns():
    with pytest.raises(D.DataError, match=r"long-format.*'province'.*'indicator'.*filter"):
        D.load_csv(LONG, dict(time="date", series=[CASES]))


def test_filter_keeps_one_group_and_records_what_was_left_out():
    ds = D.load_csv(LONG, dict(time="date", series=[CASES],
                                filter=[dict(column="province", value="B"), dict(column="indicator", value="cases")]))
    assert ds.series[0]["values"] == [7.0, 9.0]
    r = ds.reading
    assert (r["rows_in_file"], r["rows_used"], r["rows_left_out_by_filter"]) == (8, 2, 6)
    assert r["filters"] == [dict(column="province", value="B"), dict(column="indicator", value="cases")]
    assert ds.columns_dropped == 1                                               # 'note'


def test_how_a_long_file_was_read_changes_the_data_checksum_and_survives_a_round_trip():
    a = D.load_csv(LONG, dict(time="date", series=[CASES], filter=[dict(column="province", value="A"), dict(column="indicator", value="cases")]))
    b = D.load_csv(LONG.replace("A,cases,5", "A,cases,5").replace("B,cases,7", "B,cases,5"),
                    dict(time="date", series=[CASES], filter=[dict(column="province", value="B"), dict(column="indicator", value="cases")]))
    assert a.series[0]["values"] == [5.0, 6.0] and b.series[0]["values"] == [5.0, 9.0]
    c = D.load_csv("date,value\n2020-03-02,5\n2020-03-09,6\n", dict(time="date", series=[CASES]))
    assert c.series[0]["values"] == a.series[0]["values"] and c.data_sha256 != a.data_sha256   # same numbers, different reading
    back = D.Dataset.from_dict(json.loads(json.dumps(a.to_dict())))
    assert back.reading == a.reading and back.data_sha256 == a.data_sha256


def test_indicator_column_gives_one_series_per_indicator_and_missing_is_not_zero():
    text = LONG3.replace("2020-03-09,A,deaths,1,x\n", "")
    ds = D.load_csv(text, dict(time="date", filter=dict(column="province", value="A"), indicator=dict(column="indicator", value_column="value"),
                                series=[dict(indicator="cases", quantity="new_infections"), dict(indicator="deaths", quantity="R")]))
    assert [s["name"] for s in ds.series] == ["cases", "deaths"]
    assert ds.series[1]["values"] == [1.0, None, 2.0]
    assert any("never as zero" in n for n in ds.notes)
    with pytest.raises(D.DataError, match="Did you mean 'deaths'"):
        D.load_csv(LONG, dict(time="date", filter=dict(column="province", value="A"), indicator=dict(column="indicator", value_column="value"),
                               series=[dict(indicator="death", quantity="R")]))


def test_sum_needs_the_groups_confirmed_exactly_and_every_group_on_every_date():
    m = dict(time="date", series=[CASES], filter=dict(column="indicator", value="cases"))
    ok = D.load_csv(LONG, dict(m, sum_over=dict(column="province", groups=["A", "B"])))
    assert ok.series[0]["values"] == [12.0, 15.0] and ok.reading["sum_over"]["groups"] == ["A", "B"]
    with pytest.raises(D.DataError, match="you confirmed A"):
        D.load_csv(LONG, dict(m, sum_over=dict(column="province", groups=["A"])))
    total = LONG + "2020-03-02,Total,cases,12,x\n2020-03-09,Total,cases,15,x\n"
    with pytest.raises(D.DataError, match="such as a total"):                   # a national row next to its provinces is never added in silently
        D.load_csv(total, dict(m, sum_over=dict(column="province", groups=["A", "B"])))
    gap = LONG.replace("2020-03-09,B,cases,9,x\n", "")
    with pytest.raises(D.DataError, match="no row for B"):
        D.load_csv(gap, dict(m, sum_over=dict(column="province", groups=["A", "B"])))


def test_a_sum_with_a_missing_value_in_one_group_is_missing_not_a_smaller_total():
    gap = LONG3.replace("2020-03-09,B,cases,9,x", "2020-03-09,B,cases,NA,x")
    ds = D.load_csv(gap, dict(time="date", series=[CASES], filter=dict(column="indicator", value="cases"),
                               sum_over=dict(column="province", groups=["A", "B"])))
    assert ds.series[0]["values"] == [12.0, None, 19.0]


@pytest.mark.parametrize("mapping, msg", [
    (dict(time="date", series=[CASES], filter=dict(column="provence", value="A")), "Did you mean 'province'"),
    (dict(time="date", series=[CASES], filter=dict(column="province", value="C")), "no value 'C'"),
    (dict(time="date", series=[CASES], filter=dict(column="province", value="A", extra=1)), "must look like"),
    (dict(time="date", series=[CASES], filter=[dict(column="province", value="A")] * 4), "at most three"),
    (dict(time="date", series=[CASES], indicator=dict(column="indicator", value_column="value")), "not by 'column'"),
])
def test_long_format_refusals_with_a_reason(mapping, msg):
    with pytest.raises(D.DataError, match=msg):
        D.load_csv(LONG, mapping)


def test_the_checksum_survives_a_round_trip_through_a_browser_that_writes_37_0_as_37():
    csv = "date,cases\n2020-03-02,37.0\n2020-03-09,91.0\n2020-03-16,5.5\n"
    m = {"time": "date", "series": [{"column": "cases", "name": "c", "quantity": "new_infections"}]}
    ds = D.load_csv(csv, m)
    d = ds.to_dict()
    d = json.loads(json.dumps(d).replace("37.0", "37").replace("91.0", "91"))             # what JSON.stringify does to whole numbers
    assert D.Dataset.from_dict(d).data_sha256 == ds.data_sha256
    assert D.load_csv(csv.replace("37.0", "37").replace("91.0", "91"), m).data_sha256 == ds.data_sha256
    d["series"][0]["values"][2] = 5.6                                                         # a real change is still caught
    with pytest.raises(D.DataError):
        D.Dataset.from_dict(d)


def test_a_numeric_time_column_still_verifies_after_a_trip_through_a_browser():
    """A browser writes 0.0 as 0 and 14.0 as 14; the record must still match its checksum (found when a project file with day numbers was imported)."""
    import json
    from epimodelstudio import fit_data as FD
    ds = FD.load_csv("day,n\n0,\n1,3\n2,8\n", {"time": "day", "series": [{"column": "n", "name": "n", "quantity": "I"}]}, numeric_time_unit="day")
    d = ds.to_dict()
    assert isinstance(d["time"][0], float)
    back = json.loads(json.dumps(d).replace("0.0", "0").replace("1.0", "1").replace("2.0", "2"))
    assert FD.Dataset.from_dict(back).data_sha256 == ds.data_sha256
    bad = json.loads(json.dumps(d)); bad["time"][1] = 1.5
    import pytest
    with pytest.raises(FD.DataError):
        FD.Dataset.from_dict(bad)


# ---------------------------------------------------------------------------------------------- sum_over together with an indicator column
IND = dict(column="indicator", value_column="value")
SERIES2 = [dict(indicator="cases", quantity="new_infections"), dict(indicator="deaths", quantity="R")]


def test_groups_are_summed_for_each_indicator_and_date():
    ds = D.load_csv(LONG3, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=SERIES2))
    assert [s["name"] for s in ds.series] == ["cases", "deaths"]
    assert ds.series[0]["values"] == [12.0, 15.0, 19.0] and ds.series[1]["values"] == [3.0, 1.0, 3.0]
    assert ds.reading["sum_over"]["groups"] == ["A", "B"] and ds.reading["indicator"]["used"] == ["cases", "deaths"]
    assert any("for each indicator and date" in n for n in ds.notes)
    again = D.load_csv(LONG3, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=SERIES2))
    assert again.data_sha256 == ds.data_sha256
    one = D.load_csv(LONG3, dict(time="date", indicator=IND, filter=dict(column="province", value="A"), series=SERIES2))
    assert one.data_sha256 != ds.data_sha256                                       # a sum and a single group are not the same reading


def test_the_summed_indicator_series_equals_summing_by_hand_per_indicator():
    for name, want in (("cases", [12.0, 15.0, 19.0]), ("deaths", [3.0, 1.0, 3.0])):
        by_filter = D.load_csv(LONG3, dict(time="date", series=[CASES], filter=dict(column="indicator", value=name), sum_over=dict(column="province", groups=["A", "B"])))
        both = D.load_csv(LONG3, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=[dict(indicator=name, quantity="R")]))
        assert by_filter.series[0]["values"] == both.series[0]["values"] == want


def test_a_missing_group_or_value_is_never_a_smaller_total_with_an_indicator():
    gap = LONG3.replace("2020-03-09,B,deaths,0,x\n", "")
    with pytest.raises(D.DataError, match=r"2020-03-09.*indicator 'deaths'.*no row for B"):
        D.load_csv(gap, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=SERIES2))
    na = LONG3.replace("2020-03-09,B,deaths,0,x", "2020-03-09,B,deaths,NA,x")
    ds = D.load_csv(na, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=SERIES2))
    assert ds.series[1]["values"] == [3.0, None, 3.0] and ds.series[0]["values"] == [12.0, 15.0, 19.0]


def test_sum_with_an_indicator_still_needs_the_groups_confirmed_and_names_a_repeated_row():
    with pytest.raises(D.DataError, match="you confirmed A"):
        D.load_csv(LONG3, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A"]), series=SERIES2))
    dup = LONG3 + "2020-03-02,A,cases,99,x\n"
    with pytest.raises(D.DataError, match=r"appears twice for group 'A' and indicator 'cases'"):
        D.load_csv(dup, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=SERIES2))
    with pytest.raises(D.DataError, match="Did you mean 'deaths'"):
        D.load_csv(LONG3, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=[dict(indicator="death", quantity="R")]))
    with pytest.raises(D.DataError, match="not by 'column'"):
        D.load_csv(LONG3, dict(time="date", indicator=IND, sum_over=dict(column="province", groups=["A", "B"]), series=[CASES]))
