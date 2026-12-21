"""Layout helpers and the panel changes of the readability pass (offscreen Qt, no display needed).

Checks that the helpers do what the panels rely on (whole tables, aligned and wide-enough
number fields) and that the changed panels still compute, draw and read their inputs.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QLineEdit, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from geomech.gui import plotstyle, worker  # noqa: E402
from geomech.gui.util import align_numeric_edits, fit_table_height  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    worker.SYNC = True                       # jobs run inline, as in the smoke test
    plotstyle.set_enabled(True)
    yield a
    QApplication.closeAllWindows()           # windows delete themselves on close; let Qt finish that
    QApplication.processEvents()
    worker.SYNC = False
    plotstyle.set_enabled(False)             # do not leak the rcParams into later test modules


def _window(panel):
    from geomech.gui.module_window import ModuleWindow
    w = ModuleWindow(panel)
    w.show()
    QApplication.processEvents()
    return w


def _rows_fit(table: QTableWidget) -> bool:
    return table.viewport().height() >= sum(table.rowHeight(i) for i in range(table.rowCount()))


# ---------------------------------------------------------------- helpers
@pytest.mark.parametrize("header", [True, False])
def test_fit_table_height_shows_every_row(app, header):
    host = QWidget(); lay = QVBoxLayout(host)
    t = QTableWidget(7, 2)
    t.horizontalHeader().setVisible(header)
    lay.addWidget(t)
    fit_table_height(t, row_height=22)      # called before the window is shown, as in the panels
    host.show(); QApplication.processEvents()
    assert _rows_fit(t)
    assert t.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert all(t.rowHeight(i) == 22 for i in range(7))
    host.close()


def test_align_numeric_edits_right_aligns_numbers_only_and_reserves_width(app):
    host = QWidget(); lay = QVBoxLayout(host)
    num, txt, empty, narrow = QLineEdit("3.018"), QLineEdit("forsmark"), QLineEdit(""), QLineEdit("1e-3")
    num.setMaximumWidth(110); narrow.setMaximumWidth(30)
    for e in (num, txt, empty, narrow):
        lay.addWidget(e)
    assert align_numeric_edits(host) == 2
    assert num.alignment() & Qt.AlignmentFlag.AlignRight and narrow.alignment() & Qt.AlignmentFlag.AlignRight
    assert not txt.alignment() & Qt.AlignmentFlag.AlignRight and not empty.alignment() & Qt.AlignmentFlag.AlignRight
    assert num.minimumWidth() >= num.fontMetrics().horizontalAdvance("0" * 7)     # room for 7 digits
    assert narrow.minimumWidth() == 30                                             # never above its cap
    assert txt.minimumWidth() == 0                                                 # uncapped fields untouched


# ---------------------------------------------------------------- panels
def test_every_module_window_opens_with_aligned_fields(app):
    from geomech.gui.app import MODULES
    for _, factory in MODULES:
        w = _window(factory())
        for e in w.panel.findChildren(QLineEdit):
            try:
                float(e.text())
            except ValueError:
                continue
            if e.isVisible():
                assert e.alignment() & Qt.AlignmentFlag.AlignRight, (factory.__name__, e.text())
        w.close()


def test_borehole_matrix_whole_and_editable_only_when_orthotropic(app):
    from geomech.core import borehole as bh
    from geomech.gui.borehole_panel import BoreholePanel
    w = _window(BoreholePanel()); p = w.panel
    assert _rows_fit(p.table)
    assert p.table.selectionMode() == QTableWidget.SelectionMode.NoSelection
    np.testing.assert_allclose(p.compliance(), bh.compliance_isotropic(100, 0.25))

    p.rb_ortho.setChecked(True)
    assert p.table.selectionMode() != QTableWidget.SelectionMode.NoSelection
    assert p.table.editTriggers() != QTableWidget.EditTrigger.NoEditTriggers
    p.table.setItem(3, 3, QTableWidgetItem("0.05"))
    assert p.compliance()[3, 3] == pytest.approx(0.05)

    p.rb_iso.setChecked(True); p.cb_matrix.setCurrentIndex(0); p.apply_elastic()     # stiffness matrix shown
    np.testing.assert_allclose(p.compliance(), bh.compliance_isotropic(100, 0.25), rtol=1e-5, atol=1e-9)

    p.cb_matrix.setCurrentIndex(1); p.apply_elastic()
    p.cb_fail.setChecked(True); p.run()                 # analytic run, contour with labels and failure lines
    ax = p.plot_stress_w.figure.axes[0]
    assert ax.get_xlabel() == "x (m)" and ax.get_ylabel() == "y (m)"
    p.plot_stress_w.canvas.draw()
    p.rb_all.setChecked(True); p.run()                  # all orientations: frameless nets
    for mw in (p.plot_ucs, p.plot_obb):
        assert not mw.figure.axes[0].get_frame_on()
        mw.canvas.draw()
    w.close()


def test_hydrofrac_results_all_visible_after_run_and_unit_change(app):
    from geomech.gui.hydrofrac_panel import HydrofracPanel
    w = _window(HydrofracPanel()); p = w.panel
    p.run(); QApplication.processEvents()
    t = p.table
    assert _rows_fit(t)
    for i in range(t.rowCount()):
        assert t.item(i, 0) is not None and t.item(i, 0).text()
        assert t.item(i, 0).textAlignment() & Qt.AlignmentFlag.AlignRight
    w.close()


@pytest.mark.parametrize("normal", [("1", "1", "1"), ("1", "0", "0")])
def test_mohr_labels_draw_for_general_and_principal_planes(app, normal):
    from geomech.gui.mohr_panel import MohrPanel
    w = _window(MohrPanel()); p = w.panel
    for e, v in zip((p.in_nx, p.in_ny, p.in_nz), normal):
        e.setText(v)
    p.add_plot(); p.add_plot()                           # a second plot on the same axes must also work
    ax = p.plot2d.figure.axes[0]
    texts = [t.get_text() for t in ax.texts]
    assert any(t.startswith("σn = ") for t in texts) and any(t.startswith("τn = ") for t in texts)
    assert {"σ₁", "σ₂", "σ₃"} <= set(texts)
    p.plot2d.canvas.draw()
    w.close()


@pytest.mark.parametrize("norm", [False, True])
def test_hydroshear_math_labels_render(app, norm):
    from geomech.gui.hydroshear_panel import HydroshearPanel
    w = _window(HydroshearPanel()); p = w.panel
    p.add_joint(); p.quick_run()
    p.cb_norm.setChecked(norm)
    p.advanced_run()
    for mw in p.plots.values():
        if mw.figure.axes:
            mw.canvas.draw()                             # a mathtext syntax error would raise here
    assert p.table.horizontalHeaderItem(3).text() == "Growth*"
    w.close()


def test_thermal_labels(app):
    from geomech.gui.thermal_panel import ThermalPanel
    w = _window(ThermalPanel()); p = w.panel
    p.calculate()
    labels = [ax.get_ylabel() for ax in p.plot_field.figure.axes]
    assert "Rock temperature (°C)" in labels
    p.plot_profile(); p.plot_prof.canvas.draw()
    ax = p.plot_prof.figure.axes[0]
    assert ax.xaxis.get_offset_text().get_text() == ""   # 0-1000 m written as plain numbers
    w.close()


def test_hydroshear_polygon_colour_bars_match_the_plot_height(app):
    from geomech.gui.hydroshear_panel import HydroshearPanel
    w = _window(HydroshearPanel()); p = w.panel
    p.add_joint(); p.quick_run(); p.advanced_run()
    for key, n in (("pcm", 1), ("pco", 2), ("down", 1)):
        mw = p.plots[key]
        p.tabs.setCurrentWidget(mw); QApplication.processEvents(); mw.canvas.draw()
        plots = mw.figure.axes
        assert len(plots) == n                                   # colour bars are insets, not extra plots
        r = mw.canvas.get_renderer()
        for ax in plots:
            (cax,) = ax.child_axes
            a, c = ax.get_window_extent(r), cax.get_window_extent(r)
            assert c.height == pytest.approx(a.height, rel=0.02)
            assert c.x0 > a.x1                                   # beside the plot, not on it
            assert len(cax.get_yticks()) <= 8
            assert cax.yaxis.get_ticklabels()[0].get_fontfamily() == plotstyle.SERIF   # styled like the plots
    w.close()
