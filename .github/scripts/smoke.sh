#!/bin/sh
set -eu

docker run --rm --read-only --tmpfs /tmp:size=256m --shm-size 256m --cap-drop ALL \
  --network none --security-opt no-new-privileges:true --entrypoint sh "$1" \
  -ec 'test "$(id -u)" != 0
       test "$(marquee --version)" = "marquee $1"
       test -s LICENSE
       test -s NOTICE
       marquee demo --locale de --out /tmp/demo.png
       test -s /tmp/demo.png' sh "$2"

docker run --rm --read-only --network none --cap-drop ALL --entrypoint python "$1" -c '
from importlib.metadata import distribution
package = distribution("marquee")
for name in ("LICENSE", "NOTICE"):
    if not package.read_text("licenses/" + name):
        raise SystemExit("missing package license file: " + name)
'
