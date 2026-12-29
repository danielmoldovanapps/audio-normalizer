# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Daniel Moldovan aka [RO]Daniel
# Contact: rodanielapps@yahoo.com
"""Informational GPL notice and voluntary support, using standard Tk only."""
from pathlib import Path
import json, os, subprocess, shutil, tkinter as tk, webbrowser
from tkinter import ttk, scrolledtext, messagebox
from app_paths import app_config_dir

HERE=Path(__file__).resolve().parent
AUTHOR='Daniel Moldovan aka [RO]Daniel'
EMAIL='rodanielapps@yahoo.com'
DONATE_URL='https://www.paypal.me/danielmoldovanapps'
NOTICE_ID='GPL-3.0-only-Daniel-Moldovan-2026'

def notice_path():
    return app_config_dir()/'license-notice.json'

def notice_seen():
    try:return json.loads(notice_path().read_text()).get('notice')==NOTICE_ID
    except (OSError,ValueError):return False

def mark_notice_seen():
    path=notice_path();path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'notice':NOTICE_ID}))

def open_external(url,parent):
    """Open a user-chosen link; never submit payments or email messages."""
    if os.environ.get('FLATPAK_ID'):
        try:
            # The desktop portal opens the link in the host's chosen handler.
            import ctypes,ctypes.util
            gio=ctypes.CDLL(ctypes.util.find_library('gio-2.0') or 'libgio-2.0.so.0')
            glib=ctypes.CDLL(ctypes.util.find_library('glib-2.0') or 'libglib-2.0.so.0')
            gio.g_dbus_proxy_new_for_bus_sync.restype=ctypes.c_void_p
            gio.g_dbus_proxy_new_for_bus_sync.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p,ctypes.c_char_p,ctypes.c_void_p,ctypes.c_void_p]
            proxy=gio.g_dbus_proxy_new_for_bus_sync(2,0,None,b'org.freedesktop.portal.Desktop',b'/org/freedesktop/portal/desktop',b'org.freedesktop.portal.OpenURI',None,None)
            if proxy:
                glib.g_variant_parse.restype=ctypes.c_void_p
                glib.g_variant_parse.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
                safe=url.replace('\\','\\\\').replace("'","\\'")
                args=glib.g_variant_parse(None,("('', '"+safe+"', @a{sv} {})").encode(),None,None,None)
                gio.g_dbus_proxy_call_sync.restype=ctypes.c_void_p
                gio.g_dbus_proxy_call_sync.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p]
                reply=gio.g_dbus_proxy_call_sync(proxy,b'OpenURI',args,0,5000,None,None)
                gio.g_object_unref.argtypes=[ctypes.c_void_p];gio.g_object_unref(proxy)
                if reply:
                    glib.g_variant_unref.argtypes=[ctypes.c_void_p];glib.g_variant_unref(reply)
                    return
        except Exception:pass
    try:
        opener=shutil.which('xdg-open')
        if opener:
            env=dict(os.environ)
            for key in ('PYTHONHOME','PYTHONPATH','TCL_LIBRARY','TK_LIBRARY','LD_LIBRARY_PATH'):env.pop(key,None)
            if env.get('AUDIO_NORMALIZER_SYSTEM_PATH'):env['PATH']=env['AUDIO_NORMALIZER_SYSTEM_PATH']
            subprocess.Popen([opener,url],env=env);return
        if webbrowser.open(url):return
    except OSError:pass
    messagebox.showinfo('Open link', 'Open this address in your browser or mail app:\n'+url,parent=parent)

def first_launch_legal(app):
    if not notice_seen():show_legal_dialog(app)

