# Snap Store update — Audio Normalizer 4.5.5

The public Snap name is `audio-normalizer`; the Store already has the first
stable release. This release updates the existing listing and does not require
registering the name again.

## Build

From this directory, run:

```sh
snapcraft pack --use-lxd
```

Expected amd64 package:

`audio-normalizer_4.5.5_amd64.snap`

## Publish directly to Stable

Confirm the correct developer account first:

```sh
snapcraft whoami
```

Then upload and release the new revision directly to Stable:

```sh
snapcraft upload --release=stable audio-normalizer_4.5.5_amd64.snap
```

Snap Store assigns the next revision number automatically. After the Store
confirms the release, check the listing and channel map:

```sh
snap info audio-normalizer
```

## User installation

```sh
sudo snap install audio-normalizer
```

Existing users receive the Stable update through their normal Snap refresh.
The Snap uses strict confinement; access to removable drives may require:

```sh
sudo snap connect audio-normalizer:removable-media
```

## Release notes

- Snap name: `audio-normalizer`
- Store title: **Audio Normalizer**
- Application version: **4.5.5**
- License: GPL-3.0-only
- Source repository: https://github.com/danielmoldovanapps/audio-normalizer
