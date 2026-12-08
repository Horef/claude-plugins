#!/usr/bin/env bash
# CI's steps, one source for GitHub Actions (check.yml calls each stage) and for a local run under CI's conditions.
#
#   bash .github/ci.sh <stage>        one stage: strange-loop | project-foundations | scientific-figures | others | genome | docs
#   bash .github/ci.sh all            every stage in order (what check.yml runs)
#   bash .github/ci.sh --container    every stage in a Linux container (Docker) on a clean clone of HEAD: the runner's
#                                     conditions (Linux, empty home, no helper CLIs) without touching this checkout
#
# BASE (default origin/main) is the commit `loop.py check --base` compares with. Stages install what they need
# (pip; apt-get through sudo when not root). Exit status: non-zero when any stage fails.
set -euo pipefail

loop=plugins/strange-loop/skills/strange-loop/scripts/loop.py
docmap=plugins/project-foundations/skills/project-foundations/scripts/docmap.py
image="${CI_IMAGE:-python:3.12-bookworm}"

apt_install() {
  if [ "$(id -u)" = 0 ]; then apt-get update -qq >/dev/null && apt-get install -y -qq "$@" >/dev/null
  else sudo apt-get install -y -q "$@" >/dev/null; fi
}

stage() {
  case "$1" in
    strange-loop)
      python "$loop" eval strange-loop ;;
    project-foundations)
      python -m pip install -q ruff
      python "$loop" eval project-foundations ;;
    scientific-figures)
      apt_install graphviz
      python -m pip install -q matplotlib numpy scipy pillow morphio
      python "$loop" eval scientific-figures ;;
    others)
      # exit 2 = not run: listed in the summary, not a failure; exit 1 if any unit failed
      python "$loop" eval --all --skip strange-loop,project-foundations,scientific-figures -j 4 ;;
    genome)
      base="${BASE:-origin/main}"
      if git cat-file -e "$base^{commit}" 2>/dev/null; then python "$loop" check --base "$base"
      else python "$loop" check; fi ;;
    docs)
      python "$docmap" check ;;
    *)
      echo "ci.sh: unknown stage '$1'" >&2; exit 64 ;;
  esac
}

case "${1:-}" in
  all)
    for s in strange-loop project-foundations scientific-figures others genome docs; do
      echo "=== ci.sh: $s ==="
      stage "$s"
    done
    echo "=== ci.sh: all stages passed ===" ;;
  --container)
    command -v docker >/dev/null || { echo "ci.sh: docker not found" >&2; exit 69; }
    docker info >/dev/null 2>&1 || { echo "ci.sh: the Docker daemon is not running (start Docker Desktop)" >&2; exit 69; }
    root="$(git rev-parse --show-toplevel)"
    # The runner's setup as a cached image (built once, reused): git, sudo, Chromium standing in for the runner's
    # Chrome, graphviz, and an ordinary user with passwordless sudo, as on GitHub (Chrome will not run as root).
    docker build -q -t claude-plugins-ci - >/dev/null <<DOCKERFILE
FROM $image
RUN apt-get update -qq && apt-get install -y -qq git sudo chromium graphviz >/dev/null && rm -rf /var/lib/apt/lists/*
RUN useradd -m -s /bin/bash runner && echo "runner ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/runner
USER runner
ENV PATH=/home/runner/.local/bin:\$PATH GUI_CHROME=/usr/bin/chromium
RUN mkdir -p /home/runner/.cache/pip && git config --global --add safe.directory "*" && git config --global user.email ci@localhost && git config --global user.name ci
DOCKERFILE
    # Read-only mount; the container clones it, so nothing it writes reaches this checkout. seccomp=unconfined lets
    # Chrome's own sandbox start, as it does on the runner's virtual machine.
    docker run --rm --security-opt seccomp=unconfined -v "$root":/src:ro -v claude-plugins-ci-pip:/home/runner/.cache/pip \
      -e BASE="${BASE:-origin/main}" claude-plugins-ci bash -c '
        set -e
        git clone -q /src ~/w && cd ~/w
        git fetch -q origin "+refs/heads/*:refs/remotes/origin/*"
        bash .github/ci.sh all' ;;
  ""|-h|--help)
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//' ;;
  *)
    stage "$1" ;;
esac
