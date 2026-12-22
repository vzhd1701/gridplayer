from functools import partial

from gridplayer.params.settings_fields import choices
from gridplayer.params.settings_fields.kinds import (
    Applies,
    CheckboxField,
    ComboField,
    ResolverPatternsField,
    SettingField,
    SpinField,
    TextField,
    When,
)
from gridplayer.params.sponsorblock import (
    CATEGORY_COLORS,
    ENABLED_SETTING,
    allowed_modes,
    category_name,
    category_setting,
)
from gridplayer.params.static import ProxyMode
from gridplayer.utils.qt import translate

# a request nobody is waiting on any more; longer than this and the
# video has given up on its own account
MAX_TIMEOUT_SEC = 600


def _no_ytdlp_update() -> str | None:
    """Where the package leaves yt-dlp to the distribution, or
    GP_YTDLP_UPDATE=0."""

    from gridplayer.utils.ytdlp_update import is_update_possible

    if is_update_possible():
        return None

    return translate("SettingsDialog", "Update it with pip, or with your system.")


STREAMING_FIELDS: tuple[SettingField, ...] = (
    CheckboxField(
        settings_key="streaming/hls_via_streamlink",
        label=translate(
            "SettingsDialog", "Use Streamlink for HLS streams when possible"
        ),
    ),
    ComboField(
        settings_key="streaming/resolver_priority",
        label=translate("SettingsDialog", "Priority URL resolver"),
        choices=choices.url_resolvers,
        buttons=True,
    ),
    TextField(
        settings_key="streaming/js_runtime_path",
        label=translate("SettingsDialog", "JavaScript runtime"),
        placeholder=translate("SettingsDialog", "Auto"),
        tooltip=translate(
            "SettingsDialog",
            "Folder holding deno, node, qjs or bun. Leave empty to search the usual"
            " places.",
        ),
    ),
    CheckboxField(
        settings_key="streaming/ytdlp_update",
        applies=Applies.NEXT_START,
        label=translate("SettingsDialog", "Update automatically"),
        tooltip=translate(
            "SettingsDialog",
            "Download a newer yt-dlp when one is out. YouTube changes often, and an"
            " old yt-dlp stops working.",
        ),
        unavailable=_no_ytdlp_update,
        note_unavailable=True,
    ),
    ComboField(
        settings_key="streaming/ytdlp_update_interval",
        applies=Applies.NEXT_START,
        label=translate("SettingsDialog", "How often"),
        choices=choices.update_intervals,
        buttons=True,
        enabled_when=When("streaming/ytdlp_update"),
        unavailable=_no_ytdlp_update,
    ),
    ComboField(
        settings_key="streaming/ytdlp_channel",
        applies=Applies.NEXT_START,
        #: which of yt-dlp's builds to update to: Stable or Nightly
        label=translate("SettingsDialog", "Builds"),
        choices=choices.ytdlp_channels,
        buttons=True,
        tooltip=translate(
            "SettingsDialog",
            "Nightly builds get YouTube fixes days or weeks sooner, and are tested"
            " less.",
        ),
        unavailable=_no_ytdlp_update,
    ),
    ResolverPatternsField(settings_key="streaming/resolver_patterns"),
    CheckboxField(
        settings_key="cookies/enabled",
        label=translate("SettingsDialog", "Use cookies"),
        tooltip=translate(
            "SettingsDialog",
            "Send the stored cookies when resolving and streaming links",
        ),
    ),
    CheckboxField(
        settings_key="cookies/allow_update",
        label=translate("SettingsDialog", "Save new cookies from sites"),
        tooltip=translate(
            "SettingsDialog",
            "Save new cookies that sites send while you watch. Keeps logins working"
            " longer, but rewrites the cookies file often.",
        ),
    ),
    ComboField(
        settings_key="network/proxy_mode",
        label=translate("SettingsDialog", "Proxy"),
        choices=choices.proxy_modes,
        buttons=True,
        tooltip=translate(
            "SettingsDialog",
            "System: use your computer's proxy settings.\n"
            "None: connect directly.\n"
            "Custom: use the proxy address you enter.",
        ),
    ),
    TextField(
        settings_key="network/proxy_url",
        label=translate("SettingsDialog", "Proxy address"),
        placeholder="http://host:port, socks5h://host:port",
        # only a proxy of the user's own has an address to type
        enabled_when=When("network/proxy_mode", (ProxyMode.CUSTOM,)),
    ),
    SpinField(
        settings_key="network/timeout",
        label=translate("SettingsDialog", "Request timeout"),
        minimum=0,
        maximum=MAX_TIMEOUT_SEC,
        special_text=translate("SettingsDialog", "Auto"),
        suffix=translate("SettingsDialog", "(sec)"),
        tooltip=translate(
            "SettingsDialog",
            "How long to wait for a site to answer while opening a link. Doesn't"
            " affect playback.",
        ),
    ),
    SpinField(
        settings_key="network/buffering_timeout",
        label=translate("SettingsDialog", "Buffering timeout"),
        minimum=5,
        maximum=1000,
        suffix=translate("SettingsDialog", "(sec)"),
        tooltip=translate(
            "SettingsDialog",
            "How long a network video can be stuck before it's loaded again.",
        ),
    ),
    TextField(
        settings_key="network/user_agent",
        label=translate("SettingsDialog", "User agent"),
        placeholder=translate("SettingsDialog", "Auto"),
        tooltip=translate(
            "SettingsDialog",
            "How the player identifies itself to sites. Leave empty for the default.",
        ),
    ),
    CheckboxField(
        settings_key="network/force_ipv4",
        label=translate("SettingsDialog", "Force IPv4"),
        tooltip=translate(
            "SettingsDialog",
            "Connect over IPv4 only. Try this if links stall or a site blocks your"
            " IPv6 address.",
        ),
    ),
    CheckboxField(
        settings_key="network/verify_tls",
        label=translate("SettingsDialog", "Verify TLS certificates"),
        tooltip=translate(
            "SettingsDialog",
            "Turn this off only for a proxy that signs traffic with its own"
            " certificate",
        ),
    ),
    CheckboxField(
        settings_key="network/allow_http_in_playlists",
        label=translate("SettingsDialog", "Allow http links in https playlists"),
        tooltip=translate(
            "SettingsDialog",
            "Some streams have an https playlist that links to http video. Turn this"
            " off to block those links.",
        ),
    ),
)

# a row for each category there is, from the one list the seek bar goes by
# too, so that a category is added in one place
SPONSORBLOCK_FIELDS: tuple[SettingField, ...] = (
    CheckboxField(
        settings_key=ENABLED_SETTING,
        label=translate("SettingsDialog", "Use SponsorBlock on YouTube videos"),
    ),
    *(
        ComboField(
            settings_key=category_setting(category),
            label=category_name(category),
            swatch=color,
            choices=partial(choices.sponsorblock_modes, allowed_modes(category)),
            enabled_when=When(ENABLED_SETTING),
        )
        for category, color in CATEGORY_COLORS.items()
    ),
)
