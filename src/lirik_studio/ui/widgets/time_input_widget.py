"""Hem `DD:SS.s` (veya `SS:DD:SN.s`) hem de toplam `saniye` girişini birlikte sunan bileşen.

Kullanıcı ister `01:19.5` (dakika:saniye) kutusundan ister `79.51 sn` (toplam saniye)
kutusundan değer girebilir; iki kutu birbirini anında günceller.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QWidget

from lirik_studio.ui import strings_tr as S


def seconds_to_clock_text(seconds: float) -> str:
    """Saniyeyi `DD:SS.d` (1 saatten uzunsa `SS:DD:SN.d`) biçimine çevirir."""
    sec = max(0.0, float(seconds))
    total_tenths = round(sec * 100)
    hours, rem = divmod(total_tenths, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs = rem / 100.0
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:04.1f}"
    return f"{minutes:02d}:{secs:04.1f}"


def clock_text_to_seconds(text: str) -> float | None:
    """`SS:DD:SN.s`, `DD:SN.s` veya saf sayı metnini saniyeye çevirir."""
    cleaned = text.strip().replace(",", ".")
    if not cleaned:
        return None
    parts = cleaned.split(":")
    try:
        if len(parts) == 1:
            val = float(parts[0])
            return val if val >= 0 else None
        if len(parts) == 2:
            mins = int(parts[0])
            secs = float(parts[1])
            if mins < 0 or secs < 0:
                return None
            return mins * 60.0 + secs
        if len(parts) == 3:
            hrs = int(parts[0])
            mins = int(parts[1])
            secs = float(parts[2])
            if hrs < 0 or mins < 0 or secs < 0:
                return None
            return hrs * 3600.0 + mins * 60.0 + secs
    except ValueError:
        return None
    return None


class ClockTimeSpinBox(QDoubleSpinBox):
    """Değeri saniye olarak tutan ama ekranda `00:00.0` (`DD:SS.d`) gösteren kutu."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDecimals(2)
        self.setSingleStep(0.5)
        self.setRange(0.0, 36000.0)
        self.setToolTip(S.TIME_TOOLTIP_MMSS)
        self.setMinimumWidth(114)
        self.setStyleSheet(
            "font-weight: bold; color: #f8fafc; background-color: #0f172a; "
            "border: 1px solid #3b82f6; border-radius: 6px; padding: 4px 8px;"
        )

    def textFromValue(self, value: float) -> str:
        return seconds_to_clock_text(value)

    def valueFromText(self, text: str) -> float:
        parsed = clock_text_to_seconds(text)
        if parsed is None:
            return self.value()
        return max(self.minimum(), min(self.maximum(), parsed))

    def validate(self, text: str, pos: int) -> object:
        cleaned = text.strip()
        if not cleaned:
            return (QValidator.State.Intermediate, text, pos)
        allowed = set("0123456789:.,")
        if not all(ch in allowed for ch in cleaned):
            return (QValidator.State.Invalid, text, pos)
        if cleaned.endswith(":") or cleaned.endswith(".") or cleaned.endswith(","):
            return (QValidator.State.Intermediate, text, pos)
        parsed = clock_text_to_seconds(cleaned)
        if parsed is None:
            return (QValidator.State.Intermediate, text, pos)
        return (QValidator.State.Acceptable, text, pos)


class DualTimeInputWidget(QWidget):
    """Hem `00:00.0` (Dakika:Saniye) hem de `0.00 sn` (Toplam Saniye) kutusunu yan yana sunar."""

    valueChanged = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.clock_spin = ClockTimeSpinBox(self)
        self.seconds_spin = QDoubleSpinBox(self)
        self.seconds_spin.setRange(0.0, 36000.0)
        self.seconds_spin.setDecimals(2)
        self.seconds_spin.setSingleStep(0.5)
        self.seconds_spin.setSuffix(S.TIME_SUFFIX_SECONDS)
        self.seconds_spin.setToolTip(S.TIME_TOOLTIP_SEC)
        self.seconds_spin.setMinimumWidth(110)

        layout.addWidget(self.clock_spin)
        layout.addWidget(self.seconds_spin)

        self.clock_spin.valueChanged.connect(self._on_clock_changed)
        self.seconds_spin.valueChanged.connect(self._on_seconds_changed)

    def value(self) -> float:
        """Seçili zamanı saniye cinsinden döndürür."""
        return round(self.seconds_spin.value(), 2)

    def setValue(self, seconds: float) -> None:
        """Her iki kutunun değerini verilen saniyeye günceller."""
        clamped = max(self.seconds_spin.minimum(), min(self.seconds_spin.maximum(), float(seconds)))
        self._syncing = True
        try:
            self.clock_spin.setValue(clamped)
            self.seconds_spin.setValue(clamped)
        finally:
            self._syncing = False
        self.valueChanged.emit(round(clamped, 2))

    def setMaximum(self, max_seconds: float) -> None:
        max_v = max(0.1, float(max_seconds))
        self.clock_spin.setMaximum(max_v)
        self.seconds_spin.setMaximum(max_v)

    def maximum(self) -> float:
        return self.seconds_spin.maximum()

    def setRange(self, min_seconds: float, max_seconds: float) -> None:
        self.clock_spin.setRange(min_seconds, max_seconds)
        self.seconds_spin.setRange(min_seconds, max_seconds)

    def _on_clock_changed(self, val: float) -> None:
        if self._syncing:
            return
        self._syncing = True
        try:
            self.seconds_spin.setValue(val)
        finally:
            self._syncing = False
        self.valueChanged.emit(round(val, 2))

    def _on_seconds_changed(self, val: float) -> None:
        if self._syncing:
            return
        self._syncing = True
        try:
            self.clock_spin.setValue(val)
        finally:
            self._syncing = False
        self.valueChanged.emit(round(val, 2))
