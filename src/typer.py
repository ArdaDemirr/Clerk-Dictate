import keyboard

def type_text(text: str):
    if text.strip():
        # delay=0.01 ile harflerin 10 milisaniye aralıklarla akmasını (streaming/daktilo efekti) sağlıyoruz.
        keyboard.write(text + " ", delay=0.01)