#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Daniel Moldovan aka [RO]Daniel
"""Build the .deb and optional AppImage. See README.md for supplied runtimes."""
from pathlib import Path
import argparse,shutil,subprocess,os,hashlib,struct
VERSION='4.5.5'
APP_DESCRIPTION=(
    'Normalize music tracks to a target LUFS loudness and true-peak level. '
    'Convert between FLAC, WAV, MP3, AAC and OGG, edit artist and title tags, '
    'and find or select album, single and artist artwork.'
)
APP_SUMMARY='Normalize audio loudness and convert formats'
APPSTREAM_FILE='org.lufsnormalizer.LufsNormalizer.metainfo.xml'
SOURCE=Path(__file__).resolve().parent

def file_hash(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.digest()

def copy_source(dest):
    dest.mkdir(parents=True,exist_ok=True)
    for name in ['audio_normalizer.py','legal_ui.py','AppRun','LICENSE','COPYRIGHT','THIRD-PARTY-NOTICES.txt','XFT-COPYRIGHT','README.md','CHANGELOG.md','app_paths.py','donation-qr.png','crypto-donations','icons']:
        src=SOURCE/name
        if src.is_dir():shutil.copytree(src,dest/name)
        else:shutil.copyfile(src,dest/name)
    (dest/'AppRun').chmod(0o755)
    (dest/'audio_normalizer.py').chmod(0o755)

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,default=Path('dist'))
p.add_argument('--python-root',type=Path)
p.add_argument('--ffmpeg-root',type=Path)
p.add_argument('--flac-root',type=Path)
p.add_argument('--appimage-runtime',type=Path)
p.add_argument('--mksquashfs',default='mksquashfs')
a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
build=out/'build';build.mkdir(exist_ok=True);(build/'tmp').mkdir(exist_ok=True);os.environ['TMPDIR']=str(build/'tmp')
def copy_runtime(target):
    py=target/'runtime/python';(py/'bin').mkdir(parents=True)
    legacy=(a.python_root/'bin/python3.13').exists()
    version='3.13' if legacy else '3.12'
    shutil.copyfile(a.python_root/('bin/python'+version),py/'bin/python3');(py/'bin/python3').chmod(0o755)
    shutil.copytree(a.python_root/('lib/python'+version),py/('lib/python'+version),ignore=shutil.ignore_patterns('site-packages','__pycache__','*.pyc','test','tests','idlelib','ensurepip'))
    for src in (a.python_root/'lib').iterdir():
        if src.is_file() and src.name.startswith(('libpython','libtcl','libtk','libXft','libssl','libcrypto','libffi','libbz2','liblzma','libreadline','libncurses','libtinfo','libuuid','libsqlite','libdb-')):
            shutil.copyfile(src,py/'lib'/src.name)
        elif src.is_dir() and src.name in ('tcl9','tcl9.0','tk9.0','itcl4.3.8','thread3.0.6'):
            shutil.copytree(src,py/'lib'/src.name)
    if legacy:shutil.copytree(a.python_root/'share/tcltk',py/'share/tcltk')

deb=build/'deb'
if deb.exists():shutil.rmtree(deb)
copy_source(deb/'usr/share/audio-normalizer')
(deb/'usr/bin').mkdir(parents=True)
(deb/'usr/bin/audio-normalizer').write_text('#!/bin/sh\nexec /usr/share/audio-normalizer/AppRun "$@"\n');(deb/'usr/bin/audio-normalizer').chmod(0o755)
(deb/'usr/share/applications').mkdir(parents=True)
shutil.copyfile(SOURCE/'audio-normalizer.desktop',deb/'usr/share/applications/audio-normalizer.desktop')
metainfo_dir=deb/'usr/share/metainfo';metainfo_dir.mkdir(parents=True)
shutil.copyfile(SOURCE/'metainfo'/APPSTREAM_FILE,metainfo_dir/APPSTREAM_FILE)
icons=deb/'usr/share/icons/hicolor/scalable/apps';icons.mkdir(parents=True)
shutil.copyfile(SOURCE/'icons/audio-normalizer.svg',icons/'audio-normalizer.svg')
(deb/'usr/share/doc/audio-normalizer').mkdir(parents=True)
for n in ['LICENSE','COPYRIGHT','THIRD-PARTY-NOTICES.txt']:shutil.copyfile(SOURCE/n,deb/'usr/share/doc/audio-normalizer'/n)
(deb/'usr/share/doc/audio-normalizer/copyright').write_text((SOURCE/'COPYRIGHT').read_text()+'\n'+(SOURCE/'LICENSE').read_text()+'\n'+(SOURCE/'THIRD-PARTY-NOTICES.txt').read_text())
if a.python_root:copy_runtime(deb/'usr/share/audio-normalizer')
(deb/'DEBIAN').mkdir()
size=sum(f.stat().st_size for f in deb.rglob('*') if f.is_file())//1024+1
(deb/'DEBIAN/control').write_text(f'''Package: audio-normalizer
Version: {VERSION}
Architecture: {"amd64" if a.python_root else "all"}
Section: sound
Priority: optional
Maintainer: Daniel Moldovan aka [RO]Daniel <rodanielapps@yahoo.com>
Installed-Size: {size}
Depends: python3 (>= 3.8), python3-tk, libxft2, libxrender1, libx11-6, libxss1, ffmpeg (>= 4.0), flac
Recommends: desktop-file-utils, xdg-utils
Conflicts: lufs-normalizer
Replaces: lufs-normalizer
Description: {APP_SUMMARY}
 {APP_DESCRIPTION}
''')
for name in ['postinst','postrm']:
    script='#!/bin/sh\nset -e\nif command -v update-desktop-database >/dev/null 2>&1; then\n update-desktop-database -q /usr/share/applications || true\nfi\nexit 0\n'
    (deb/'DEBIAN'/name).write_text(script)
    (deb/'DEBIAN'/name).chmod(0o755)
