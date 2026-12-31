#!/bin/bash
# CI's Windows tests: a dump of each process that crashes, into
# build/crash-dumps, for where a crash of VLC's or Qt's own was. Python says
# nothing of one that ends the process at once (exit code 3221226505).
# Written by Windows Error Reporting, told so in the registry: needs admin
# rights, which the runners have. Not for a machine of one's own.
#
# Git Bash has the programs it starts report no crash: tests/real_app/run.py
# has its own reported again, on CI.

set -e

dumps="$PWD/build/crash-dumps"
key='HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps'

mkdir -p "$dumps"

# Git Bash would take reg's /v for a path
export MSYS_NO_PATHCONV=1

# a small dump each: every thread's stack and the modules loaded
reg add "$key" /f /v DumpFolder /t REG_EXPAND_SZ /d "$(cygpath -w "$dumps")"
reg add "$key" /f /v DumpType /t REG_DWORD /d 1
reg add "$key" /f /v DumpCount /t REG_DWORD /d 20

# seen to work: a Python crashed the same way leaves one
python -c "import ctypes; ctypes.windll.kernel32.SetErrorMode(1); ctypes.CDLL('ucrtbase').abort()" || true

for _ in {1..30}; do
    if compgen -G "$dumps/*.dmp" > /dev/null; then
        echo "crash dumps are kept"
        rm -f "$dumps"/*.dmp
        exit 0
    fi
    sleep 1
done

# the tests go on without
echo "::warning::Windows keeps no crash dumps here: scripts/windows/ci_crash_dumps.sh"
