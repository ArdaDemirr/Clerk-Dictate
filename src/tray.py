import pystray
from PIL import Image, ImageDraw

def create_icon(color="green"):
    img = Image.new("RGB", (64, 64), "white")
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), fill=color)
    return img

def build_tray(on_stop, get_hotkey_text=None, on_change_hotkey=None):
    menu_items = []
    if get_hotkey_text and on_change_hotkey:
        # pystray, text argümanı olarak bir fonksiyon kabul edip dinamik yapabilir
        menu_items.append(pystray.MenuItem(lambda item: get_hotkey_text(), on_change_hotkey))
    
    menu_items.append(pystray.MenuItem("Durdur", lambda icon, item: on_stop(icon)))
    
    icon = pystray.Icon(
        "clerk-dictate",
        create_icon("gray"),
        "Clerk Dictate",
        menu=pystray.Menu(*menu_items),
    )
    return icon