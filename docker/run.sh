#!/bin/bash
# Runs the engine that docker/build.sh made. A chess app can use this as a UCI engine.
exec docker run -i --rm --network none --platform linux/amd64 -v "${OUT:-rattle-out}:/out:ro" rattle-build /out/engine
