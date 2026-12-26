"""A video's picture changed a step at a time, an effect turned on or off,
or put back as it was, by the actions for it (the Video Parameters window
sets it whole: see VideoBlock.set_picture)."""

from gridplayer.models.video_picture import PICTURE_MAX, PICTURE_MIN, VideoPicture
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block_guards import VideoBlockPart

PICTURE_STEP = 5


def picture_field_name(field: str) -> str:
    """What a value of the picture is called."""

    names = {
        "brightness": translate("Video Parameters", "Brightness"),
        "contrast": translate("Video Parameters", "Contrast"),
        "saturation": translate("Video Parameters", "Saturation"),
        "hue": translate("Video Parameters", "Hue"),
        "gamma": translate("Video Parameters", "Gamma"),
        #: an effect: the picture's colours turned to their opposites
        "invert": translate("Video Parameters", "Invert"),
        "grayscale": translate("Video Parameters", "Grayscale"),
        "sepia": translate("Video Parameters", "Sepia"),
        #: an effect: the picture in a few flat colours
        "posterize": translate("Video Parameters", "Posterize"),
        #: an effect: the picture's edges made crisper
        "sharpen": translate("Video Parameters", "Sharpen"),
        #: an effect: fine noise over the picture, as film has
        "grain": translate("Video Parameters", "Grain"),
        "sepia_amount": translate("Video Parameters", "Sepia strength"),
        #: how many shades of each colour posterize leaves
        "posterize_levels": translate("Video Parameters", "Posterize levels"),
        "sharpen_amount": translate("Video Parameters", "Sharpen strength"),
        "grain_amount": translate("Video Parameters", "Grain strength"),
    }
    return names[field]


def signed(value: int) -> str:
    """A value as it reads, with its sign: which way it goes is the point."""

    return f"{value:+d}" if value else "0"


class PictureControl(VideoBlockPart):
    def step(self, field: str, steps: int) -> None:
        """field: brightness, contrast...; steps: how many, either way."""

        params = self._block.video_params
        if params is None:
            return

        value = getattr(params.picture, field) + steps * PICTURE_STEP
        value = min(max(value, PICTURE_MIN), PICTURE_MAX)

        self._block.set_picture(params.picture.model_copy(update={field: value}))
        self._block.info_change.emit(f"{picture_field_name(field)} {signed(value)}")

    def toggle(self, effect: str) -> None:
        """effect: invert, grayscale..."""

        params = self._block.video_params
        if params is None:
            return

        is_on = not getattr(params.picture, effect)
        self._block.set_picture(params.picture.model_copy(update={effect: is_on}))

        name = picture_field_name(effect)
        if is_on:
            #: said on a cell: EFFECT is as "Sepia", an effect of the picture
            info = translate("Video Parameters", "{effect} on").format(effect=name)
        else:
            #: said on a cell: EFFECT is as "Sepia", an effect of the picture
            info = translate("Video Parameters", "{effect} off").format(effect=name)
        self._block.info_change.emit(info)

    def is_effect_on(self, effect: str) -> bool:
        params = self._block.video_params
        return params is not None and getattr(params.picture, effect)

    def unavailable(self) -> frozenset[str]:
        """What of the picture this cell's player can't change."""

        driver = self._block.video_driver
        if driver is None:
            return frozenset()

        return driver.unavailable_picture_fields()

    def reset(self) -> None:
        params = self._block.video_params
        if params is None:
            return

        self._block.set_picture(VideoPicture())
        #: said on a cell, its picture put back as it was
        self._block.info_change.emit(translate("Video Parameters", "Picture reset"))
