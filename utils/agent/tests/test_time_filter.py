"""A filter on a date or a time compares times, not text (Era 2, Step 14). One test per row of the approved table."""

from __future__ import annotations

import pytest

from utils.agent.catalog import catalog_for
from utils.agent.coerce import read_time
from utils.agent.handles import HandleStore
from utils.agent.tools import Tools

DAY = {"a": "2020-04-10T23:59:59.999999999+00:00", "b": "2020-04-11T00:00:00+00:00", "c": "2020-04-11T20:00:40.000000000+00:00",
       "d": "2020-04-11T23:59:59+00:00", "e": "2020-04-12T00:00:00+00:00"}


class Values:
    """A backend that holds only values."""

    name = "cypher"

    def __init__(self, vals: dict[str, str]) -> None:
        self.vals = vals

    def property_values(self, ids, props):
        return {i: {p: self.vals[i] for p in props} for i in ids if i in self.vals}

    def facet_counts(self, ids, prop):
        return {"Visit": len(ids)}

    def describe_ids(self, ids, props=("name",)):
        return [{"id": i, "label": "Visit", "name": i} for i in ids]


@pytest.fixture()
def ask(tmp_path):
    made = []

    def go(vals: dict[str, str], op: str, value: object, kind: str = "datetime") -> tuple[dict, str]:
        store = HandleStore(tmp_path / f"{len(made)}.db", "r")
        made.append(store)
        cat = catalog_for({"name": "toy", "relations": [], "entities": [
            {"label": "Visit", "key": "name", "properties": {"name": "str", "at": kind}}]})
        out = Tools(cat, Values(vals), store).call("filter", {
            "set": store.put("Visit", sorted([*vals, "none"])).handle, "property": "at", "op": op, "value": value})
        return out, "".join(store.get(out["handle"]).ids) if out.get("ok") else ""

    yield go
    for s in made:
        s.close()


@pytest.mark.parametrize("bound", ["2020-04-11T20:00:40", "2020-04-11 20:00:40", "2020-04-11T20:00:40Z", "2020-04-11T20:00:40.0+00:00",
                                   "2020-04-11T20:00:40+0000", "2020-04-11T22:00:40+02:00", "2020-04-11T15:00:40-05:00"])
def test_every_way_to_write_the_same_moment_gives_the_same_set(ask, bound):
    assert ask(DAY, "=", bound)[1] == "c"
    assert ask(DAY, "<=", bound)[1] == "abc"
    assert ask(DAY, "<", bound)[1] == "ab"
    assert ask(DAY, ">=", bound)[1] == "cde"
    assert ask(DAY, ">", bound)[1] == "de"
    assert ask(DAY, "<>", bound)[1] == "abde"


@pytest.mark.parametrize(("op", "kept"), [("<", "a"), ("=", "bcd"), (">", "e"), ("<=", "abcd"), (">=", "bcde"), ("<>", "ae")])
def test_a_date_alone_is_its_whole_day(ask, op, kept):
    assert ask(DAY, op, "2020-04-11")[1] == kept


@pytest.mark.parametrize(("value", "kept"), [("2020-04", "abcde"), ("2020", "abcde"), (2020, "abcde")])
def test_a_month_and_a_year_are_their_whole_span(ask, value, kept):
    assert ask({**DAY, "z": "2021-01-01T00:00:00+00:00"}, "=", value)[1] == kept
    assert ask({**DAY, "z": "2021-01-01T00:00:00+00:00"}, ">", value)[1] == "z"


def test_december_ends_with_the_year(ask):
    vals = {"a": "2020-12-31", "b": "2021-01-01", "c": "2020-02-29"}
    assert ask(vals, "=", "2020-12", "date")[1] == "a"
    assert ask(vals, "=", "2020-02", "date")[1] == "c"


def test_stored_moments_in_several_zones_are_compared_as_moments(ask):
    vals = {"a": "2020-04-11T20:00:00Z", "b": "2020-04-11T22:00:00+02:00", "c": "2020-04-11T20:00:00+02:00"}
    assert ask(vals, "=", "2020-04-11T20:00:00Z")[1] == "ab"
    assert ask(vals, "<", "2020-04-11T20:00:00Z")[1] == "c"


