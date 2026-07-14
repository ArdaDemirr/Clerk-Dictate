import pystray
from PIL import Image, ImageDraw

def create_icon(color="green"):
    img = Image.new("RGB", (64, 64), "white")
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), fill=color)
    return img

def build_tray(on_stop):
    icon = pystray.Icon(
        "clerk-dictate",
        create_icon("gray"),
        "Clerk Dictate",
        menu=pystray.Menu(
            pystray.MenuItem("Durdur", lambda: on_stop(icon))
        ),
    )
    return icon