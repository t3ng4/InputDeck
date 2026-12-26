from __future__ import annotations

from . import core

STYLE = """
QTabWidget::pane { border: 0; border-top: 1px solid palette(mid); }
QTabBar::tab { background: transparent; border: 0; border-bottom: 3px solid transparent;
               padding: 9px 18px 7px 14px; }
QTabBar::tab:selected { border-bottom-color: palette(highlight); font-weight: 600; }
QTabBar::tab:hover:!selected { border-bottom-color: palette(mid); }

QPushButton { background: palette(button); color: palette(button-text); border: 1px solid palette(mid);
              border-radius: 6px; padding: 6px 12px; min-height: 18px; }
QPushButton:hover { border-color: palette(highlight); }
QPushButton:pressed { background: palette(mid); }
QToolButton { background: palette(button); color: palette(button-text); border: 1px solid palette(mid);
              border-radius: 6px; padding: 6px 22px 6px 12px; min-height: 18px; }
QToolButton:hover { border-color: palette(highlight); }
QToolButton:focus { border: 2px solid palette(highlight); padding: 5px 21px 5px 11px; }
QToolButton::menu-indicator { subcontrol-position: right center; subcontrol-origin: border; right: 7px; }
QPushButton:focus { border: 2px solid palette(highlight); padding: 5px 11px; }
QPushButton:disabled { color: palette(placeholder-text); border-color: palette(mid); }
QPushButton#primary { background: palette(highlight); color: palette(highlighted-text);
                      border-color: palette(highlight); font-weight: 600; }
QPushButton#primary:focus { border-color: palette(button-text); }

QListWidget, QTableWidget, QPlainTextEdit { background: palette(base); border: 1px solid palette(mid);
                                            border-radius: 8px; }
QListWidget { padding: 4px; }
QListWidget::item { border-radius: 6px; padding: 7px 6px; }
QListWidget::item:selected { background: palette(highlight); color: palette(highlighted-text); }
QTableWidget::item { padding: 0 8px; }
QHeaderView::section { background: palette(base); border: 0; border-bottom: 1px solid palette(mid);
                       padding: 7px 8px; font-weight: 600; }

QLabel#status { background: palette(base); border: 1px solid palette(mid); border-radius: 8px;
                padding: 8px 12px; }
QLabel#heading { font-weight: 600; }
"""
ROW_HEIGHT = 40


def apply_theme(app) -> None:
    app.setStyleSheet(STYLE)


def keycap_delegate(parent):
    from PyQt6.QtWidgets import QStyledItemDelegate

    pad, gap, plus, height = 9, 5, 14, 26

    class KeyCapDelegate(QStyledItemDelegate):
        @staticmethod
        def _widths(metrics, names):
            return [max(height, metrics.horizontalAdvance(core.key_label(n)) + 2 * pad) for n in names]

        def paint(self, painter, option, index) -> None:
            names = core.cap_names(str(index.data() or ""))
            if not names:
                super().paint(painter, option, index)
                return
            from PyQt6.QtCore import QRectF, Qt
            from PyQt6.QtGui import QFontMetrics, QPainter, QPalette, QPen
            from PyQt6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            opt.text = ""
            style = opt.widget.style() if opt.widget else QApplication.style()
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

            colors = opt.palette
            text = colors.color(QPalette.ColorRole.ButtonText)
            selected = bool(opt.state & QStyle.StateFlag.State_Selected)
            joiner = colors.color(QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text)
            painter.save()
            painter.setClipRect(opt.rect)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setFont(opt.font)
            x = opt.rect.x() + 8
            top = opt.rect.y() + (opt.rect.height() - height) / 2
            for i, (name, width) in enumerate(zip(names, self._widths(QFontMetrics(opt.font), names))):
                if i:
                    painter.setPen(joiner)
                    painter.drawText(QRectF(x, top, plus, height), Qt.AlignmentFlag.AlignCenter, "+")
                    x += plus + gap
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(colors.color(QPalette.ColorRole.Shadow))
                painter.drawRoundedRect(QRectF(x, top + 2, width, height), 5, 5)
                painter.setBrush(colors.color(QPalette.ColorRole.Button))
                painter.setPen(QPen(colors.color(QPalette.ColorRole.Mid), 1))
                painter.drawRoundedRect(QRectF(x + 0.5, top + 0.5, width - 1, height - 2), 5, 5)
                painter.setPen(text)
                painter.drawText(QRectF(x, top, width, height - 1), Qt.AlignmentFlag.AlignCenter,
                                 core.key_label(name))
                x += width + gap
            painter.restore()

        def sizeHint(self, option, index):
            names = core.cap_names(str(index.data() or ""))
            if not names:
                return super().sizeHint(option, index)
            from PyQt6.QtCore import QSize
            from PyQt6.QtGui import QFontMetrics
            widths = self._widths(QFontMetrics(option.font), names)
            return QSize(sum(widths) + (len(names) - 1) * (plus + 2 * gap) + 16, ROW_HEIGHT)

    return KeyCapDelegate(parent)
