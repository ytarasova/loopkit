#!/bin/bash
# Copy of the reference heavy script, for the cross-tool tests.
# heavy <who> <command...>: run a heavy check (eslint, tsc, a test tier, a pre-queue) in one of N machine-wide slots,
# first come first served. N is HEAVY_SLOTS if set, else the number in ~/.local/state/ark-heavy.lock.slots, else 3;
# it is read again at every poll, so changing that file changes the slots for every waiter at once. A slot is a directory (mkdir is atomic): slot 1 is
# ~/.local/state/ark-heavy.lock (the name the one-slot version used), slot n>1 is ~/.local/state/ark-heavy.lock.<n>.
# Waiters queue as ticket files in ~/.local/state/ark-heavy.lock.queue, named <start epoch>-<pid>: only the oldest
# live tickets, as many as there are free slots, may take one, so a new arrival never passes a long waiter.
# The owner file holds "<who> <pid> <start UTC> <command>". A slot is stale only when the same owner line with a dead
# pid is seen on two polls in a row (a dying holder may still be running its cleanup on the first); a slot with no pid
# (taken by hand) is stale after 60 minutes; a ticket whose pid is gone is removed. On any exit, kill included, a
# holder releases its ticket and its slot, but the slot only while the owner file still names its own pid, so a dying
# holder never deletes a claim a waiter made after it. Name <who> after the worktree (e.g. my-feature-lint).
# heavy status: each slot and who holds it, then the queue in order.
base=${HEAVY_LOCK:-~/.local/state/ark-heavy.lock}
slots() { echo "${HEAVY_SLOTS:-$(cat "$base.slots" 2>/dev/null || echo 3)}"; }
n=$(slots)
Q=$base.queue
slot_dir() { if [ "$1" = 1 ]; then echo "$base"; else echo "$base.$1"; fi; }
if [ "$1" = status ]; then
  for i in $(seq 1 "$n"); do d=$(slot_dir "$i"); echo "slot $i: $(cat "$d/owner" 2>/dev/null || { [ -d "$d" ] && echo "taken, no owner yet" || echo free; })"; done
  for t in $(ls "$Q" 2>/dev/null | sort -t- -k1,1n -k2,2n); do echo "queue: $(cat "$Q/$t" 2>/dev/null)"; done
  exit 0
fi
[ $# -ge 2 ] || { echo "usage: heavy <who> <command...> | heavy status" >&2; exit 2; }
who=$1; shift

# Clear slot $2 (number $1) when its holder is gone; returns 0 when it did. seen[$1] holds the dead owner line seen on
# the previous poll: a dead pid counts only when the same line is still there one poll later.
seen=()
stale() {
  local i=$1 d=$2 pid line
  line=$(cat "$d/owner" 2>/dev/null)
  pid=$(echo "$line" | awk '{print $2}')
  if [[ "$pid" =~ ^[0-9]+$ ]] && ! kill -0 "$pid" 2>/dev/null; then
    if [ "${seen[$i]}" != "$line" ]; then seen[$i]=$line; return 1; fi
    echo "heavy: stale slot (pid $pid gone on two polls): $line; taking it over" >&2
  elif ! [[ "$pid" =~ ^[0-9]+$ ]] && [ -n "$(find "$d" -maxdepth 0 -mmin +60 2>/dev/null)" ]; then
    echo "heavy: stale slot (no live pid, over 60 min): $(cat "$d/owner" 2>/dev/null); taking it over" >&2
  else
    return 1
  fi
  seen[$i]=
  rm -f "$d/owner"; rmdir "$d" 2>/dev/null
}
# Release my slot only while it is still mine.
release() { [ -n "$L" ] && [ "$(awk '{print $2}' "$L/owner" 2>/dev/null)" = "$$" ] && { rm -f "$L/owner"; rmdir "$L" 2>/dev/null; }; }

mkdir -p "$Q"
ticket="$Q/$(date +%s)-$$"
echo "$who $$ $(date -u +%FT%TZ) $*" > "$ticket"
L=
trap 'rm -f "$ticket"; release' EXIT
trap 'exit 143' TERM INT HUP
said=
while [ -z "$L" ]; do
  # Free slots, after clearing any whose holder died.
  n=$(slots); free=0
  for i in $(seq 1 "$n"); do d=$(slot_dir "$i"); [ -d "$d" ] && stale "$i" "$d"; [ -d "$d" ] || free=$((free + 1)); done
  # My place among live tickets, oldest first; a ticket whose pid died is removed.
  pos=0
  for t in $(ls "$Q" | sort -t- -k1,1n -k2,2n); do
    [ "$Q/$t" = "$ticket" ] && break
    kill -0 "${t#*-}" 2>/dev/null && pos=$((pos + 1)) || rm -f "$Q/$t"
  done
  if [ "$pos" -lt "$free" ]; then
    for i in $(seq 1 "$n"); do d=$(slot_dir "$i"); if mkdir "$d" 2>/dev/null; then echo "$who $$ $(date -u +%FT%TZ) $*" > "$d/owner"; L=$d; break; fi; done
  fi
  [ -n "$L" ] && break
  [ -z "$said" ] && { echo "heavy: waiting, place $((pos + 1)) in the queue; heavy status shows who holds the slots" >&2; said=1; }
  sleep "${HEAVY_POLL:-10}"  # the tests set HEAVY_POLL; the reference waits 10 s without it
done
rm -f "$ticket"
# Run the check as a child and wait for it: bash runs a trap only between commands, and wait can be interrupted.
"$@" & child=$!
trap 'kill "$child" 2>/dev/null; exit 143' TERM INT HUP
wait "$child"
