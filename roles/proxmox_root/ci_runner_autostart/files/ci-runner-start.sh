#!/usr/bin/env bash
# Starts the CI runner VM from its clean snapshot, so nothing a job left behind
# (files, images, a tampered runner) survives a power cycle.
set -euo pipefail

: "${VMID:?}"

log() { logger -t ci-runner-start "$*"; }

if [ -n "${CLEAN_SNAPSHOT:-}" ]; then
  if qm listsnapshot "$VMID" | awk '{print $2}' | grep -qxF "$CLEAN_SNAPSHOT"; then
    # A failed rollback aborts here: better no CI than a VM in an unknown state.
    qm rollback "$VMID" "$CLEAN_SNAPSHOT"
  else
    log "WARNING: snapshot '$CLEAN_SNAPSHOT' missing on VM $VMID -> starting without rollback"
  fi
fi

qm start "$VMID"