(deb/'DEBIAN').chmod(0o755)
subprocess.run(['dpkg-deb','--root-owner-group','--build',str(deb),str(out/f'audio-normalizer_{VERSION}_{"amd64" if a.python_root else "all"}.deb')],check=True)
if not all([a.python_root,a.ffmpeg_root,a.flac_root,a.appimage_runtime]):raise SystemExit(0)
app=build/'AudioNormalizer.AppDir'
if app.exists():shutil.rmtree(app)
copy_source(app)
shutil.copyfile(SOURCE/'audio-normalizer.desktop',app/'audio-normalizer.desktop')
shutil.copyfile(SOURCE/'icons/audio-normalizer.svg',app/'audio-normalizer.svg')
(app/'.DirIcon').symlink_to('audio-normalizer.svg')
copy_runtime(app)
tools=app/'runtime/tools';(tools/'bin').mkdir(parents=True);(tools/'lib').mkdir()
for name in ['ffmpeg','ffprobe']:
    src=a.ffmpeg_root/name
    # Verify ELF section boundaries and tool execution before packing.
    h=src.read_bytes()[:64];off=struct.unpack_from('<Q',h,40)[0];sz,n=struct.unpack_from('<HH',h,58)
    if h[:5]!=b'\x7fELF\x02' or src.stat().st_size<off+sz*n:raise RuntimeError('Invalid/truncated '+name)
    subprocess.run([str(src.resolve()),'-version'],check=True,stdout=subprocess.DEVNULL)
    shutil.copyfile(src,tools/'bin'/name);(tools/'bin'/name).chmod(0o755)
    if file_hash(src)!=file_hash(tools/'bin'/name):raise RuntimeError('Copy failed: '+name)
shutil.copyfile(a.flac_root/'usr/bin/metaflac',tools/'bin/metaflac');(tools/'bin/metaflac').chmod(0o755)
flac=a.flac_root/'usr/lib/x86_64-linux-gnu/libFLAC.so.12';shutil.copyfile(flac,tools/'lib/libFLAC.so.12')
# Use a matching runtime-provided libogg if supplied, otherwise the build host's.
ldd=subprocess.check_output(['ldd',str(flac.resolve())],text=True)
import re
m=re.search(r'libogg.so.0 => (/\S+)',ldd)
if not m:raise RuntimeError('libogg.so.0 unavailable')
shutil.copyfile(m.group(1),tools/'lib/libogg.so.0')
notices=app/'THIRD-PARTY';notices.mkdir()
for n in ['GPLv3.txt','readme.txt']:
    if (a.ffmpeg_root/n).is_file():shutil.copyfile(a.ffmpeg_root/n,notices/('FFmpeg-'+n))
for src in (a.flac_root/'usr/share/doc').rglob('copyright'):shutil.copyfile(src,notices/(src.parent.name+'-copyright'))
for pkg in ['libogg0','python3.12','tk8.6','tcl8.6']:
    src=Path('/usr/share/doc')/pkg/'copyright'
    if src.is_file():shutil.copyfile(src,notices/(pkg+'-copyright'))
for src in (a.python_root/'share').rglob('*'):
    if src.is_file() and ('license' in src.name.lower() or 'copyright' in src.name.lower()):shutil.copyfile(src,notices/('Python-'+src.name))
squash=build/'normalizer.squashfs'
subprocess.run([a.mksquashfs,str(app),str(squash),'-noappend','-all-root','-comp','zstd','-processors','2'],check=True)
dest=out/f'Audio-Normalizer-{VERSION}-x86_64.AppImage'
with dest.open('wb') as f:
    f.write(a.appimage_runtime.read_bytes())
    with squash.open('rb') as sf:shutil.copyfileobj(sf,f)
dest.chmod(0o755);print(dest)
