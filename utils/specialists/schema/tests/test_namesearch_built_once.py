"""One name list per graph, however many questions ask for it at the same moment."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

from utils.specialists.resolve import ladder
from utils.specialists.schema import namesearch as ns

N = 8


def at_once(fn: Any, keys: list[str]) -> list[Any]:
    """``fn(key)`` for every key, all started together. An error is returned in its place."""
    gate = threading.Barrier(len(keys))

    def go(key: str) -> Any:
        gate.wait()
        try:
            return fn(key)
        except Exception as exc:  # noqa: BLE001 - the error is what is tested
            return exc

    with ThreadPoolExecutor(len(keys)) as ex:
        return [f.result(timeout=20) for f in [ex.submit(go, k) for k in keys]]


def test_callers_who_ask_together_share_one_build() -> None:
    builds: list[str] = []

    @ns.built_once()
    def build(dataset: str) -> object:
        builds.append(dataset)
        time.sleep(0.1)
        return object()

    got = at_once(build, ["a"] * N)
    assert builds == ["a"]
    assert all(x is got[0] for x in got)
    assert build("a") is got[0]


def test_two_graphs_do_not_wait_for_each_other() -> None:
    inside = threading.Barrier(2)

    @ns.built_once()
    def build(dataset: str) -> str:
        inside.wait(timeout=10)            # passes only while both builds are running
        return dataset

    assert at_once(build, ["a", "b"]) == ["a", "b"]


def test_a_failed_build_reaches_everyone_who_waited_and_the_next_caller_tries_again() -> None:
    builds: list[int] = []

    @ns.built_once()
    def build(dataset: str) -> str:
        builds.append(1)
        time.sleep(0.2)
        if len(builds) == 1:
            raise OSError("the file is gone")
        return "built"

    got = at_once(build, ["a"] * N)
    assert len(builds) == 1
    assert all(isinstance(x, ns.NameListError) and "a could not be built: OSError: the file is gone" in str(x) for x in got)
    assert build("a") == "built"


def test_clearing_while_a_build_runs_does_not_bring_the_old_list_back() -> None:
    started, go_on, n = threading.Event(), threading.Event(), []

    @ns.built_once()
    def build(dataset: str) -> int:
        n.append(1)
        mine = len(n)
        if mine == 1:
            started.set()
            assert go_on.wait(10)
        return mine

    with ThreadPoolExecutor(1) as ex:
        first = ex.submit(build, "a")
        assert started.wait(10)
        build.cache_clear()
        assert build("a") == 2
        go_on.set()
        assert first.result(timeout=10) == 1
    assert build("a") == 2


def test_only_the_last_few_graphs_are_kept() -> None:
    builds: list[str] = []

    @ns.built_once(maxsize=2)
    def build(dataset: str) -> str:
        builds.append(dataset)
        return dataset

    for d in ("a", "b", "a", "c", "a", "b"):
        build(d)
    assert builds == ["a", "b", "c", "b"]


@pytest.mark.parametrize("cached", [ns.index_for, ns.descriptions_for, ladder.exact_index])
def test_the_three_lists_are_built_this_way(cached: Any) -> None:
    cached.cache_clear()
    got = at_once(cached, ["no-such-graph"] * N)
    assert all(x is got[0] for x in got)
    cached.cache_clear()
