# First Snap Store release — Audio Normalizer 4.5.3

This is the first Snap Store publication for Audio Normalizer. The public source repository is https://github.com/danielmoldovanapps/audio-normalizer. The proposed public Snap name is `audio-normalizer`. The Store assigns revision numbers automatically after each upload.

## 1. Prerequisites

Snapcraft 9.3.0 and LXD are installed on the Ubuntu build machine. The current user must be a member of the `lxd` group, and LXD must be initialized.

Confirm the developer account is logged in:

```sh
snapcraft whoami
```

## 2. Register the public name

The `name:` field in `snapcraft.yaml` is set to `audio-normalizer`. Register it once:

```sh
snapcraft register audio-normalizer
```

If the Store reports that the name is unavailable, stop and follow the Store dispute process rather than changing the project name blindly.

## 3. Build

From the project directory (the directory containing `snapcraft.yaml`), run:

```sh
snapcraft --use-lxd
```

The expected output filename for amd64 is:

`audio-normalizer_4.5.3_amd64.snap`

## 4. Test the local build (before upload)

```sh
sudo snap install --dangerous ./audio-normalizer_4.5.3_amd64.snap
sudo snap connect audio-normalizer:removable-media
```

Launch it from the application menu or run:

```sh
audio-normalizer
```

The existing Debian installation may remain installed during this test. If both packages register the same command, use the application menu or `/snap/bin/audio-normalizer` to launch the Snap explicitly.

## 5. Upload to edge first

After confirming `snapcraft whoami` shows the `rodaniel` developer account with package push/release permissions, upload the build to edge:

```sh
snapcraft upload ./audio-normalizer_4.5.3_amd64.snap --release=edge
```

Record the revision number returned by the Store. Do not promote it to stable until the installed edge build has been tested.

Install or refresh the edge build:

```sh
sudo snap install audio-normalizer --channel=latest/edge
```

If it is already installed:

```sh
sudo snap refresh audio-normalizer --channel=latest/edge
```

Check the installed version and revision:

```sh
snap list audio-normalizer
snap info audio-normalizer
```

## 6. Promote the tested revision to stable

After confirming the edge build works, get the revision number:

```sh
snapcraft revisions audio-normalizer
```

Release that exact revision to stable, replacing `<REVISION>` with the number returned by Snapcraft:

```sh
snapcraft release audio-normalizer <REVISION> stable
```

Check the channel map:

```sh
snapcraft status audio-normalizer
```

## Notes

- Snap name: `audio-normalizer`; Store display title: **Audio Normalizer**.
- Application version: **4.5.3**. Store revision is a separate automatically assigned upload number.
- The Snap name and app command are both `audio-normalizer`; no alias is needed.
- The Snap uses strict confinement. Access to removable drives may require `sudo snap connect audio-normalizer:removable-media`.
- The project license is GPL-3.0-only.
