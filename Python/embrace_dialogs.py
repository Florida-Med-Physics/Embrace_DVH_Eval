"""Consistent placement and ownership for application dialogs."""
import tkinter as tk


def show_dialog(dialog, parent, *, width=None, height=None, focus=None):
    """Center on the owner's monitor and keep the modal above its owner."""
    owner=parent.winfo_toplevel()
    dialog.transient(owner)
    dialog.update_idletasks()
    width=width or dialog.winfo_reqwidth()
    height=height or dialog.winfo_reqheight()
    cx=owner.winfo_x()+owner.winfo_width()//2
    cy=owner.winfo_y()+owner.winfo_height()//2
    bounds=(owner.winfo_vrootx(),owner.winfo_vrooty(),
            owner.winfo_vrootwidth(),owner.winfo_vrootheight())
    try:
        import mss
        with mss.mss() as capture:
            for monitor in capture.monitors[1:]:
                left,top=monitor['left'],monitor['top']
                if left<=cx<left+monitor['width'] and top<=cy<top+monitor['height']:
                    bounds=(left,top,monitor['width'],monitor['height']);break
    except Exception:
        pass  # Native ownership and virtual-screen bounds still work.
    left,top,sw,sh=bounds
    width=min(width,max(1,sw-32));height=min(height,max(1,sh-80))
    x=max(left+16,min(cx-width//2,left+sw-width-16))
    y=max(top+40,min(cy-height//2,top+sh-height-40))
    # + followed by a negative coordinate is an absolute virtual-desktop
    # position; a bare minus would anchor to the right/bottom screen edge.
    dialog.geometry(f'{width}x{height}+{x}+{y}')
    previous=dialog.grab_current()
    def restore(event):
        if event.widget is dialog and previous is not None and previous is not dialog:
            try:
                if previous.winfo_exists():previous.grab_set();previous.lift()
            except tk.TclError:pass
    dialog.bind('<Destroy>',restore,add='+')
    dialog.deiconify()
    def activate():
        if not dialog.winfo_exists():return
        dialog.lift()
        dialog.grab_set()
        (focus or dialog).focus_force()
    dialog.after_idle(activate)
