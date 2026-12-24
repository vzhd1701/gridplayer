"""The widgets a setting is edited with, one kind of field each."""

from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QSpinBox,
    QWidget,
)

from gridplayer.params.languages import LANGUAGES, get_system_language
from gridplayer.params.settings_fields.kinds import (
    CheckboxField,
    ColorField,
    ComboField,
    CropField,
    FlagsField,
    FloatSpinField,
    KeymapField,
    LanguageField,
    PathField,
    ResolverPatternsField,
    SettingField,
    SpinField,
    TextField,
    TextListField,
    VideoDriverField,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.media_libs import MPV_DRIVERS
from gridplayer.utils.qt import translate
from gridplayer.utils.video_driver import (
    driver_of_parts,
    driver_parts,
    is_single_process_only,
)
from gridplayer.widgets.color_palette import QCompactColorPicker
from gridplayer.widgets.combo_box import (
    ReasonComboBox,
    cap_popup_height,
    combo_index,
)
from gridplayer.widgets.crop_picker import QCompactCropPicker
from gridplayer.widgets.keymap_tree_view import KeymapEditor
from gridplayer.widgets.language_list import LanguageList
from gridplayer.widgets.resolver_patterns_list import ResolverPatternsList
from gridplayer.widgets.settings_controls import (
    RoundedBox,
    SegmentedChoice,
    Switch,
    ToggleChips,
    ToggleLabel,
    icon_button,
)
from gridplayer.widgets.text_list import TextList

# the square of colour in front of a label that has one
SWATCH_PX = 12

# wide enough for a path or an address to be read
TEXT_MIN_WIDTH = 260

# the narrowest a list and a number are, so that the fields of a page are
# not each as wide as what they happen to say
COMBO_MIN_WIDTH = 200
SPIN_MIN_WIDTH = 100


def _fill_combo(combo: QComboBox, values: dict) -> None:
    combo.clear()
    for value, name in values.items():
        combo.addItem(name, value)


def _swatch(color: str) -> QLabel:
    pixmap = QPixmap(SWATCH_PX, SWATCH_PX)
    pixmap.fill(QColor(color))

    # rimmed, or yellow on a light window is nowhere
    painter = QPainter(pixmap)
    painter.setPen(QColor(0, 0, 0, 90))
    painter.drawRect(pixmap.rect().adjusted(0, 0, -1, -1))
    painter.end()

    swatch = QLabel()
    swatch.setPixmap(pixmap)
    return swatch


class Editor:
    """The widgets a field is edited with, and how its value goes in and out."""

    # takes the width it is given
    grows = False
    # under its label rather than beside it, the width of the row
    stacked = False
    # takes the page: a list or a table, with no label and nothing beside it
    fills = False
    # An unedited fallback or rounding does not replace the stored value.
    preserve_original = True

    def __init__(self, spec: SettingField):
        self.spec = spec
        self.tooltip = spec.tooltip() if callable(spec.tooltip) else spec.tooltip
        self.widget = self._make_widget()
        self.widget.setObjectName(spec.settings_key)
        # what greys out along with the field
        self.marked = self._make_label()
        # what goes where the labels go, None for none
        self.label = self._label_holder()

    def _make_widget(self) -> QWidget:
        raise NotImplementedError

    def _make_label(self) -> QWidget | None:
        if not self.spec.label:
            return None
        return QLabel(self.spec.label)

    def _label_holder(self) -> QWidget | None:
        if self.marked is None or self.spec.swatch is None:
            return self.marked

        holder = QWidget()
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(_swatch(self.spec.swatch))
        lay.addWidget(self.marked, 1)
        return holder

    def parts(self) -> list[QWidget]:
        """The widgets after the label, in order."""

        return [self.widget]

    def lines_below(self) -> list[tuple[QLabel, QWidget]]:
        """More of the field on lines of their own in its row, label and widget."""

        return []

    def lines_made(self, lines: list[QWidget]) -> None:
        """What the form made of lines_below, in their order, each one a widget
        that can be hidden."""

    @property
    def changed(self):
        raise NotImplementedError

    def set_value(self, value) -> None:
        raise NotImplementedError

    def value(self):
        raise NotImplementedError

    def means_default(self) -> bool:
        """Shows something that is saved as the default, whatever that is."""

        return False

    def _all_widgets(self) -> list[QWidget]:
        return [w for w in (self.label, *self.parts()) if w is not None]

    def set_enabled(self, enabled: bool) -> None:
        for widget in self._all_widgets():
            widget.setEnabled(enabled)

    def set_tooltip(self, text: str) -> None:
        for widget in self._all_widgets():
            widget.setToolTip(text)

    def text_of(self, shown) -> str | None:
        """A value in words, as the field shows it; None for a field that
        doesn't show it in words (a colour, a crop)."""

        return None

    def options(self) -> list[str]:
        """What can be picked in it, by name."""

        return []

    @property
    def drop_down(self) -> QWidget | None:
        """What hides its options but the one picked, for one that does."""

        return None

    def count_found(self, text: str) -> int | None:
        """How much of what a list or a table holds a search finds; None
        for a field that doesn't search what it holds."""

        return None

    def show_found(self, text: str | None) -> None:
        """Only what a search found in it, or everything back for None."""


class _CheckboxEditor(Editor):
    def _make_widget(self):
        switch = Switch()
        switch.setAccessibleName(self.spec.label)
        return switch

    def _make_label(self):
        return ToggleLabel(self.spec.label, self.widget)

    @property
    def changed(self):
        return self.widget.stateChanged

    def set_value(self, value):
        self.widget.setChecked(bool(value))

    def value(self):
        return self.widget.isChecked()

    def text_of(self, shown):
        if shown:
            return translate("SettingsDialog", "On")
        return translate("SettingsDialog", "Off")


class _ComboEditor(Editor):
    spec: ComboField

    def _make_widget(self):
        choices = self.spec.choices()

        if self.spec.buttons:
            widget = SegmentedChoice()
            _fill_combo(widget, choices)
            return widget

        reasons = self.spec.unavailable_choices

        widget = QComboBox() if reasons is None else ReasonComboBox()
        widget.setMinimumWidth(COMBO_MIN_WIDTH)
        _fill_combo(widget, choices)
        cap_popup_height(widget, len(choices))
        if reasons is not None:
            widget.set_unavailable(reasons())
        return widget

    @property
    def changed(self):
        return self.widget.currentIndexChanged

    def set_value(self, value):
        self.widget.setCurrentIndex(combo_index(self.widget, value))

    def value(self):
        return self.widget.currentData()

    def text_of(self, shown):
        at = self.widget.findData(shown)
        return self.widget.itemText(at) if at >= 0 else None

    def options(self):
        return [self.widget.itemText(at) for at in range(self.widget.count())]

    @property
    def drop_down(self):
        # buttons show them all
        return None if self.spec.buttons else self.widget


class _Changed(QObject):
    changed = pyqtSignal()


class _VideoDriverEditor(_ComboEditor):
    """One stored driver as a decoder and a number of processes. What the
    decoder can't choose shows greyed out, and the choice comes back after.
    MPV, which never has more than the one, doesn't show it at all."""

    spec: VideoDriverField

    def __init__(self, spec):
        self._wants_single = False
        self._signals = _Changed()
        self._processes_line: QWidget | None = None

        self.processes = SegmentedChoice()
        _fill_combo(self.processes, spec.processes())
        self.processes.setToolTip(spec.processes_tooltip)
        self.processes_label = QLabel(spec.processes_label)
        self.processes_label.setToolTip(spec.processes_tooltip)

        super().__init__(spec)

        self.widget.currentIndexChanged.connect(self._on_decoder_changed)
        self.processes.currentIndexChanged.connect(self._on_processes_changed)

    @property
    def changed(self):
        return self._signals.changed

    def lines_below(self):
        return [(self.processes_label, self.processes)]

    def lines_made(self, lines):
        (self._processes_line,) = lines
        self._show_processes()

    def set_value(self, value):
        decoder, is_single = driver_parts(value)

        self.widget.blockSignals(True)
        self.widget.setCurrentIndex(combo_index(self.widget, decoder))
        self.widget.blockSignals(False)

        if not is_single_process_only(decoder):
            self._wants_single = is_single

        self._show_processes()

    def value(self):
        return driver_of_parts(self.widget.currentData(), self.processes.currentData())

    def set_enabled(self, enabled):
        super().set_enabled(enabled)

        self._show_processes()

    def text_of(self, shown):
        return super().text_of(driver_parts(shown)[0])

    def options(self):
        return [
            *super().options(),
            *(self.processes.itemText(at) for at in range(self.processes.count())),
        ]

    def _on_decoder_changed(self):
        self._show_processes()
        self._signals.changed.emit()

    def _on_processes_changed(self):
        self._wants_single = self.processes.currentData()
        self._signals.changed.emit()

    def _show_processes(self):
        is_only_single = is_single_process_only(self.widget.currentData())
        is_single = is_only_single or self._wants_single

        self.processes.blockSignals(True)
        self.processes.setCurrentIndex(self.processes.findData(is_single))
        self.processes.blockSignals(False)

        can_choose = self.widget.isEnabled() and not is_only_single

        self.processes.setEnabled(can_choose)
        self.processes_label.setEnabled(can_choose)

        if self._processes_line is not None:
            self._processes_line.setVisible(
                self.widget.currentData() not in MPV_DRIVERS
            )


class _FlagsEditor(Editor):
    spec: FlagsField

    stacked = True
    grows = True

    def _make_widget(self):
        widget = ToggleChips()
        widget.set_choices(self.spec.choices())
        return widget

    @property
    def changed(self):
        return self.widget.changed

    def set_value(self, value):
        self.widget.set_picked(frozenset(value))

    def value(self):
        return self.spec.value_type(self.widget.picked())

    def text_of(self, shown):
        # all, none, all but those off while most are on, else those on
        choices = self.spec.choices()
        on = [text for value, text in choices.items() if value in shown]
        off = [text for value, text in choices.items() if value not in shown]

        if not off:
            return translate("SettingsDialog", "All")
        if not on:
            return translate("SettingsDialog", "None")
        if len(off) < len(on):
            #: the choices ticked, said by those not ticked, as "All but Edges, Gaps"
            return translate("SettingsDialog", "All but {}").format(", ".join(off))
        return ", ".join(on)

    def options(self):
        return list(self.spec.choices().values())


class _TextEditor(Editor):
    spec: TextField

    grows = True
    stacked = True

    def _make_widget(self):
        widget = QLineEdit()
        widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        widget.setMinimumWidth(TEXT_MIN_WIDTH)
        if self.spec.placeholder:
            widget.setPlaceholderText(self.spec.placeholder)
        return widget

    @property
    def changed(self):
        return self.widget.textChanged

    def set_value(self, value):
        self.widget.setText(str(value or ""))

    def value(self):
        return self.widget.text()

    def text_of(self, shown):
        return shown if isinstance(shown, str) and shown else None

    def means_default(self):
        # a file name has to come from somewhere, and the like
        return self.spec.blank_is_default and not self.widget.text().strip()

    def set_enabled(self, enabled):
        super().set_enabled(enabled)

        if self.spec.placeholder:
            # greyed out, an example of what could go here is indistinguishable
            # from a greyed out value that somebody put here
            self.widget.setPlaceholderText(self.spec.placeholder if enabled else "")


class _PathEditor(_TextEditor):
    spec: PathField

    def __init__(self, spec):
        super().__init__(spec)

        self.browse = icon_button(
            "browse-folder", translate("SettingsDialog", "Browse...")
        )
        self.browse.clicked.connect(self._browse)

    def parts(self):
        return [self.widget, self.browse]

    def _browse(self):
        typed = self.widget.text()

        if self.spec.start_dir is not None:
            start = self.spec.start_dir(typed)
        else:
            start = Path(typed) if typed else None

        folder = QFileDialog.getExistingDirectory(
            self.widget,
            self.spec.browse_title,
            str(start) if start is not None and start.is_dir() else "",
        )

        if folder:
            self.widget.setText(str(Path(folder)))


class _TextListEditor(Editor):
    spec: TextListField
    widget: TextList

    grows = True
    stacked = True

    def _make_widget(self):
        return TextList(self.spec.clean, self.spec.is_right, self.spec.wrong)

    @property
    def changed(self):
        return self.widget.changed

    def set_value(self, value):
        self.widget.set_value(str(value or ""))

    def value(self):
        return self.widget.value()


class _SpinEditor(Editor):
    spec: SpinField | FloatSpinField

    _spin_box = QSpinBox
    _number = int

    def __init__(self, spec):
        super().__init__(spec)

        self.suffix = QLabel(spec.suffix) if spec.suffix else None
        if self.suffix is not None:
            set_secondary(self.suffix)

    def _make_widget(self):
        widget = self._spin_box()
        widget.setMinimumWidth(SPIN_MIN_WIDTH)
        widget.setRange(self.spec.minimum, self.spec.maximum)
        widget.setSingleStep(self.spec.step)
        if self.spec.special_text is not None:
            widget.setSpecialValueText(self.spec.special_text)
        return widget

    def parts(self):
        return [self.widget, self.suffix] if self.suffix else [self.widget]

    @property
    def changed(self):
        return self.widget.valueChanged

    def set_value(self, value):
        self.widget.setValue(self._scaled(value))

    def value(self):
        if self.spec.scale == 1:
            return self.widget.value()
        return self.widget.value() / self.spec.scale

    def text_of(self, shown):
        shown = self._scaled(shown)
        if self.spec.special_text is not None and shown == self.spec.minimum:
            return self.spec.special_text
        number = self.widget.textFromValue(shown)
        return number if self.spec.suffix is None else f"{number} {self.spec.suffix}"

    def _scaled(self, value):
        """A stored value as the box shows it."""

        return self._number(round(value * self.spec.scale, 6))


class _FloatSpinEditor(_SpinEditor):
    spec: FloatSpinField
    _spin_box = QDoubleSpinBox
    _number = float

    def _make_widget(self):
        widget = super()._make_widget()
        widget.setDecimals(self.spec.decimals)
        return widget


class _CropEditor(Editor):
    def _make_widget(self):
        return QCompactCropPicker()

    @property
    def changed(self):
        return self.widget.value_changed

    def set_value(self, value):
        self.widget.value = value

    def value(self):
        return self.widget.value


class _ColorEditor(Editor):
    def _make_widget(self):
        return QCompactColorPicker()

    @property
    def changed(self):
        return self.widget.color_changed

    def set_value(self, value):
        self.widget.color = QColor(str(value)).getRgb()[:3]

    def value(self):
        return self.widget.color.name(QColor.NameFormat.HexRgb)


class _LanguageEditor(Editor):
    fills = True
    # Retired languages follow the current system default on save.
    preserve_original = False

    _box = None

    def _make_widget(self):
        widget = LanguageList()
        for language in LANGUAGES:
            widget.add_language_row(language)
        return widget

    def parts(self):
        # made once: the list goes with the box it was put in
        if self._box is None:
            self._box = RoundedBox(self.widget)
        return [self._box]

    @property
    def changed(self):
        return self.widget.currentItemChanged

    def set_value(self, value):
        self.widget.setValue(self.normalize(value))

    def value(self):
        return self.widget.value()

    def normalize(self, value):
        # one dropped in a later version, as a combo shows its first choice
        if any(language.code == value for language in LANGUAGES):
            return value
        return get_system_language()


class _KeymapEditor(Editor):
    fills = True

    widget: KeymapEditor

    def _make_widget(self):
        return KeymapEditor()

    @property
    def changed(self):
        return self.widget.bindings_changed

    def set_value(self, value):
        self.widget.set_overrides(value)

    def value(self):
        return self.widget.get_sparse_bindings()

    def count_found(self, text):
        return self.widget.count_matching(text)

    def show_found(self, text):
        self.widget.search(text)


class _ResolverPatternsEditor(Editor):
    fills = True

    def _make_widget(self):
        return ResolverPatternsList()

    @property
    def changed(self):
        return self.widget.changed

    def set_value(self, value):
        self.widget.set_rows(value)

    def value(self):
        return self.widget.rows_data()


EDITORS: dict[type[SettingField], type[Editor]] = {
    CheckboxField: _CheckboxEditor,
    ComboField: _ComboEditor,
    VideoDriverField: _VideoDriverEditor,
    FlagsField: _FlagsEditor,
    TextField: _TextEditor,
    PathField: _PathEditor,
    TextListField: _TextListEditor,
    SpinField: _SpinEditor,
    FloatSpinField: _FloatSpinEditor,
    CropField: _CropEditor,
    ColorField: _ColorEditor,
    LanguageField: _LanguageEditor,
    KeymapField: _KeymapEditor,
    ResolverPatternsField: _ResolverPatternsEditor,
}


def make_editor(spec: SettingField) -> Editor:
    return EDITORS[type(spec)](spec)
