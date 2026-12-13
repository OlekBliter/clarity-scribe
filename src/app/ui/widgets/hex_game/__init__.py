"""The "Catch the Cat" game on the Lviv map: board logic (board) and Qt widget (widget).

HexGameWidget is imported lazily so ``hex_game.board`` can be used and tested
without Qt.
"""
__all__ = ["HexGameWidget"]


def __getattr__(name: str):
    if name == "HexGameWidget":
        from src.app.ui.widgets.hex_game.widget import HexGameWidget
        return HexGameWidget
    raise AttributeError(name)
