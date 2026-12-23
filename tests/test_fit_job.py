"""A whole fit as one job, and the first look at a data file (fitting, step 9a): checking, previews, stages, progress, files, the command."""
import copy
import json
import os

import pytest

from epimodelstudio import fit_data as FD, fit_job as FJ, repro
import test_fit_profile as T
from epimodelstudio.__main__ import main

SETTINGS = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=3, seed=1)
OPTIONS = dict(n_sets=10, ident_points=3, time_budget_s=300)


def job(**over):
    d = dict(schema=FJ.SCHEMA, model=repro.model_to_doc(T.sir_model()), data=copy.deepcopy(T.DATA.to_dict()), spec=copy.deepcopy(T.SPEC), settings=copy.deepcopy(SETTINGS), options=dict(OPTIONS))
    d.update(over)
    return d


CSV = "date,cases,deaths,region\n2020-03-02,5,0,north\n2020-03-09,9,1,north\n2020-03-16,20,2,north\n"
LONG = "date,region,cases\n2020-03-02,north,5\n2020-03-02,south,7\n2020-03-09,north,9\n2020-03-09,south,11\n"


# ---------------------------------------------------------------------------------------------- the first look at a file
def test_inspect_names_the_columns_kinds_time_column_and_preview():
    r = FD.inspect_csv(CSV)
    assert r["headers"] == ["date", "cases", "deaths", "region"] and r["n_rows"] == 3 and r["time_column"] == "date" and r["repeats_hint"] is None
    assert [c["kind"] for c in r["columns"]] == ["date", "number", "number", "text"]
    assert r["preview"][0] == ["2020-03-02", "5", "0", "north"] and len(r["source_sha256"]) == 64


def test_inspect_counts_missing_values_and_guesses_a_numeric_time_column():
    r = FD.inspect_csv("week,cases\n1,5\n2,\n3,9\n")
    assert r["time_column"] == "week" and r["columns"][1]["missing"] == 1 and r["columns"][0]["kind"] == "number"


def test_inspect_says_when_the_file_looks_long_format_and_names_the_columns():
    r = FD.inspect_csv(LONG)
    assert r["repeats_hint"] and "long-format" in r["repeats_hint"] and "'region'" in r["repeats_hint"]


def test_inspect_lists_the_groups_of_a_text_column_but_not_of_dates_numbers_or_free_text():
    r = FD.inspect_csv(LONG)
    cols = {c["name"]: c for c in r["columns"]}
    assert cols["region"]["values"] == ["north", "south"] and cols["date"]["values"] is None and cols["cases"]["values"] is None
    many = "date,note,cases\n" + "".join(f"2020-01-{d:02d},n{d}x,{d}\n" for d in range(1, 29)) * 3
    assert FD.inspect_csv(many)["columns"][1]["values"] is not None
    from epimodelstudio import settings as ST
    too_many = "date,note,cases\n" + "".join(f"2020-01-01,id{i},{i}\n" for i in range(ST.FITJOB["max_group_values"] + 1))
    assert FD.inspect_csv(too_many)["columns"][1]["values"] is None


def test_inspect_refuses_what_read_table_refuses():
    with pytest.raises(FD.DataError):
        FD.inspect_csv("   ")


def test_inspect_does_not_return_more_than_a_preview():
    big = "date,cases\n" + "".join(f"2020-01-{d:02d},{d}\n" for d in range(1, 29))
    assert len(FD.inspect_csv(big)["preview"]) == 8 and FD.inspect_csv(big)["n_rows"] == 28


# ---------------------------------------------------------------------------------------------- checking a job
def test_a_good_job_is_accepted():
    model, ds, ll, settings, opts = FJ.parse_job(job())
    assert ll.n_observations == 12 and opts["level"] == 0.95 and opts["time_budget_s"] == 300 and settings["time_budget_s"] == 300


@pytest.mark.parametrize("change, text", [
    (dict(schema="other/9"), "schema"), (dict(extra=1), "Unknown field 'extra'"), (dict(options=dict(profile="yes")), "options.profile"),
    (dict(options=dict(level=2)), "options.level"), (dict(options=dict(n_sets=5)), "options.n_sets"), (dict(options=dict(bogus=1)), "Unknown option 'bogus'"),
    (dict(options=dict(time_budget_s=5)), "options.time_budget_s"), (dict(options=dict(time_budget_s=10**6)), "options.time_budget_s"),
    (dict(settings=dict(parameters={"nope": dict(min=0, max=1, start=0.5)})), "not a parameter"),
    (dict(settings=dict(parameters={"beta": dict(min=0.05, max=3.0, start=9.0)})), "outside the bounds"),
    (dict(spec=dict(series=[dict(name="deaths", noise="poisson", anchor="start")])), "no series 'deaths'"),
    (dict(model=dict(schema="x")), "model"),
])
def test_a_bad_job_is_refused_with_a_message_that_says_what_to_change(change, text):
    with pytest.raises(FJ.JobError, match=text):
        FJ.parse_job(job(**change))


@pytest.mark.parametrize("key", ["model", "data", "spec", "settings"])
def test_a_missing_part_is_named(key):
    d = job(); del d[key]
    with pytest.raises(FJ.JobError, match=f"needs '{key}'"):
        FJ.parse_job(d)


def test_a_host_can_cap_the_time_budget():
    with pytest.raises(FJ.JobError, match="options.time_budget_s"):
        FJ.parse_job(job(options=dict(OPTIONS, time_budget_s=900)), max_budget_s=600)
    assert FJ.parse_job(job(options=dict(OPTIONS, time_budget_s=600)), max_budget_s=600)[4]["time_budget_s"] == 600


