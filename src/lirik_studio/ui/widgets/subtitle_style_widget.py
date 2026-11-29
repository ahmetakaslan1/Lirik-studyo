"""Dinamik altyazı stili düzenleme bileşeni (`SubtitleStyleWidget`).

Yazı tipi (yerleşik Noto fontları + kullanıcının eklediği `.ttf/.otf`), boyut,
yazı rengi, dış çizgi rengi/kalınlığı, gölge, arka plan kutusu + saydamlık yüzdesi,
konum (alt/orta/üst) ve yumuşak giriş-çıkış (fade) ayarlarını arayüzden sunar (ALT-02).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.formats.ass import (
    SubtitleStyle,
    extract_box_rgb_and_opacity,
    make_box_color_hex,
)
from lirik_studio.modules.subtitles import list_available_font_families
from lirik_studio.ui import strings_tr as S


class SubtitleStyleWidget(QGroupBox):
    """Altyazı stilini dinamik olarak düzenleyen ve `SubtitleStyle` döndüren grup kutusu."""

    style_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(S.SUB_STYLE_GROUP_TITLE, parent)
        self._primary_color = "#FFFFFF"
        self._outline_color = "#000000"
        self._box_rgb = "#000000"
        self._custom_font_files: list[Path] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        layout.setContentsMargins(8, 12, 8, 8)

        # 1. Satır: Yazı tipi + Özel font ekle
        row1a = QHBoxLayout()
        row1a.addWidget(QLabel(S.SUB_LBL_FONT, self))
        self.combo_font = QComboBox(self)
        self.combo_font.addItems(list_available_font_families())
        row1a.addWidget(self.combo_font, stretch=1)
        self.btn_add_font = QPushButton(S.SUB_BTN_ADD_FONT, self)
        row1a.addWidget(self.btn_add_font)
        layout.addLayout(row1a)

        # 2. Satır: Boyut, Konum, Kenar boşluğu
        row1b = QHBoxLayout()
        row1b.addWidget(QLabel(S.SUB_LBL_FONT_SIZE, self))
        self.spin_font_size = QSpinBox(self)
        self.spin_font_size.setRange(14, 140)
        self.spin_font_size.setValue(48)
        row1b.addWidget(self.spin_font_size)

        row1b.addWidget(QLabel(S.SUB_LBL_POSITION, self))
        self.combo_position = QComboBox(self)
        self.combo_position.addItem(S.SUB_POS_BOTTOM, "bottom")
        self.combo_position.addItem(S.SUB_POS_MIDDLE, "middle")
        self.combo_position.addItem(S.SUB_POS_TOP, "top")
        row1b.addWidget(self.combo_position)

        row1b.addWidget(QLabel(S.SUB_LBL_MARGIN_V, self))
        self.spin_margin_v = QSpinBox(self)
        self.spin_margin_v.setRange(10, 400)
        self.spin_margin_v.setValue(60)
        row1b.addWidget(self.spin_margin_v)
        row1b.addStretch(1)
        layout.addLayout(row1b)

        # 3. Satır: Yazı rengi, Çizgi rengi
        row2a = QHBoxLayout()
        self.btn_primary_color = QPushButton(S.SUB_BTN_PRIMARY_COLOR, self)
        row2a.addWidget(self.btn_primary_color)
        self.btn_outline_color = QPushButton(S.SUB_BTN_OUTLINE_COLOR, self)
        row2a.addWidget(self.btn_outline_color)
        row2a.addStretch(1)
        layout.addLayout(row2a)

        # 4. Satır: Çizgi kalınlığı, Gölge
        row2b = QHBoxLayout()
        row2b.addWidget(QLabel(S.SUB_LBL_OUTLINE_WIDTH, self))
        self.spin_outline_width = QSpinBox(self)
        self.spin_outline_width.setRange(0, 12)
        self.spin_outline_width.setValue(2)
        row2b.addWidget(self.spin_outline_width)

        row2b.addSpacing(8)
        row2b.addWidget(QLabel(S.SUB_LBL_SHADOW, self))
        self.spin_shadow = QSpinBox(self)
        self.spin_shadow.setRange(0, 10)
        self.spin_shadow.setValue(0)
        row2b.addWidget(self.spin_shadow)
        row2b.addStretch(1)
        layout.addLayout(row2b)

        # 5. Satır: Arka plan kutusu, Kutu rengi, Saydamlık
        row3 = QHBoxLayout()
        self.chk_box = QCheckBox(S.SUB_CHK_BOX, self)
        row3.addWidget(self.chk_box)

        self.btn_box_color = QPushButton(S.SUB_BTN_BOX_COLOR, self)
        row3.addWidget(self.btn_box_color)
        row3.addStretch(1)
        layout.addLayout(row3)

        row3b = QHBoxLayout()
        row3b.addWidget(QLabel(S.SUB_LBL_BOX_OPACITY, self))
        self.slider_box_opacity = QSlider(Qt.Orientation.Horizontal, self)
        self.slider_box_opacity.setRange(0, 100)
        self.slider_box_opacity.setValue(50)
        self.slider_box_opacity.setMaximumWidth(140)
        row3b.addWidget(self.slider_box_opacity)
        self.lbl_box_opacity_val = QLabel("50%", self)
        row3b.addWidget(self.lbl_box_opacity_val)
        row3b.addStretch(1)
        layout.addLayout(row3b)

        # 6. Satır: Fade-in / Fade-out
        row4 = QHBoxLayout()
        row4.addWidget(QLabel(S.SUB_LBL_FADE_IN, self))
        self.spin_fade_in = QSpinBox(self)
        self.spin_fade_in.setRange(0, 3000)
        self.spin_fade_in.setSingleStep(50)
        self.spin_fade_in.setValue(200)
        row4.addWidget(self.spin_fade_in)

        row4.addWidget(QLabel(S.SUB_LBL_FADE_OUT, self))
        self.spin_fade_out = QSpinBox(self)
        self.spin_fade_out.setRange(0, 3000)
        self.spin_fade_out.setSingleStep(50)
        self.spin_fade_out.setValue(200)
        row4.addWidget(self.spin_fade_out)
        row4.addStretch(1)
        layout.addLayout(row4)

        self._update_color_swatches()

        self.btn_add_font.clicked.connect(self._on_add_custom_font)
        self.btn_primary_color.clicked.connect(self._pick_primary_color)
        self.btn_outline_color.clicked.connect(self._pick_outline_color)
        self.btn_box_color.clicked.connect(self._pick_box_color)
        self.slider_box_opacity.valueChanged.connect(self._on_opacity_changed)

        for signal in (
            self.combo_font.currentTextChanged,
            self.spin_font_size.valueChanged,
            self.combo_position.currentIndexChanged,
            self.spin_margin_v.valueChanged,
            self.spin_outline_width.valueChanged,
            self.spin_shadow.valueChanged,
            self.chk_box.toggled,
            self.spin_fade_in.valueChanged,
            self.spin_fade_out.valueChanged,
        ):
            signal.connect(lambda *_a: self.style_changed.emit())

    def custom_font_files(self) -> list[Path]:
        """Kullanıcının arayüzden eklediği özel `.ttf/.otf` dosya yollarını döndürür."""
        return list(self._custom_font_files)

    def current_style(self) -> SubtitleStyle:
        """Arayüzdeki anlık seçimlerden `SubtitleStyle` nesnesi üretir."""
        pos_data = self.combo_position.currentData() or "bottom"
        box_hex = make_box_color_hex(self._box_rgb, self.slider_box_opacity.value())
        return SubtitleStyle(
            id="default",
            font_family=self.combo_font.currentText(),
            font_size=self.spin_font_size.value(),
            primary_color=self._primary_color,
            outline_color=self._outline_color,
            outline_width=self.spin_outline_width.value(),
            shadow=self.spin_shadow.value(),
            box_enabled=self.chk_box.isChecked(),
            box_color=box_hex,
            position=str(pos_data),
            margin_v=self.spin_margin_v.value(),
            fade_in_ms=self.spin_fade_in.value(),
            fade_out_ms=self.spin_fade_out.value(),
        )

    def apply_style(self, style: SubtitleStyle) -> None:
        """Verilen `SubtitleStyle` nesnesini arayüz kontrollerine yükler."""
        idx_font = self.combo_font.findText(style.font_family)
        if idx_font >= 0:
            self.combo_font.setCurrentIndex(idx_font)
        else:
            self.combo_font.addItem(style.font_family)
            self.combo_font.setCurrentText(style.font_family)

        self.spin_font_size.setValue(style.font_size)
        self._primary_color = style.primary_color
        self._outline_color = style.outline_color
        self.spin_outline_width.setValue(style.outline_width)
        self.spin_shadow.setValue(style.shadow)
        self.chk_box.setChecked(style.box_enabled)
        self._box_rgb, opacity_pct = extract_box_rgb_and_opacity(style.box_color)
        self.slider_box_opacity.setValue(opacity_pct)
        idx_pos = self.combo_position.findData(style.position)
        if idx_pos >= 0:
            self.combo_position.setCurrentIndex(idx_pos)
        self.spin_margin_v.setValue(style.margin_v)
        self.spin_fade_in.setValue(style.fade_in_ms)
        self.spin_fade_out.setValue(style.fade_out_ms)
        self._update_color_swatches()

    def _on_add_custom_font(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.SUB_BTN_ADD_FONT, "", S.SUB_FONT_FILTER)
        if not file_str:
            return
        font_path = Path(file_str)
        if font_path not in self._custom_font_files:
            self._custom_font_files.append(font_path)
        families = list_available_font_families(self._custom_font_files)
        self.combo_font.clear()
        self.combo_font.addItems(families)
        self.combo_font.setCurrentText(families[-1])

    def _pick_primary_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._primary_color), self, S.SUB_BTN_PRIMARY_COLOR)
        if col.isValid():
            self._primary_color = col.name().upper()
            self._update_color_swatches()
            self.style_changed.emit()

    def _pick_outline_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._outline_color), self, S.SUB_BTN_OUTLINE_COLOR)
        if col.isValid():
            self._outline_color = col.name().upper()
            self._update_color_swatches()
            self.style_changed.emit()

    def _pick_box_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._box_rgb), self, S.SUB_BTN_BOX_COLOR)
        if col.isValid():
            self._box_rgb = col.name().upper()
            self._update_color_swatches()
            self.style_changed.emit()

    def _on_opacity_changed(self, value: int) -> None:
        self.lbl_box_opacity_val.setText(f"{value}%")
        self.style_changed.emit()

    def _update_color_swatches(self) -> None:
        self.btn_primary_color.setText(f"{S.SUB_BTN_PRIMARY_COLOR} ({self._primary_color})")
        self.btn_outline_color.setText(f"{S.SUB_BTN_OUTLINE_COLOR} ({self._outline_color})")
        self.btn_box_color.setText(f"{S.SUB_BTN_BOX_COLOR} ({self._box_rgb})")
