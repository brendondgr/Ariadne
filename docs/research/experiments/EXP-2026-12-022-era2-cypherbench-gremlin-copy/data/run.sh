#!/usr/bin/env bash
# Every graph twice, each time in a new and empty Gremlin server of its own. Run from the repository's root.
set -u
exp=docs/research/experiments/EXP-2026-12-022-era2-cypherbench-gremlin-copy; out=${1:?folder for the reports}; port=16482; name=unseen-tmp-mirror
mkdir -p "$out"; git diff --quiet HEAD -- utils scripts "$exp/data" || { echo "uncommitted code"; exit 2; }
git rev-parse HEAD > "$out/commit.txt"
for g in flight_accident terrorist_attack nba fictional_character company; do
  f=data/external/cypherbench/graphs/simplekg/${g}_simplekg.json; [ -f "$f" ] || f=data-new-graphs/sources/${g}_simplekg.json
  for n in 1 2; do
    docker run -d --rm --name $name -m 8g -e JAVA_OPTIONS="-Xms256m -Xmx7g" -p 127.0.0.1:$port:8182 tinkerpop/gremlin-server:3.8.0 >/dev/null || exit 3
    for _ in $(seq 60); do docker logs $name 2>&1 | grep -q "Channel started at port" && break; sleep 1; done
    .venv/bin/python scripts/cypherbench_mirror.py $g --file "$f" --gremlin ws://localhost:$port/gremlin --report "$out/$g-$n.json" --ids "$out/$g-$n.ids.json" > /dev/null; a=$?
    .venv/bin/python "$exp/data/check_against_file.py" "$f" "$out/$g-$n.ids.json" ws://localhost:$port/gremlin > "$out/$g-$n.second.json"; b=$?
    echo "$g build $n: copy check exit $a, second check exit $b"; docker stop $name >/dev/null
    while docker ps -a --format '{{.Names}}' | grep -qx $name; do sleep 1; done
  done
done