def test_neither_side_has_a_zone(ask):
    vals = {"a": "2020-04-11T20:00:40", "b": "2020-04-11T20:00:41"}
    out, kept = ask(vals, "<=", "2020-04-11T20:00:40.000")
    assert kept == "a"
    assert "read_as" not in out


def test_a_bound_without_a_zone_is_read_in_the_stored_one_and_the_result_says_so(ask):
    out, kept = ask({"a": "2020-04-11T20:00:00+02:00"}, "=", "2020-04-11T20:00:00")
    assert kept == "a"
    assert "+02:00" in out["read_as"]
    assert "-05:30" in ask({"a": "2020-04-11T20:00:00-05:30"}, "=", "2020-04-11T20:00:00")[0]["read_as"]


def test_a_bound_without_a_zone_against_several_zones_is_refused(ask):
    out, _ = ask({"a": "2020-04-11T20:00:00Z", "b": "2020-04-11T20:00:00+02:00"}, "=", "2020-04-11")
    assert out["code"] == "invalid_request"
    assert "2 zones" in out["detail"]
    assert "+02:00" in out["fix"]


def test_a_bound_with_a_zone_against_times_without_one_is_refused(ask):
    out, _ = ask({"a": "2020-04-11T20:00:00"}, "=", "2020-04-11T20:00:00Z")
    assert out["code"] == "invalid_request"
    assert "no time zone" in out["detail"]


def test_a_time_of_day_against_dates_is_refused_unless_it_is_midnight(ask):
    vals = {"a": "2020-04-10", "b": "2020-04-11"}
    out, _ = ask(vals, "<=", "2020-04-11T08:00:00", "date")
    assert out["code"] == "invalid_request"
    assert "holds dates" in out["detail"]
    out, kept = ask(vals, "=", "2020-04-11T00:00:00", "date")
    assert kept == "b"
    assert out["coerced"][0]["filled_by"] == "date_from_midnight"


@pytest.mark.parametrize("bound", ["last week", "11/04/2020", "2020-13-01", "2020-02-30", "2021-02-29", "2020-04-11T25:00:00"])
def test_a_bound_that_is_no_time_is_refused_with_the_forms(ask, bound):
    out, _ = ask(DAY, "<", bound)
    assert out["ok"] is False
    assert out["code"] == "invalid_request"
    assert "2020-04-11T20:00:40" in out["fix"]


def test_a_stored_value_that_cannot_be_compared_is_counted_and_the_set_is_not_complete(ask):
    out, kept = ask({**DAY, "x": "2020-13-45T00:00:00Z"}, "<=", "2020-04-11")
    assert kept == "abcd"
    assert out["complete"] is False
    assert out["not_comparable"]["count"] == 1
    assert out["not_comparable"]["first"] == ["x (2020-13-45T00:00:00Z)"]
    assert out["no_value"] == 1


def test_values_without_a_zone_beside_others_with_one_are_counted_too(ask):
    out, kept = ask({"a": "2020-04-11T20:00:00Z", "b": "2020-04-11T20:00:00"}, "=", "2020-04-11T20:00:00Z")
    assert kept == "a"
    assert out["not_comparable"]["count"] == 1


def test_an_empty_result_still_tells_what_could_not_be_compared(ask):
    out, _ = ask({"x": "2020-13-45T00:00:00Z"}, "<", "2020-04-11")
    assert out["code"] == "empty"
    assert out["not_comparable"]["count"] == 1


@pytest.mark.parametrize("text", ["1969-12-31", "0001-01-01", "-0044-03-15", "2000-02-29", "9999-12-31", "12020-01-01"])
def test_any_year_is_a_day_after_the_day_before(text):
    t = read_time(text)
    assert t is not None
    assert t.end - t.start == 86_400 * 10**9


def test_days_agree_with_the_calendar():
    from datetime import date, timedelta

    d = date(1583, 1, 1)
    while d.year < 2110:
        t = read_time(d.isoformat())
        assert t is not None
        assert t.start == (d - date(1970, 1, 1)).days * 86_400 * 10**9
        d += timedelta(days=17)
