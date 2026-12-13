"""Now Playing media controls tab with ambient artwork glow and live scrub preview."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from notchflow.services.media_service import MediaInfo, MediaService
from notchflow.services.system_service import SystemService, SystemStats
from notchflow.services.timer_service import format_seconds
from notchflow.ui.theme import draw_icon
from notchflow.ui.widgets import AudioVisualizer, IconButton, RoundedPixmapLabel


class MediaTab(QWidget):
    def __init__(
        self,
        media_service: MediaService,
        system_service: SystemService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._media = media_service
        self._system = system_service
        self._seeking = False
        self._vol_dragging = False
        self._duration = 0.0
        self._ambient_color: QColor | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 4, 12, 8)
        root.setSpacing(7)

        # Top row: Album art + metadata + visualizer
        top = QHBoxLayout()
        top.setSpacing(12)

        self.art = RoundedPixmapLabel(size=66, radius=13)
        top.addWidget(self.art)

        meta = QVBoxLayout()
        meta.setSpacing(4)
        meta.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(8)
        self.app_badge = QLabel("NO MEDIA")
        self.app_badge.setStyleSheet(
            "background: rgba(255,255,255,0.09); color: #9CA3AF; "
            "border: 1px solid rgba(255,255,255,0.08); "
            "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 700;"
        )
        badge_row.addWidget(self.app_badge)
        self.visualizer = AudioVisualizer(
            bar_count=6, color="#60A5FA", bar_width=3, gap=2, max_height=14
        )
        badge_row.addWidget(self.visualizer)
        badge_row.addStretch()
        meta.addLayout(badge_row)

        self.title_lbl = QLabel("Nothing Playing")
        self.title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #F9FAFB;")
        meta.addWidget(self.title_lbl)

        self.artist_lbl = QLabel("Play music in Spotify, Chrome, or Apple Music")
        self.artist_lbl.setStyleSheet("font-size: 12px; color: #9CA3AF;")
        meta.addWidget(self.artist_lbl)

        top.addLayout(meta, 1)
        root.addLayout(top)

        # Timeline seek bar
        seek_row = QHBoxLayout()
        seek_row.setSpacing(8)
        self.pos_lbl = QLabel("0:00")
        self.pos_lbl.setStyleSheet("font-size: 10px; color: #9CA3AF;")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderMoved.connect(self._on_seek_moved)
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        self.dur_lbl = QLabel("0:00")
        self.dur_lbl.setStyleSheet("font-size: 10px; color: #9CA3AF;")
        seek_row.addWidget(self.pos_lbl)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.dur_lbl)
        root.addLayout(seek_row)

        # Transport controls + quick volume
        controls_row = QHBoxLayout()
        controls_row.setSpacing(10)

        self.prev_btn = IconButton("prev", size=34, icon_size=15, tooltip="Previous Track")
        self.prev_btn.clicked.connect(self._media.prev_track)

        self.play_btn = QPushButton()
        self.play_btn.setFixedSize(36, 36)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setStyleSheet(
            """
            QPushButton {
                background: #FFFFFF;
                border: none;
                border-radius: 18px;
            }
            QPushButton:hover { background: #E5E7EB; }
            QPushButton:pressed { background: #D1D5DB; }
            """
        )
        self.play_btn.setIcon(draw_icon("play", "#090B10", 18))
        self.play_btn.clicked.connect(self._media.play_pause)

        self.next_btn = IconButton("next", size=34, icon_size=15, tooltip="Next Track")
        self.next_btn.clicked.connect(self._media.next_track)

        controls_row.addWidget(self.prev_btn)
        controls_row.addWidget(self.play_btn)
        controls_row.addWidget(self.next_btn)
        controls_row.addSpacing(12)

        self.mute_btn = IconButton(
            "volume", size=28, icon_size=14, bg="rgba(255,255,255,0.06)", tooltip="Mute / Unmute"
        )
        self.mute_btn.clicked.connect(self._system.toggle_mute)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(50)
        self.vol_slider.sliderPressed.connect(lambda: setattr(self, "_vol_dragging", True))
        self.vol_slider.sliderReleased.connect(self._on_vol_released)
        self.vol_slider.valueChanged.connect(self._on_vol_changed)
        self.vol_lbl = QLabel("50%")
        self.vol_lbl.setFixedWidth(34)
        self.vol_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.vol_lbl.setStyleSheet("font-size: 11px; color: #9CA3AF;")

        controls_row.addWidget(self.mute_btn)
        controls_row.addWidget(self.vol_slider, 1)
        controls_row.addWidget(self.vol_lbl)
        root.addLayout(controls_row)

        self._media.media_updated.connect(self.update_media)
        self._system.stats_updated.connect(self.update_system)

        self._vol_debounce = QTimer(self)
        self._vol_debounce.setSingleShot(True)
        self._vol_debounce.setInterval(55)
        self._vol_debounce.timeout.connect(
            lambda: self._system.set_volume(self.vol_slider.value())
        )

    def paintEvent(self, event: object) -> None:
        if self._ambient_color is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            grad = QRadialGradient(64, 54, 150)
            c1 = QColor(self._ambient_color)
            c1.setAlpha(48)
            c2 = QColor(self._ambient_color)
            c2.setAlpha(0)
            grad.setColorAt(0.0, c1)
            grad.setColorAt(1.0, c2)
            p.fillRect(self.rect(), grad)
        super().paintEvent(event)

    def set_accent(self, color: str) -> None:
        self.visualizer.set_color(color)

    def set_visualizer_style(self, style: str) -> None:
        self.visualizer.set_style(style)

    def update_media(self, info: MediaInfo) -> None:
        if not info.available:
            self.app_badge.setText("NO MEDIA")
            self.title_lbl.setText("Nothing Playing")
            self.artist_lbl.setText("Play music in Spotify, Chrome, or Apple Music")
            self.art.set_image_bytes(b"")
            self._ambient_color = None
            self.visualizer.set_active(False)
            self.play_btn.setIcon(draw_icon("play", "#090B10", 18))
            self.pos_lbl.setText("0:00")
            self.dur_lbl.setText("0:00")
            self._duration = 0.0
            if not self._seeking:
                self.seek_slider.setValue(0)
            self.update()
            return

        self.app_badge.setText((info.app_name or "MEDIA").upper()[:16])
        self.title_lbl.setText(self._elide(info.title, 38))
        self.artist_lbl.setText(self._elide(info.artist, 46))
        self.art.set_image_bytes(info.thumbnail_bytes)
        self._ambient_color = self.art.dominant_color
        self.visualizer.set_active(info.is_playing)
        self.play_btn.setIcon(draw_icon("pause" if info.is_playing else "play", "#090B10", 18))

        self._duration = info.duration_sec
        self.dur_lbl.setText(format_seconds(int(info.duration_sec)))
        if not self._seeking:
            self.pos_lbl.setText(format_seconds(int(info.position_sec)))
            if info.duration_sec > 0:
                ratio = max(0.0, min(1.0, info.position_sec / info.duration_sec))
                self.seek_slider.setValue(int(ratio * 1000))
            else:
                self.seek_slider.setValue(0)
        self.update()

    def update_system(self, stats: SystemStats) -> None:
        if not self._vol_dragging:
            self.vol_slider.blockSignals(True)
            self.vol_slider.setValue(stats.volume_percent)
            self.vol_slider.blockSignals(False)
            self.vol_lbl.setText("Mute" if stats.is_muted else f"{stats.volume_percent}%")
        self.mute_btn.set_icon("volume", "#FCA5A5" if stats.is_muted else "#F4F6FA")

    def _on_seek_moved(self, val: int) -> None:
        if self._duration > 0:
            preview = int((val / 1000.0) * self._duration)
            self.pos_lbl.setText(format_seconds(preview))

    def _on_seek_released(self) -> None:
        self._seeking = False
        if self._duration > 0:
            target = (self.seek_slider.value() / 1000.0) * self._duration
            self._media.seek(target)

    def _on_vol_changed(self, value: int) -> None:
        self.vol_lbl.setText(f"{value}%")
        if self._vol_dragging:
            self._vol_debounce.start()

    def _on_vol_released(self) -> None:
        self._vol_dragging = False
        self._system.set_volume(self.vol_slider.value())

    @staticmethod
    def _elide(text: str, limit: int) -> str:
        return text if len(text) <= limit else text[: limit - 1] + "…"