def test_a_data_record_that_was_edited_is_refused():
    d = job(); d["data"]["time"][-1] = "2030-01-01"
    with pytest.raises(FJ.JobError, match="checksum"):
        FJ.parse_job(d)


# ---------------------------------------------------------------------------------------------- the preview
def test_the_preview_gives_the_reading_sentences_the_spec_and_what_can_be_fitted():
    p = FJ.preview(dict(model=job()["model"], data=job()["data"], spec=T.SPEC))
    assert p["n_observations"] == 12 and "new infections in the 7 days starting on that date" in p["reading"][0]["text"]
    assert p["spec"]["series"][0]["anchor"] == "start" and len(p["spec_sha256"]) == 64 and p["time_origin"] == T.DATA.time[0]
    assert {c["key"] for c in p["candidates"]["parameters"]} >= {"beta", "gamma"} and p["candidates"]["initial"][0]["key"].startswith("init:")
    assert p["budget"]["default_s"] == 1800 and p["budget"]["max_s"] == 7200


def test_the_preview_refuses_an_anchorless_incidence_series_in_the_researchers_words():
    spec = copy.deepcopy(T.SPEC); [s.pop("anchor", None) for s in spec["series"]]
    with pytest.raises(FJ.JobError, match="anchor"):
        FJ.preview(dict(model=job()["model"], data=job()["data"], spec=spec))


# ---------------------------------------------------------------------------------------------- running a job
@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    out = str(tmp_path_factory.mktemp("job"))
    seen = []
    rec = FJ.run_job(job(), out, progress=seen.append)
    return rec, out, seen


def test_a_job_writes_the_record_the_report_and_the_bundle(ran):
    rec, out, _ = ran
    assert rec["label"] == "ESTIMATED"
    for f in ("fit_record.json", "model_before_fit.json", "results.json", "report.html", "report.md", "reproducibility_bundle.zip", "fit.png", "progress.json"):
        assert os.path.isfile(os.path.join(out, f)), f
    assert json.load(open(os.path.join(out, "fit_record.json")))["fit_record_sha256"] == rec["fit_record_sha256"]
    assert json.load(open(os.path.join(out, "results.json")))["fit"]["label"] == "ESTIMATED"


def test_progress_runs_through_every_stage_and_never_goes_backwards(ran):
    _, out, seen = ran
    assert [s["stage"] for s in seen if s["message"] == "Starting"] == ["fit", "profile", "region", "identifiability"]
    fr = [s["fraction"] for s in seen]
    assert fr == sorted(fr) and fr[0] < 0.05 and fr[-1] == 1.0
    assert {s["steps"] for s in seen} == {6} and all(s["budget_s"] == 300 for s in seen)
    assert json.load(open(os.path.join(out, "progress.json")))["fraction"] == 1.0
    assert any("parameter sets" in s["message"] for s in seen) and any("quantities" in s["message"] for s in seen)


def test_the_job_reproduces(ran):
    _, out, _ = ran
    res = repro.reproduce(out)
    assert res["status"] == "REPRODUCED" and res["fit_status"] == "REPRODUCED", res["differences"]


def test_switching_stages_off_leaves_them_out_of_the_record_and_the_progress(tmp_path):
    seen = []
    rec = FJ.run_job(job(options=dict(OPTIONS, profile=False, region=False, identifiability=False)), str(tmp_path), progress=seen.append)
    assert not rec.get("profile") and not rec.get("region") and not rec.get("identifiability")
    assert {s["steps"] for s in seen} == {3} and [s["stage"] for s in seen if s["message"] == "Starting"] == ["fit"]
    assert rec["label"] == "ESTIMATED" and rec["intervals"] in ({}, None)


def test_a_cancelled_job_stops_and_says_so(tmp_path):
    with pytest.raises(FJ.JobError, match="did not reach a usable optimum"):
        FJ.run_job(job(), str(tmp_path), cancel=lambda: True)


def test_a_stopped_profile_stage_keeps_the_estimate_and_says_the_intervals_are_missing(tmp_path):
    flag = dict(stop=False)
    def progress(rec):                                # let the fit finish, then stop the job when the profile stage begins
        if rec["stage"] == "profile":
            flag["stop"] = True
    rec = FJ.run_job(job(options=dict(OPTIONS, region=False, identifiability=False)), str(tmp_path), progress=progress, cancel=lambda: flag["stop"])
    assert rec["label"] == "ESTIMATED" and any("interval calculation was stopped" in x for x in rec["limitations"])
    assert all("no interval was computed" in x for x in rec["sentences"]) or all("interval" in x for x in rec["sentences"])


# ---------------------------------------------------------------------------------------------- the command
def test_the_command_runs_a_job_file(tmp_path, capsys):
    jf = tmp_path / "job.json"; jf.write_text(json.dumps(job(options=dict(OPTIONS, region=False, identifiability=False, profile=False))))
    assert main(["fit", str(jf), str(tmp_path / "out")]) == 0
    assert "ESTIMATED" in capsys.readouterr().out and (tmp_path / "out" / "fit_record.json").is_file()


def test_the_command_reports_a_bad_job_and_writes_the_reason(tmp_path, capsys):
    jf = tmp_path / "job.json"; jf.write_text(json.dumps(job(options=dict(level=7))))
    assert main(["fit", str(jf), str(tmp_path / "out")]) == 2
    assert "options.level" in capsys.readouterr().out
    assert "options.level" in json.load(open(tmp_path / "out" / "fit_error.json"))["error"]
