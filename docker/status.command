#!/bin/bash
# Shows the progress of the compiler build, every 10 seconds. It only reads, so
# closing it doesn't affect the build. With --once, it prints once and exits.
name=rattle-bootstrap

bar() { # bar DONE TOTAL
  local filled=$(($2 > 0 ? $1 * 30 / $2 : 0)) out= i
  for ((i = 0; i < 30; i++)); do [ $i -lt $filled ] && out+="█" || out+="░"; done
  echo "$out $1/$2"
}

inside() {
  docker exec $name bash -c '
    cd /rattle/rattle
    work=build/stage1/bootstrap.work
    done=$(ls build/done | grep -x "[0-9]" | sort -n | tail -1)
    mir=$(find $work/src -name "Mir*.antt" 2>/dev/null | wc -l)
    pieces=$(find $work -maxdepth 1 -regex ".*/Piece[0-9]+" 2>/dev/null | wc -l)
    stage=$((done + 1))
    objects=$(find build/stage$stage -name "*.object" 2>/dev/null | wc -l)
    bodies=$(find build/stage$stage -name "*.bodies" 2>/dev/null | wc -l)
    total=$(source bootstrap/steps.sh; crates compiler/cli/rattle | wc -l)
    newest=$(find build/stage$stage -type f -printf "%T@\n" 2>/dev/null | sort -n | tail -1 | cut -d. -f1)
    used=$(free -m | awk "/^Mem/ {m = \$3 \" \" \$2} /^Swap/ {s = \$3 \" \" \$2} END {print m, s}")
    echo "$stage $mir $pieces $bodies $objects $total $(($(date +%s) - ${newest:-$(date +%s)})) $used"' 2>/dev/null
}

show() {
  local state code started stage mir pieces bodies objects total quiet mem memall swap swapall batches parts i mark
  read -r state code started <<< "$(docker inspect $name --format '{{.State.Status}} {{.State.ExitCode}} {{.State.StartedAt}}' 2>/dev/null)"
  echo "RATTLE COMPILER BUILD          $(date '+%-I:%M:%S %p')"
  echo
  if [ -z "$state" ]; then echo "Can't find the build. Is Docker running?"; return; fi
  if [ "$state" != running ]; then
    if docker logs --tail 3 $name 2>&1 | grep -q BOOTSTRAP-OK; then echo "✅ FINISHED. The compiler is built."
    else echo "❌ STOPPED with exit code $code. The last lines:"; echo; docker logs --tail 12 $name 2>&1 | cut -c1-150; fi
    return 1
  fi
  started=$(date -j -u -f %Y-%m-%dT%H:%M:%S "${started%%.*}" +%s)
  local ran=$(($(date +%s) - started))
  echo "Running for $((ran / 3600))h $((ran % 3600 / 60))m"
  echo
  read -r stage mir pieces bodies objects total quiet mem memall swap swapall <<< "$(inside)"
  if [ -z "$swapall" ]; then echo "(no details this time, trying again)"; return; fi
  local titles=("Proof checker" "First, slow compiler" "Full compiler" "Rebuild 1" "Rebuild 2 (fast)" "Rebuild 3 (must match)")
  for i in 0 1 2 3 4 5; do
    if [ $i -lt $stage ]; then mark="✅"; elif [ $i -eq $stage ]; then mark="🔨"; else mark="⬜"; fi
    echo "$mark Stage $i  ${titles[$i]}"
    [ $i -eq $stage ] || continue
    if [ $i -eq 1 ]; then
      batches=$(docker logs $name 2>&1 | sed -n 's/^MIR: \([0-9]*\) batches/\1/p' | tail -1)
      if [ -z "$batches" ]; then echo "      reading the source"
      elif [ "$mir" -lt "$batches" ]; then echo "      translating  $(bar "$mir" "$batches")"
      else
        parts=$(docker logs $name 2>&1 | sed -n 's/^code: \([0-9]*\) pieces/\1/p' | tail -1)
        echo "      translating  $(bar "$mir" "$batches")"
        if [ -z "$parts" ]; then echo "      assembling   getting ready"
        elif [ "$pieces" -lt "$parts" ]; then echo "      assembling   $(bar "$pieces" "$parts")"
        else echo "      assembling   all $parts pieces made, now joining them"; fi
      fi
    elif [ $i -eq 2 ]; then echo "      compiling   $(bar "$objects" "$total")"
    else
      echo "      reading     $(bar "$bodies" "$total")"
      echo "      optimizing  $(bar "$objects" "$total")"
    fi
  done
  echo
  echo "Memory  $((mem / 1024)).$((mem % 1024 * 10 / 1024)) of $((memall / 1024)) GB     Swap  $((swap / 1024)).$((swap % 1024 * 10 / 1024)) of $((swapall / 1024)) GB"
  echo "Last file written $((quiet / 60))m $((quiet % 60))s ago (an hour of silence can be normal)"
  echo
  echo "Last log line: $(docker logs --tail 1 $name 2>&1 | cut -c1-100)"
}

if [ "${1:-}" = --once ]; then show; exit 0; fi
while true; do
  text=$(show); ended=$?
  beat=$((${beat:-0} + 1))
  clear; echo "$text"; echo; echo "Screen refreshed $beat times. The clock at the top should move every 15 seconds or so."
  if [ $ended -ne 0 ]; then printf '\a'; exit; fi
  sleep 10
done
