# Adelaine camera hardware

## 24-pin camera-ribbon extension

Status: **candidate integration; do not connect or order solely from the pin
count.** The shared camera discussion established a 24-contact orange ribbon,
but it did not establish pitch, cable thickness, contact orientation, or the
camera board's pin mapping.

The intended physical layout is to leave Adelaine's recorder and camera board
inside the enclosure and move only the camera head far enough to clear the
wall. Extending the camera ribbon is preferable to cutting it or soldering the
individual high-density conductors.

### Candidate parts

| Part | Published fit | Decision |
| --- | --- | --- |
| [Harfington 24P extension kit](https://www.harfington.com/en-de/products/p-1124356) | 24 contacts, 0.5 mm pitch, 200 mm Type A/same-side cable, adapter included | Preferred complete candidate if the measurements below match |
| [Adafruit 4524 extender](https://www.adafruit.com/product/4524) with [Adafruit 4230 cable](https://www.adafruit.com/product/4230) | 24 contacts, 0.5 mm pitch, 0.3 mm cable; extender maps one connector's pin 1 to the other's pin 24 and requires a Type A/same-side cable | Known alternative; use only after confirming orientation and end-to-end mapping |

These are generic FFC/FPC parts. Their dimensions do not establish electrical
or signal compatibility with the camera.

### Required verification

With all power and batteries disconnected:

1. Count all exposed contacts again; the required count is 24.
2. Measure from the center of the first contact to the center of the last, then
   divide by 23. A result near 11.5 mm across those centers means 0.5 mm pitch.
3. Measure ribbon thickness at the reinforced end. Both candidate connectors
   expect the usual approximately 0.3 mm FPC end.
4. Record whether the exposed contacts are on the same side or opposite sides
   at the two ends of the original ribbon. Photograph both ends in one frame
   with pin 1 marked.
5. Before connecting the camera, continuity-test every assembled path. Record
   whether original contact 1 reaches camera-board contact 1 or contact 24;
   verify all 24 paths and verify no adjacent contacts are shorted.

Do not infer orientation from the blue stiffener or cable color alone. Do not
insert or remove an FFC/FPC cable while powered. Open the connector latch,
insert the cable squarely to its stop, close the latch, and add strain relief to
the adapter board rather than to the exposed copper end.

### Acceptance test

The current software configuration remains on the known Logitech C270 USB
device until the extended camera assembly passes this gate:

1. The unextended camera produces a valid reference image.
2. The assembled extension has the verified one-to-one mapping required by the
   original camera connection.
3. The extended camera enumerates at its stable `/dev/v4l/by-id/` path and
   exposes the expected capture format.
4. A still frame decodes cleanly, followed by at least five minutes of recording
   with no frame corruption, disconnect, or new kernel/FFmpeg errors.
5. The ribbon, coupler, and camera head are mechanically restrained with no
   sharp bend at either connector and the camera clears the wall in its final
   position.

After that physical test, update `config/camera.json` only if the replacement
assembly presents a different V4L2 device path or capture mode. The recorder,
retention, and offload code do not need to change merely because the sensor
ribbon is longer.
