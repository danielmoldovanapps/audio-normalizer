from pathlib import Path
import sys, tkinter as tk, gc, json
from tkinter import ttk
src=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(src))
import legal_ui
app=tk.Tk();app.geometry('700x550+80+60');app.update()
legal_ui.show_legal_dialog(app)
d=app._legal_window
app.update_idletasks();app.update()
gc.collect();app.update_idletasks();app.update()
entries=[]; addr_labels=[]; continue_buttons=[]; copy_buttons=[]
def walk(w):
    if isinstance(w,ttk.Entry): entries.append(w)
    if isinstance(w,ttk.Label):
        try:
            if w.cget('text') in {x['address'] for x in json.loads((src/'crypto-donations/addresses.json').read_text())}:addr_labels.append(w)
        except:pass
    if isinstance(w,ttk.Button):
        if w.cget('text')=='Continue to normalizer':continue_buttons.append(w)
        if w.cget('text')=='Copy address':copy_buttons.append(w)
    for child in w.winfo_children():walk(child)
walk(d)
addresses=[x['address'] for x in json.loads((src/'crypto-donations/addresses.json').read_text())]
assert len(entries)==len(addresses)==len(copy_buttons)==3,(len(entries),len(addresses),len(copy_buttons))
assert not addr_labels, 'Duplicate address label still present'
assert set(x.get() for x in entries)==set(addresses)
assert all('readonly' in x.state() for x in entries)
assert len(continue_buttons)==1
btn=continue_buttons[0]
print('geometry=',d.winfo_geometry(),'screen=',d.winfo_screenwidth(),d.winfo_screenheight(),'zoomed=',d.attributes('-zoomed'))
print('continue button',btn.winfo_rootx(),btn.winfo_rooty(),btn.winfo_width(),btn.winfo_height(),'visible?',btn.winfo_viewable())
assert btn.winfo_viewable()
assert 0<=btn.winfo_rooty() and btn.winfo_rooty()+btn.winfo_height()<=d.winfo_screenheight()+30
assert d.winfo_width()>=min(800,d.winfo_screenwidth())
# copy button test: each tab's button closure works for the matching address
for button,addr in zip(copy_buttons,addresses):
    button.invoke()
    assert d.clipboard_get()==addr
# Test UI closing on continue (no unseen modal blocker)
btn.invoke();app.update()
assert app._legal_window is None
app.destroy()
print('PASSED: 3 unique selectable wallet addresses, copying, maximized dialog, visible Continue button')
