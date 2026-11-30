"""Official institutional branding, bundled for offline use."""
from pathlib import Path
import tkinter as tk
from PIL import Image, ImageTk
LOGO=Path(__file__).resolve().parent/'assets'/'fpt-logo.png'

def brand_label(parent):
    with Image.open(LOGO) as source:
        image=source.copy();image.thumbnail((176,46),Image.Resampling.LANCZOS)
    photo=ImageTk.PhotoImage(image,master=parent)
    label=tk.Label(parent,image=photo,bg='white',padx=5,pady=3)
    label.image=photo
    return label
