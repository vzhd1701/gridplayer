import pytest

from gridplayer.utils.ytdlp.package_requirements import (
    MarkerError,
    applies,
    evaluate_marker,
    is_pre_release,
    marker_environment,
    normalized_name,
    parse_requirement,
    satisfies,
    version_key,
)


class TestVersions:
    def test_zero_padded_as_yt_dlp_says_it(self):
        assert version_key("2026.12.06") == version_key("2026.12.6")

    @pytest.mark.parametrize(
        ("older", "newer"),
        [
            ("2026.11.23", "2026.12.6"),
            ("2026.12.6", "2026.12.10.232943.dev0"),
            ("2026.12.10.232943.dev0", "2026.12.11"),
            ("1.0", "1.0.1"),
            ("1.0rc1", "1.0"),
            ("0.9", "0.10"),
        ],
    )
    def test_order(self, older, newer):
        assert version_key(older) < version_key(newer)

    def test_trailing_zeros_dont_count(self):
        assert version_key("1.0") == version_key("1")

    def test_nightly_is_a_pre_release(self):
        assert is_pre_release("2026.12.10.232943.dev0")
        assert not is_pre_release("2026.12.6")

    def test_what_is_no_version_has_no_key(self):
        assert version_key("nightly") is None


class TestSatisfies:
    @pytest.mark.parametrize(
        ("version", "specifier", "expected"),
        [
            ("2.34.2", "<3,>=2.32.2", True),
            ("2.31.0", "<3,>=2.32.2", False),
            ("3.0", "<3,>=2.32.2", False),
            ("2026.11.20", ">=2026.10.19", True),
            ("0.17.0", "!=0.6.*,!=0.7.*,<0.18,>=0.5.10", True),
            ("0.7.2", "!=0.6.*,!=0.7.*,<0.18,>=0.5.10", False),
            ("0.18.0", "!=0.6.*,!=0.7.*,<0.18,>=0.5.10", False),
            ("0.9.0", "==0.9.0", True),
            ("0.9.1", "==0.9.0", False),
            ("3.14.6", ">=3.11", True),
            ("3.10.12", ">=3.11", False),
            ("1.4.2", "~=1.4", True),
            ("2.0", "~=1.4", False),
            ("1.2.3", "", True),
        ],
    )
    def test_specifiers(self, version, specifier, expected):
        assert satisfies(version, specifier) is expected

    def test_one_not_understood_doesnt_fit(self):
        assert not satisfies("1.0", "@@1.0")


class TestRequirements:
    def test_with_a_marker(self):
        requirement = parse_requirement("requests<3,>=2.32.2; extra == 'default'")

        assert requirement.name == "requests"
        assert requirement.specifier == "<3,>=2.32.2"
        assert requirement.marker == "extra == 'default'"

    def test_names_as_pypi_compares_them(self):
        assert parse_requirement("yt_dlp_ejs==0.9.0").name == "yt-dlp-ejs"
        assert normalized_name("Curl_CFFI") == "curl-cffi"

    def test_bare(self):
        requirement = parse_requirement("mutagen")

        assert requirement.name == "mutagen"
        assert requirement.specifier == ""
        assert requirement.marker is None

    def test_with_extras(self):
        assert parse_requirement("yt-dlp[default]>=2026.1").specifier == ">=2026.1"


class TestMarkers:
    def test_extra(self):
        environment = marker_environment("curl-cffi")

        assert evaluate_marker('extra == "curl-cffi"', environment)
        assert not evaluate_marker('extra == "default"', environment)

    def test_grouped(self):
        marker = (
            '(implementation_name == "cpython" and sys_platform != "ios")'
            ' and extra == "default"'
        )

        assert evaluate_marker(marker, marker_environment("default"))
        assert not evaluate_marker(marker, marker_environment("pin"))

    def test_one_of_two_joined_by_or_is_enough(self):
        environment = marker_environment()

        assert evaluate_marker(
            'os_name == "x" or os_name == "{}"'.format(environment["os_name"]),
            environment,
        )

    def test_python_version_compared_as_a_version(self):
        environment = {**marker_environment(), "python_version": "3.14"}

        assert evaluate_marker("python_version >= '3.9'", environment)
        assert not evaluate_marker("python_version < '3.10'", environment)

    def test_in(self):
        environment = {**marker_environment(), "sys_platform": "linux"}

        assert evaluate_marker("'linux' in sys_platform", environment)
        assert evaluate_marker("'win' not in sys_platform", environment)

    def test_a_marker_not_understood_is_refused(self):
        with pytest.raises(MarkerError):
            evaluate_marker("nonsense ==", marker_environment())

        with pytest.raises(MarkerError):
            evaluate_marker("unknown_variable == '1'", marker_environment())

    def test_applies_with_the_extras_asked_for(self):
        pinned = parse_requirement("requests==2.34.2; extra == 'pin'")
        default = parse_requirement("requests<3; extra == 'default'")
        other_python = parse_requirement(
            "brotlicffi; implementation_name != 'cpython' and extra == 'default'"
        )

        assert applies(default, ("default", "curl-cffi"))
        assert not applies(pinned, ("default", "curl-cffi"))
        assert applies(other_python, ("default",)) is (
            marker_environment()["implementation_name"] != "cpython"
        )

    def test_a_marker_not_understood_applies(self):
        assert applies(parse_requirement("x; ???"), ("default",))
