# Adelaine

Raspberry Pi Zero 2 W camera capture, USB management, and Vivitar hardware
reference. The Armbian profile saves JPEGs in `/var/lib/adelaine/images`
once per minute from 6 a.m. to 10 p.m. Pacific and once every ten minutes
overnight. It closes the webcam between overnight shots and flushes each
completed JPEG to disk before publishing it.

- [Armbian setup and commands](armbian/README.md) covers installation, USB
  retrieval, and radio controls. On an installed Pi, run
  `make -C /opt/adelaine help`.
- [Whisplay setup](whisplay/README.md) covers showing the latest saved photo
  on the PiSugar HAT.
- [Ribbon extension notes](ribbon-extension-notes.md) and the
  `IMG_*.jpg` files document the Vivitar hardware.
- [DietPi operating guide](DIETPI.md) and [handoff](HANDOFF.md) cover
  the earlier fleet deployment. The original video recorder and offload
  scripts are in [recording/](recording/).

Run the capture and recording tests from the repository root.

```sh
python3 -B -m unittest discover -s adelaine/tests
python3 -B -m unittest discover -s adelaine/recording/tests
```
