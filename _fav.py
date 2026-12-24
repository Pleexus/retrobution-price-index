import sys
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication(sys.argv)
from app.ui.main_window import MainWindow

w = MainWindow()
w.show()
app.processEvents()

popups = []
orig_init = QMessageBox.__init__


def patched_init(self, *a, **k):
    orig_init(self, *a, **k)
    popups.append((self.windowTitle(), self.text()[:120]))


QMessageBox.__init__ = patched_init
QMessageBox.exec = lambda self: (popups.append(("EXEC", self.windowTitle())), 0)[1]

item = w.inventory_view._items[0]
card = w.inventory_view._cards[0]
# Click the favorite star on a grid card.
card._fav.click()
app.processEvents()
print("popups after card favorite click:", popups)

popups.clear()
w.toggle_favorite(item["id"], True)
app.processEvents()
print("popups after direct toggle_favorite:", popups)

# Details panel favorite
w.inventory_view.setSelected(item["id"])
w.show_item_details(item["id"])
app.processEvents()
popups.clear()
w.details_panel._fav.click()
app.processEvents()
print("popups after details favorite click:", popups)
print("DONE")