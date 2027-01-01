"""Each scenario of tests/real_app/scenarios against the real app, in a
process of its own (see run.py).

Not part of a plain `pytest` run: they take VLC, ffmpeg and a minute or
two. Run them with

    uv run pytest -m real_app

What a run left behind (report.json, app.log, screenshots) is under the
test's temporary folder, named in a failure.
"""

import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from gridplayer.utils.players.media_libs import find_libmpv
from tests.real_app import media
from tests.real_app.run import HANG_FILE, STALL_FILE

SCENARIOS_DIR = Path(__file__).parent / "scenarios"
SCENARIOS = sorted(
    path.stem for path in SCENARIOS_DIR.glob("*.py") if not path.stem.startswith("_")
)

# bugs a scenario shows, until they are fixed: a fix makes the run pass,
# which fails the test, so that it is taken off this list
KNOWN_BUGS = {
    "external_audio_jump": "VLC moves the video back on a track change while "
    "an audio file plays beside it",
}

# scenarios a slow runner fails now and then, tried up to FLAKY_TRIES times
# when one of its checks or waits fails, whatever the driver. Not when the app
# raised or hung, which is a bug wherever it's seen; a pass on a later try is
# a warning. One comes off the list after 10 CI runs in a row with no such warning
# of it, the runs that failed not counted
FLAKY = {
    "cookies": "waits too short for its sound on the Windows runner (mpv_sw)",
    "pictures": "a clip opens after the wait on the Linux runner (mpv_sw)",
    "pixel_shape": "a stream's picture size is read too early on the Mac runner",
    "seek_sync_scrub": "a slow scrub's times go on on the Mac runner",
    "short_loops": "grabs miss the clip's last frame on every pass on the Mac"
    " runner (mpv_sw)",
    "site_subtitles": "subtitles show after the wait on the Mac runner",
    "video_parameters_playback": "the app stood still for 20 s as the stream"
    " started resolving, on the Windows runners (VLC); fixed in ab1435d6, on"
    " watch",
    "ytdlp_update": "its dialog opens after the wait on the Mac runner",
}
FLAKY_TRIES = 3

# scenarios left out on the Mac CI runner, whatever the driver. sync_offset:
# there the test makes one video 0.4-1 s behind, on VLC and MPV both, while
# the app's own measure has it in step (2026-12-16); never seen on a Mac of
# our own
NOT_ON_MAC_CI = {"sync_offset"}

# the scenarios of a driver that isn't there on every machine
NEEDS_LIBMPV = {
    "mpv_audio",
    "mpv_basics",
    "mpv_deinterlace",
    "mpv_frame_steps",
    "mpv_hidden_cells",
    "mpv_low_video_memory",
    "mpv_seeking",
    "mpv_stream_sound",
    "mpv_streams",
    "mpv_subtitles",
    "mpv_transport",
    "mpv_view",
}

# the scenarios written for VLC that the MPV drivers are held to as well
ALSO_ON_MPV = (
    "app_holds",
    "aspect_ratio",
    "audio_effects",
    "cell_states",
    "click_events_off",
    "cookies",
    "crop_ratio",
    "dubs",
    "duplicate",
    "external_audio_jump",
    "hls_numbered_from_one",
    "list_shape",
    "live",
    "live_dash",
    "marks",
    "navigation",
    "picture",
    "pictures",
    "pixel_shape",
    "play_time",
    "playback",
    "seek_sync_scrub",
    "short_loops",
    "site_subtitles",
    "stream_errors",
    "stream_stalls",
    "streams",
    "subtitle_style",
    "sync_offset",
    "tls_untrusted",
    "tracks",
    "video_parameters",
    "video_parameters_audio",
    "video_parameters_playback",
    "video_parameters_subtitles",
    "video_parameters_time",
    "video_parameters_unloaded",
    "video_parameters_each",
    "video_view",
    "volume_past_full",
)
MPV_DRIVERS = ("mpv_hw", "mpv_sw")

# The MPV drivers to run, REAL_APP_MPV_DRIVERS=mpv_sw for Software only: a
# Windows runner has no OpenGL Hardware MPV can draw with
MPV_DRIVERS_RUN = os.environ.get("REAL_APP_MPV_DRIVERS", ",".join(MPV_DRIVERS)).split(
    ","
)

# The MPV scenarios written for Hardware MPV that Software MPV is held to too:
# with libmpv's software renderer it turns, flips and deinterlaces by filters.
ALSO_ON_SOFTWARE_MPV = (
    "mpv_basics",
    "mpv_deinterlace",
    "mpv_frame_steps",
    "mpv_subtitles",
    "mpv_view",
)

RUN_TIMEOUT_SEC = 300
# a run gone this long says where each thread was stuck, before it's killed
HANG_SEC = RUN_TIMEOUT_SEC - 20
# an app standing still this long says where each thread was, each time
STALL_SEC = 5
# as much of that as is told: a thread importing streamlink takes 5000 or so
STALL_CHARS = 20_000

pytestmark = [
    pytest.mark.real_app,
    pytest.mark.skipif(not media.is_ffmpeg_installed(), reason="needs ffmpeg"),
]


@pytest.fixture(scope="module", autouse=True)
def _media():
    # made once up front, so that no one scenario's run pays for it
    return media.ensure()


