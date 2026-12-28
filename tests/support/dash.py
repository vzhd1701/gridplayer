"""A live DASH manifest, its segments numbered."""

from datetime import UTC, datetime

STARTED = datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC)


def mpd(body: str, kind="dynamic", extra="") -> str:
    return f"""<?xml version="1.0"?>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="{kind}"
     availabilityStartTime="2026-11-15T12:00:00Z" {extra}>
  <Period id="0" start="PT0S">{body}</Period>
</MPD>"""


NUMBERED = mpd(
    """
    <AdaptationSet contentType="video">
      <SegmentTemplate timescale="1000" duration="2000" startNumber="1"
          initialization="$RepresentationID$/init.mp4"
          media="$RepresentationID$/$Number%05d$.m4s"/>
      <Representation id="v720" bandwidth="3000000" height="720"/>
      <Representation id="v360" bandwidth="800000" height="360"/>
      <Representation id="v1080" bandwidth="6000000" height="1080"/>
    </AdaptationSet>
    <AdaptationSet contentType="audio" lang="es">
      <SegmentTemplate timescale="48000" duration="96000"
          initialization="$RepresentationID$/init.mp4"
          media="$RepresentationID$/$Number$.m4s"/>
      <Representation id="a_es" bandwidth="128000"/>
    </AdaptationSet>
    <AdaptationSet contentType="audio" lang="en">
      <Role schemeIdUri="urn:mpeg:dash:role:2011" value="main"/>
      <SegmentTemplate timescale="48000" duration="96000"
          initialization="$RepresentationID$/init.mp4"
          media="$RepresentationID$/$Number$.m4s"/>
      <Representation id="a_en" bandwidth="96000"/>
      <Representation id="a_en_hi" bandwidth="192000"/>
    </AdaptationSet>
    """,
    extra='timeShiftBufferDepth="PT10S"',
)
