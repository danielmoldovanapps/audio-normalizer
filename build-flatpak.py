#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Daniel Moldovan aka [RO]Daniel
"""Export a Flatpak from the AppDir produced by build.py."""
from pathlib import Path
import argparse,shutil,subprocess
VERSION='4.5.5';APP_ID='org.lufsnormalizer.LufsNormalizer'
SRC=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--appdir',type=Path,required=True)
p.add_argument('--output',type=Path,default=Path('dist'))
p.add_argument('--flatpak',default='flatpak');a=p.parse_args()
out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
build=out/'build/flatpak';repo=out/'build/flatpak-repo'
if build.exists():shutil.rmtree(build)
files=build/'files';target=files/'lib/audio-normalizer'
shutil.copytree(a.appdir,target,ignore=shutil.ignore_patterns('.DirIcon','audio-normalizer.desktop','audio-normalizer.svg'))
(files/'bin').mkdir()
(files/'bin/audio-normalizer').write_text('#!/bin/sh\nexec /app/lib/audio-normalizer/AppRun "$@"\n');(files/'bin/audio-normalizer').chmod(0o755)
share=files/'share';(share/'applications').mkdir(parents=True)
s=(SRC/'audio-normalizer.desktop').read_text().replace('Icon=audio-normalizer','Icon='+APP_ID)
(share/'applications'/(APP_ID+'.desktop')).write_text(s)
icons=share/'icons/hicolor/scalable/apps';icons.mkdir(parents=True)
shutil.copyfile(SRC/'icons/audio-normalizer.svg',icons/(APP_ID+'.svg'))
(share/'metainfo').mkdir()
(share/'metainfo'/(APP_ID+'.metainfo.xml')).write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application"><id>{APP_ID}</id><name>Audio Normalizer</name>
<summary>Normalize audio loudness and convert formats</summary>
<metadata_license>CC0-1.0</metadata_license><project_license>GPL-3.0-only</project_license>
<developer id="org.lufsnormalizer"><name>Daniel Moldovan aka [RO]Daniel</name></developer>
<launchable type="desktop-id">{APP_ID}.desktop</launchable>
<description><p>Normalize music tracks to a target LUFS loudness and true-peak level. Convert between FLAC, WAV, MP3, AAC and OGG, edit artist and title tags, and identify a track's album or single and search for its cover, with artist-only and manual fallbacks.</p><p>Proudly made by Daniel Moldovan, aka [RO]Daniel, from Brasov-Romania.</p></description>
<releases><release version="{VERSION}" date="2026-12-30"/></releases><content_rating type="oars-1.1"/>
</component>''')
(build/'metadata').write_text(f'[Application]\nname={APP_ID}\nruntime=org.freedesktop.Platform/x86_64/25.08\nsdk=org.freedesktop.Sdk/x86_64/25.08\n')
subprocess.run([a.flatpak,'build-finish','--command=audio-normalizer','--socket=x11','--share=network','--filesystem=host',str(build)],check=True)
subprocess.run([a.flatpak,'build-export','--arch=x86_64','--disable-sandbox','--no-update-summary',str(repo),str(build),'stable'],check=True)
dest=out/f'Audio-Normalizer-{VERSION}-x86_64.flatpak'
if dest.exists():dest.unlink()
subprocess.run([a.flatpak,'build-bundle','--arch=x86_64','--runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo',str(repo),str(dest),APP_ID,'stable'],check=True)
print(dest)
