"""PySide6 if installed, otherwise PyQt5 — the manager only uses the API both share."""

try:
    from PySide6 import QtCore, QtGui, QtWidgets  # type: ignore
    Signal = QtCore.Signal
    QT_API = "PySide6"
    QAction = QtGui.QAction
except ImportError:
    from PyQt5 import QtCore, QtGui, QtWidgets  # type: ignore
    Signal = QtCore.pyqtSignal
    QT_API = "PyQt5"
    QAction = QtWidgets.QAction


def exec_app(app) -> int:
    return app.exec() if hasattr(app, "exec") else app.exec_()


def exec_dialog(dlg) -> int:
    return dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()