def show_legal_dialog(app):
    existing=getattr(app,'_legal_window',None)
    if existing is not None and existing.winfo_exists():existing.lift();return
    dialog=tk.Toplevel(app);app._legal_window=dialog
    dialog.title('Audio Normalizer — About, License & Donate')
    # Do not make this a transient window: KDE and several X11 window managers
    # refuse to maximize transient dialogs. The modal grab below still ensures
    # that the user finishes the notice before returning to the processor.
    dialog.minsize(560,420)
    screen_w = dialog.winfo_screenwidth()
    screen_h = dialog.winfo_screenheight()
    # Fallback for window managers that ignore the EWMH maximize request.
    dialog.geometry(f'{screen_w}x{screen_h}+0+0')
    try:
        dialog.attributes('-zoomed', True)
    except tk.TclError:
        pass
    dialog.grab_set()
    frame=ttk.Frame(dialog,padding=16);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Audio Normalizer',font=('TkDefaultFont',19,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Designed by '+AUTHOR,font=('TkDefaultFont',11,'bold')).pack(anchor='w',pady=(4,0))
    ttk.Label(frame,text='Copyright © 2026 '+AUTHOR).pack(anchor='w')
    ttk.Button(frame,text=EMAIL,command=lambda:open_external('mailto:'+EMAIL,dialog)).pack(anchor='w',pady=(3,9))
    tabs=ttk.Notebook(frame);tabs.pack(fill='both',expand=True)
    about=ttk.Frame(tabs,padding=14);tabs.add(about,text='About & Donate')
    ttk.Label(about,text='GNU General Public License, version 3 only (GPL-3.0-only)',font=('TkDefaultFont',10,'bold'),wraplength=650).pack(anchor='w')
    ttk.Label(about,text='This is free software. You may copy, modify and redistribute it under GPLv3. Preserve copyright/license notices and provide corresponding source when required. This software comes without warranty.',wraplength=650).pack(anchor='w',pady=(8,12))
    ttk.Label(about,text='Support development (entirely optional)',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
    row=ttk.Frame(about);row.pack(fill='x',pady=8)
    try:
        dialog._qr=tk.PhotoImage(file=str(HERE/'donation-qr.png')).subsample(3,3)
        ttk.Label(row,image=dialog._qr).pack(side='left',padx=(0,18))
    except tk.TclError:pass
    right=ttk.Frame(row);right.pack(side='left',fill='x',expand=True)
    ttk.Label(right,text='Scan the QR code or open your browser to donate.\nYou choose whether and how much to give.\nDonations do not change your GPL rights.',wraplength=380).pack(anchor='w',pady=(0,12))
    ttk.Button(right,text='Donate via PayPal',command=lambda:open_external(DONATE_URL,dialog)).pack(anchor='w')
    ttk.Label(right,text='paypal.me/danielmoldovanapps',wraplength=380).pack(anchor='w',pady=(5,0))
    crypto=ttk.Frame(tabs,padding=14);tabs.add(crypto,text='Crypto donations')
    ttk.Label(crypto,text='Optional support by cryptocurrency',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
    ttk.Label(crypto,text='Choose the matching network to view its QR code and address.').pack(anchor='w',pady=(6,10))
    coins=ttk.Notebook(crypto);coins.pack(fill='both',expand=True)
    dialog._crypto_images=[]
    wallets=json.loads((HERE/'crypto-donations/addresses.json').read_text())
    for wallet in wallets:
        tab=ttk.Frame(coins,padding=10);coins.add(tab,text=wallet['network']+' ('+wallet['symbol']+')')
        ttk.Label(tab,text=wallet['network']+' network',font=('TkDefaultFont',11,'bold')).pack(anchor='w',pady=(0,6))
        qr=tk.PhotoImage(file=str(HERE/'crypto-donations'/(wallet['symbol'].lower()+'.png')))
        dialog._crypto_images.append(qr)
        ttk.Label(tab,image=qr).pack(pady=4)
        # Do not use an unreferenced temporary StringVar here: Tkinter can
        # garbage-collect it and clear the address from the Entry widget.
        # Insert literal text and then lock the Entry so it remains visible.
        address_entry=ttk.Entry(tab,width=64)
        address_entry.insert(0,wallet['address'])
        address_entry.configure(state='readonly')
        address_entry.pack(fill='x',pady=(8,4))
        status=ttk.Label(tab,text='');status.pack()
        def copy_address(value=wallet['address'],label=status):
            dialog.clipboard_clear();dialog.clipboard_append(value)
            label.configure(text='Address copied')
        ttk.Button(tab,text='Copy address',command=copy_address).pack(pady=4)
    for title,filename in [('GPLv3 license','LICENSE'),('Third-party notices','THIRD-PARTY-NOTICES.txt')]:
        tab=ttk.Frame(tabs,padding=8);tabs.add(tab,text=title)
        text=scrolledtext.ScrolledText(tab,wrap='word',font=('TkFixedFont',10))
        text.pack(fill='both',expand=True)
        try:contents=(HERE/filename).read_text()
        except OSError:contents='See '+filename+' in the source distribution.'
        text.insert('1.0',contents);text.configure(state='disabled')
    def close():
        try:mark_notice_seen()
        except OSError:pass
        dialog.grab_release();dialog.destroy();app._legal_window=None
    continue_button = ttk.Button(frame,text='Continue to normalizer',command=close)
    continue_button.pack(side='bottom',before=tabs,anchor='e',pady=(12,0))
    dialog.protocol('WM_DELETE_WINDOW',close);dialog.bind('<Escape>',lambda _e:close())
