"""Гра «Спіймай кота» на мапі Львова: логіка поля (board) і Qt-віджет (widget).

HexGameWidget імпортується ліниво, щоб ``hex_game.board`` можна було
використовувати й перевіряти без Qt.
"""
__all__ = ["HexGameWidget"]


def __getattr__(name: str):
    if name == "HexGameWidget":
        from src.app.ui.widgets.hex_game.widget import HexGameWidget
        return HexGameWidget
    raise AttributeError(name)
