#!/bin/sh
# Compile the addon. Requires `python -m ziglang` == 0.16.0 (same as R11).
set -e
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
mkdir -p build; rm -f build/cassette.elf
$PY tools/gen_library_sql.py
$PY -m ziglang cc -target mipsel-linux-musl -march=mips32r2 -msoft-float -mno-abicalls -fno-pic -G0 -O2 \
  -ffreestanding -fno-stack-protector -fno-unwind-tables -nostdlib \
  -Wl,-T,addon/link.ld -Wl,-e,cassette_tick -Wl,--build-id=none \
  addon/cassette.c -o build/cassette.elf
test -s build/cassette.elf
