"""Ana ekran (Hızlı Başlangıç): 6 büyük araç baloncuğunu gösterir (ANA-01).

Faz 1'de yalnızca MP3/Ses Kırpıcı & Birleştirici ve Video Kırpıcı & Birleştirici
baloncukları aktiftir; diğer modüller "Yakında" etiketiyle pasif gösterilir.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ui import strings_tr as S


@dataclass(frozen=True)
class BubbleSpec:
    module_key: str
    title: str
    description: str
    enabled: bool


BUBBLE_SPECS: tuple[BubbleSpec, ...] = (
    BubbleSpec("lyrics_sync", S.BUBBLE_LYRICS_TITLE, S.BUBBLE_LYRICS_DESC, True),
    BubbleSpec("studio", S.BUBBLE_STUDIO_TITLE, S.BUBBLE_STUDIO_DESC, True),
    BubbleSpec("subtitles", S.BUBBLE_SUBTITLES_TITLE, S.BUBBLE_SUBTITLES_DESC, True),
    BubbleSpec("audio_cutter", S.BUBBLE_AUDIO_CUTTER_TITLE, S.BUBBLE_AUDIO_CUTTER_DESC, True),
    BubbleSpec("video_cutter", S.BUBBLE_VIDEO_CUTTER_TITLE, S.BUBBLE_VIDEO_CUTTER_DESC, True),
    BubbleSpec("project", S.BUBBLE_PROJECTS_TITLE, S.BUBBLE_PROJECTS_DESC, True),
)


class BubbleCard(QFrame):
    """Tek bir modülü temsil eden tıklanabilir büyük kart bileşeni."""

    clicked = Signal(str)

    def __init__(self, spec: BubbleSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("BubbleCard")
        self.setMinimumSize(250, 130)
        if spec.enabled:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        is_featured = spec.module_key == "studio"
        border_color = "#a855f7" if is_featured else ("#3b82f6" if spec.enabled else "#334155")
        bg_color = "#1f1b38" if is_featured else ("#1e293b" if spec.enabled else "#141a26")
        self.setStyleSheet(
            f"""
            QFrame#BubbleCard {{
                background-color: {bg_color};
                border: 2px solid {border_color};
                border-radius: 14px;
                padding: 10px;
            }}
            QFrame#BubbleCard QLabel {{
                background-color: transparent;
            }}
            """
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        top_row = QHBoxLayout()

        title_lbl = QLabel(spec.title, self)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet(
            "font-size: 16px; font-weight: bold; color: #f8fafc; border: none;"
        )
        top_row.addWidget(title_lbl, stretch=1)

        if is_featured:
            badge_text = S.BADGE_POPULAR
            badge_bg = "#d97706"
        else:
            badge_text = S.BADGE_ACTIVE if spec.enabled else S.BADGE_SOON
            badge_bg = "#1d4ed8" if spec.enabled else "#475569"
        badge_lbl = QLabel(badge_text, self)
        badge_lbl.setStyleSheet(
            f"background-color: {badge_bg}; color: #ffffff; font-size: 11px; "
            "font-weight: bold; padding: 3px 9px; border-radius: 9px; border: none;"
        )
        top_row.addWidget(badge_lbl)
        layout.addLayout(top_row)

        desc_lbl = QLabel(spec.description, self)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px; border: none;")
        layout.addWidget(desc_lbl, stretch=1)

        open_btn = QPushButton(spec.title if spec.enabled else S.BADGE_SOON, self)
        open_btn.setEnabled(spec.enabled)
        open_btn.setCursor(
            Qt.CursorShape.PointingHandCursor if spec.enabled else Qt.CursorShape.ArrowCursor
        )
        open_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #2563eb;
                color: #ffffff;
                font-weight: bold;
                padding: 7px 10px;
                border-radius: 8px;
                border: none;
            }
            QPushButton:hover:enabled {
                background-color: #1d4ed8;
            }
            QPushButton:disabled {
                background-color: #334155;
                color: #94a3b8;
            }
            """
        )
        open_btn.clicked.connect(lambda: self.clicked.emit(self.spec.module_key))
        layout.addWidget(open_btn)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.spec.enabled and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.spec.module_key)
        super().mousePressEvent(event)


class HomeScreen(QWidget):
    """Uygulama açılışında 6 aracı 3x2 ızgarada gösteren ana ekran."""

    module_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cards: dict[str, BubbleCard] = {}

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(24, 14, 24, 20)
        root_layout.setSpacing(12)

        header_lbl = QLabel(S.APP_TITLE, self)
        header_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #f8fafc;")
        root_layout.addWidget(header_lbl)

        sub_lbl = QLabel(S.APP_SUBTITLE, self)
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setStyleSheet("font-size: 13px; color: #94a3b8;")
        root_layout.addWidget(sub_lbl)

        grid = QGridLayout()
        grid.setSpacing(14)
        for index, spec in enumerate(BUBBLE_SPECS):
            card = BubbleCard(spec, self)
            card.clicked.connect(self.module_selected.emit)
            self.cards[spec.module_key] = card
            row, col = divmod(index, 3)
            grid.addWidget(card, row, col)

        root_layout.addLayout(grid, stretch=1)
