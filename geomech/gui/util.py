"""Small Qt helpers shared by the panels."""
from __future__ import annotations

from PySide6.QtWidgets import QScrollArea, QWidget


def fit_scroll_width(scroll: QScrollArea, extra: int = 4) -> int:
    """Make a scroll area at least as wide as its content, so the input side of a panel is
    never cut off horizontally (the vertical scrollbar is still allowed). Call after the
    content widget is fully built; returns the width set."""
    inner = scroll.widget()
    width = inner.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 2 * scroll.frameWidth() + extra
    scroll.setMinimumWidth(width)
    return width


def default_window_size(w: QWidget, min_width: int = 1200, min_height: int = 720) -> tuple[int, int]:
    """Window size for a module: its own size hint, at least min_width x min_height, but
    never larger than the available screen area."""
    hint = w.sizeHint()
    width, height = max(min_width, hint.width()), max(min_height, hint.height())
    for scroll in w.findChildren(QScrollArea):       # show a scrolled input column in full when the screen allows
        inner = scroll.widget()
        if inner is not None:
            height = max(height, inner.sizeHint().height() + 80)
    screen = w.screen()
    if screen is not None:
        avail = screen.availableGeometry()
        width, height = min(width, avail.width() - 40), min(height, avail.height() - 80)
    return width, height


def fit_table_height(table, rows: int | None = None, row_height: int = 24) -> int:
    """Fix the height of a QTableWidget so that `rows` rows (default: all) are shown whole,
    without a vertical scrollbar when the table holds no more rows than that."""
    from PySide6.QtCore import Qt
    n = table.rowCount() if rows is None else rows
    from PySide6.QtWidgets import QHeaderView
    vh = table.verticalHeader()
    vh.setMinimumSectionSize(min(row_height, 16))           # the style's own minimum would win otherwise
    vh.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)   # rows keep exactly this height
    vh.setDefaultSectionSize(row_height)
    h = n * row_height + 2 * table.frameWidth() + 2
    if not table.horizontalHeader().isHidden():          # isVisible() is False until the window is shown
        h += table.horizontalHeader().sizeHint().height()
    if rows is None:
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setFixedHeight(h)
    return h


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def align_numeric_edits(root: QWidget, digits: int = 7) -> int:
    """Right-align every QLineEdit under `root` that holds a number, so columns of values
    line up, and give every narrow (width-capped) field room for `digits` characters so a
    small window squeezes the plot, not the numbers. Returns how many edits were aligned."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractSpinBox, QLineEdit
    n = 0
    for e in root.findChildren(QLineEdit):
        if isinstance(e.parent(), QAbstractSpinBox):
            continue
        if e.maximumWidth() < 10000:                     # a field sized for a number
            need = e.fontMetrics().horizontalAdvance("0" * digits) + 14
            e.setMinimumWidth(min(e.maximumWidth(), max(e.minimumWidth(), need)))
        if _is_number(e.text().strip()) and not (e.alignment() & Qt.AlignmentFlag.AlignRight):
            e.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            n += 1
    return n