@pytest.mark.parametrize(
    "scenario",
    [
        pytest.param(
            name,
            marks=pytest.mark.xfail(reason=KNOWN_BUGS[name], strict=True)
            if name in KNOWN_BUGS
            else (),
        )
        for name in SCENARIOS
    ],
)
def test_scenario(scenario, tmp_path):
    if scenario in NEEDS_LIBMPV and find_libmpv() is None:
        pytest.skip("needs libmpv")

    # Hardware MPV's own, which Software MPV is held to apart, as far as it can be
    if scenario in NEEDS_LIBMPV and "mpv_hw" not in MPV_DRIVERS_RUN:
        pytest.skip("Hardware MPV not run here")

    _skip_on_mac_ci(scenario)

    _run_scenario(scenario, tmp_path / scenario)


@pytest.mark.parametrize("driver", MPV_DRIVERS)
@pytest.mark.parametrize("scenario", ALSO_ON_MPV)
def test_scenario_on_mpv(scenario, driver, tmp_path):
    if find_libmpv() is None:
        pytest.skip("needs libmpv")

    if driver not in MPV_DRIVERS_RUN:
        pytest.skip(f"{driver} not run here")

    _skip_on_mac_ci(scenario)

    _run_scenario(
        scenario,
        tmp_path / scenario,
        env={**os.environ, "REAL_APP_VIDEO_DRIVER": driver},
    )


@pytest.mark.parametrize("scenario", ALSO_ON_SOFTWARE_MPV)
def test_mpv_scenario_on_software(scenario, tmp_path):
    if find_libmpv() is None:
        pytest.skip("needs libmpv")

    if "mpv_sw" not in MPV_DRIVERS_RUN:
        pytest.skip("mpv_sw not run here")

    _run_scenario(
        scenario,
        tmp_path / scenario,
        env={**os.environ, "REAL_APP_VIDEO_DRIVER": "mpv_sw"},
    )


def _skip_on_mac_ci(scenario):
    if scenario in NOT_ON_MAC_CI and sys.platform == "darwin" and os.environ.get("CI"):
        pytest.skip("not on the Mac CI runner")


def _run_scenario(scenario, out, env=None):
    tries = FLAKY_TRIES if scenario in FLAKY else 1
    failures = []

    for attempt in range(1, tries + 1):
        # each try a folder of its own, the failed one kept to see why
        out_try = out if attempt == 1 else out.with_name(f"{out.name}_try{attempt}")

        failure = _run_once(scenario, out_try, env)
        if failure is None:
            if failures:
                warnings.warn(
                    f"{scenario} passed on try {attempt} ({FLAKY[scenario]});"
                    f" before:\n" + "\n".join(failures),
                    stacklevel=1,
                )
            return

        failures.append(failure)

    pytest.fail(
        failures[0]
        if tries == 1
        else f"failed all {tries} tries:\n" + "\n".join(failures)
    )


def _run_once(scenario, out, env=None) -> str | None:
    """Run a scenario, None if it passed. A hang or an error in the app fails at
    once, for no retry to hide it."""

    report_file = out / "report.json"

    try:
        run = subprocess.run(
            [sys.executable, "-m", "tests.real_app.run", scenario, "--out", str(out)],
            cwd=media.REPO,
            env={
                **(env or os.environ),
                "REAL_APP_HANG_S": str(HANG_SEC),
                "REAL_APP_STALL_S": str(STALL_SEC),
            },
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT_SEC,
            check=False,
        )
    except subprocess.TimeoutExpired as hung:
        # Hung past the hang watch, which a run turns off once its scenario
        # is done (seen on a Windows arm64 runner, 2026-11-20). Its last
        # word says where: run.py's "run: closing" or "run: exiting"
        if not report_file.exists():
            pytest.fail(
                f"hung, the run didn't end in {RUN_TIMEOUT_SEC} s{_stalls(out)}"
            )
        pytest.fail(
            f"the scenario was done, but the run didn't end in {RUN_TIMEOUT_SEC} s;"
            f" the last it said:\n{_text(hung.stdout)[-1500:]}"
            f"{_text(hung.stderr)[-1500:]}"
        )

    hang_file = out / HANG_FILE
    if not report_file.exists() and hang_file.exists() and hang_file.stat().st_size:
        pytest.fail(
            f"hung, still going after {HANG_SEC} s; where each thread was:\n"
            f"{hang_file.read_text(encoding='utf-8', errors='replace')[-6000:]}"
        )
    if not report_file.exists():
        pytest.fail(
            f"the run ended without a report, by exit code {run.returncode}:\n"
            f"{run.stdout[-3000:]}{run.stderr[-3000:]}{_stalls(out)}"
        )

    report = json.loads(report_file.read_text())

    if report["ok"]:
        for what in report["left_out"]:
            warnings.warn(f"{scenario} left out {what}", stacklevel=1)
        return None

    failure = "\n".join(
        [
            f"see {out}",
            *report["failures"],
            *(f"left out {what}" for what in report["left_out"]),
            *report["errors"],
        ]
    ) + _stalls(out)

    if report["errors"]:
        pytest.fail(failure)

    return failure


def _stalls(out) -> str:
    """Where each thread was as the app stood still, the last it said."""

    stall_file = out / STALL_FILE

    if not stall_file.exists() or not stall_file.stat().st_size:
        return ""

    text = stall_file.read_text(encoding="utf-8", errors="replace")
    return (
        f"\nthe app stood still for {STALL_SEC} s or more;"
        f" the last it said of where each thread was:\n"
        # from the top: the innermost call of a thread comes first
        f"{text[max(text.rfind('Timeout ('), 0) :][:STALL_CHARS]}"
    )


def _text(output) -> str:
    """What a stopped run said, which comes as text, bytes or nothing."""

    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace")

    return output or ""
