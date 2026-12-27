"""The equalizer's sliders on the Audio tab's Effects card: the preamp,
then the ten bands, each upright with its value over it and its name
under it."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QGridLayout, QLabel, QSlider, QWidget

from gridplayer.dialogs.video_parameters_controls import MIXED_TEXT, number_text
from gridplayer.models.audio_effects import (
    EQ_BAND_MAX,
    EQ_BAND_MIN,
    EQ_BANDS_HZ,
    EQ_PREAMP_MAX,
    EQ_PREAMP_MIN,
    band_names,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import translate

# a slider's steps in a dB
STEPS_PER_DB = 10
SLIDER_HEIGHT = 110
VALUE_FONT_SCALE = 0.85

PREAMP = "eq_preamp"


_BAND_PREFIX = "eq_band_"


def band_key(band: int) -> str:
    """A band's name, as the window says it is set."""

    return f"{_BAND_PREFIX}{band}"


def band_of(key: str) -> int | None:
    """The band band_key named, None for any other name."""

    if not key.startswith(_BAND_PREFIX):
        return None

    return int(key.removeprefix(_BAND_PREFIX))


def db_text(db: float) -> str:
    """+4.8, -11.2, 0."""

    return number_text(round(db * STEPS_PER_DB), decimals=1, is_signed=True)


class EqualizerBands(QWidget):
    """Moving one says it: its key (PREAMP or band_key's) and its dB."""

    moved = pyqtSignal(str, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(2)

        self._sliders: dict[str, QSlider] = {}
        self._values: dict[str, QLabel] = {}

        columns = [
            (
                PREAMP,
                #: the equalizer's gain before its bands, under its slider
                translate("Video Parameters", "Preamp"),
                EQ_PREAMP_MIN,
                EQ_PREAMP_MAX,
            ),
            *(
                (band_key(band), name, EQ_BAND_MIN, EQ_BAND_MAX)
                for band, name in enumerate(band_names())
            ),
        ]

        for column, (key, name, low, high) in enumerate(columns):
            # the preamp apart from the bands
            at = column if column == 0 else column + 1
            self._add_column(grid, at, key, name, low, high)

        # the preamp apart, the bands spread over the card
        grid.setColumnMinimumWidth(1, 10)
        for column in range(len(columns) + 1):
            if column != 1:
                grid.setColumnStretch(column, 1)

    def _add_column(
        self,
        grid: QGridLayout,
        column: int,
        key: str,
        name: str,
        low: float,
        high: float,
    ) -> None:
        value = QLabel("0", self)
        set_secondary(value)
        # "+11.2" over each of three sliders side by side
        font = value.font()
        font.setPointSizeF(font.pointSizeF() * VALUE_FONT_SCALE)
        value.setFont(font)

        slider = QSlider(Qt.Orientation.Vertical, self)
        slider.setRange(round(low * STEPS_PER_DB), round(high * STEPS_PER_DB))
        slider.setSingleStep(5)
        slider.setPageStep(STEPS_PER_DB * 2)
        slider.setFixedHeight(SLIDER_HEIGHT)
        slider.setTickPosition(QSlider.TickPosition.TicksBothSides)
        slider.setTickInterval(STEPS_PER_DB * 10)
        band = band_of(key)
        slider.setAccessibleName(
            name
            if band is None
            else translate("Video Parameters", "{FREQUENCY} Hz").format(
                FREQUENCY=EQ_BANDS_HZ[band]
            )
        )
        slider.valueChanged.connect(lambda steps, key=key: self._on_moved(key, steps))

        label = QLabel(name, self)
        set_secondary(label)

        center = Qt.AlignmentFlag.AlignHCenter
        grid.addWidget(value, 0, column, center)
        grid.addWidget(slider, 1, column, center)
        grid.addWidget(label, 2, column, center)

        self._sliders[key] = slider
        self._values[key] = value

    def _on_moved(self, key: str, steps: int) -> None:
        db = steps / STEPS_PER_DB
        self._values[key].setText(db_text(db))
        self.moved.emit(key, db)

    def set_values(self, preamps: list[float], bands: list[tuple[float, ...]]) -> None:
        """Each video's: where they differ, the first's, its value a dash."""

        columns = {PREAMP: preamps or [0.0]}
        for band in range(len(EQ_BANDS_HZ)):
            columns[band_key(band)] = [values[band] for values in bands] or [0.0]

        for key, values in columns.items():
            slider = self._sliders[key]
            if slider.isSliderDown():
                continue

            slider.blockSignals(True)
            slider.setValue(round(values[0] * STEPS_PER_DB))
            slider.blockSignals(False)

            is_mixed = len(set(values)) > 1
            self._values[key].setText(MIXED_TEXT if is_mixed else db_text(values[0]))
