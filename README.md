# ONE EYE

Direct-camera version for individual capture. All enhancement, landmark detection,
single-eye cropping, hidden photo links, guessing and scoring happen
inside the app. No manual crop or crop approval is required. This version does
not include group photos.

## Start on your Windows PC

1. Extract the whole ZIP to a writable folder, such as Desktop\Eye_Game.
2. Install Python **3.11 or 3.12, 64-bit**, including its Python launcher.
3. Double-click **SETUP_WINDOWS.bat** once. Keep internet available while it installs.
   PyTorch is a large dependency; allow several minutes depending on the connection.
4. Double-click **START_GAME.bat**.

The face model and Zero-DCE++ checkpoint are included. After setup, image
processing runs locally without internet, a GPU, or Colab.

## Use the HuaTeng FPS camera directly

1. Close the HuaTeng camera software so it releases the camera.
2. In the organizer, click **Open HuaTeng FPS camera**.
3. Click **Scan cameras**, select your camera by its model/serial name, then **Connect**.
4. Watch the live preview. Leave **Automatically set exposure and speed from FPS**
   enabled. Enter Target FPS directly below the preview and click **Apply FPS**.
   Exposure and the fastest reported speed preset are selected automatically.
   Check the result and measured receive rate. To adjust exposure manually,
   uncheck automatic setup, then use Apply exposure or the quick-value buttons.
5. Enter the name in **Participant name** at the top of the camera window.
   When the preview shows a clear face, click **Capture participant** (or press Enter
   in the name field when capture is available).
6. Enhancement and one-eye cropping run internally. After a successful capture,
   the name field clears and focuses automatically. Enter the next name in the
   same camera window and capture again. The camera stays connected throughout.
   A failed crop keeps the name so you can retake. The ready count updates beside
   the name field. The first page has no participant-name box.
7. Once everyone is ready, click **Start guessing** directly in the camera window
   (or in the organizer). This is available after at least two accepted participants
   and disabled during capture/processing. The camera preview closes and the game
   opens automatically.

There is no numbered webcam index or standard-webcam button in this version.
Camera discovery uses the HuaTeng/MindVision SDK, not OpenCV webcam capture.
Manual exposure disables the camera auto-exposure setting. The supported range is
read from the connected camera when available; requested values outside a known range are rejected. If the range query is unusable, the app tries the sensor-line capability limits. If neither is available, connection continues and the camera itself validates each exposure setting.
The actual exposure may differ slightly due to the sensor exposure step.
The camera window is for the organizer only: keep it off the projector.
If the preview is upside down, change **Flip image vertically**. This applies to
both preview and saved capture and never introduces horizontal mirroring.

### Driver / DLL setup

The HuaTeng Windows SDK and camera driver must already be installed on the PC.
The Windows native driver DLL is not included in this ZIP. The app first uses
the installed `MVCAMSDK_X64.dll`. If it cannot find it, click **Locate SDK DLL**
and select the 64-bit `MVCAMSDK_X64.dll` in the SDK installation folder. Keep the
companion DLLs alongside it. A saved DLL path is reused on the next launch.
After changing a previously loaded DLL path, restart the game. Do not select a
32-bit DLL or an unrelated camera SDK. This app requires 64-bit Python.

If Scan finds no camera, check the USB connection, close other camera programs,
and verify that the camera can be opened in the vendor software first; then
close that software before trying this game again.

## Fallback test: import photos

1. The app prompts for a name when importing a photo if no current name is set.
2. Leave enhancement on **Zero-DCE++**, then expand **Other options: photo import / capture folder**.
3. Click **Import photo** and select a front-facing photo with one person.
4. Wait for the participant to appear as ready. The software automatically
   extracts their anatomical right eye, assuming the input is unmirrored.
5. Repeat with at least one other participant. Four to six is a useful first round.
6. Click **Start guessing**. Each person selects one numbered eye and confirms.
7. After the last answer, each reveal first shows only the selected eye.
   Click **Reveal the photo!** for a short 3–2–1 countdown. The full photos fade
   in with an animated on-screen announcement: **Congratulations!** with confetti
   for a correct guess, or a gentle **Oops!** wobble for a wrong guess. Click
   **Next reveal** to continue, then **See results** for the final score.
   Announcements are visual; no sound is played.

Do not project the organizer or camera software while preparing images. Move
the separate **Game screen** to your projector and use **F11** for fullscreen;
**Escape** returns it to windowed mode. Capture screens never show participants'
eye crops or full photos in the game window. Once guessing starts, the numbered
grid remains fixed. Participants can choose the same tile; earlier choices do
not disable tiles or expose answers. There is no back button to inspect guesses.

## Optional fallback: capture-folder workflow

Direct SDK capture is the main route above. If you prefer the vendor software,
expand **Other options: photo import / capture folder** and use this alternative.
Disconnect the in-app camera before opening the vendor software.

1. Set its snapshot output to a dedicated folder and use **PNG, JPEG, BMP or TIFF**.
   Raw sensor data, video files and proprietary formats are not supported.
2. In this app, click **Choose camera save folder** and select that exact folder.
3. Click **Arm next snapshot** and enter the participant name when prompted.
4. In the HuaTeng software, take **one Snapshot**. The app waits for a stable,
   readable file, enhances it and crops the eye automatically.
5. Wait for “ready”, arm again, enter the next name when prompted, and take the next snapshot.

Existing folder photos are ignored when arming. Only a new or changed image
after arming is consumed. Do not record a burst into this folder while armed:
the app accepts one stable image, then disarms. Retake errors leave the name
in place: arm again and capture a new image. If the camera saves somewhere else,
use **Import photo** instead. Use a fresh filename for each capture.


## Good captures

- One person, facing the lens, both eyes open, face in focus.
- Keep camera distance, lighting and image orientation consistent across people.
- Crop extraction uses the same eye and a fixed 2:1 shape for all participants.
- Include enough face pixels: the selected eye must span at least 40 source pixels. Move closer so the face fills more of the frame.
- If the app reports a closed eye, blur, no face, multiple faces or an edge crop,
  it does not add a participant. Retake with better lighting or a closer, sharper face.
- Glasses glare, hair covering the eye, strong head rotation and very dark images
  can cause failed detection. The checks are heuristics, not guarantees.
- Adjust exposure in the camera software until the eyes are visible. Enhancement
  cannot recover detail that the camera never captured.

## Enhancement

Default is the authors' pretrained **Zero-DCE++**, on CPU. To preserve resolution
without heavy inference, curve estimation uses an image up to 384 pixels on its
longest side; the curve is resized and applied to the full-resolution RGB image
for eight iterations, then blended 80% enhanced / 20% original. This differs from
the authors' full-resolution test script. Eye pixels are not synthesized.

**Brightness fallback** is explicitly a conventional gamma adjustment, not
Zero-DCE++. **Original** bypasses enhancement. Keep one mode for the whole round
so enhancement differences do not give away identities. If model processing fails,
the app displays the error and does not silently substitute a different method.

## Saved rounds and retakes

Each round is stored in **rounds/** with random participant IDs. It contains
original photos, enhanced photos, eye crops, and session.json (name/ID/answer links).
Photos are hidden in the game interface until reveal; the local files themselves
are accessible to anyone using the PC. Nothing is uploaded by the app.

- Before guessing, select a participant and choose **Remove selected participant / retake**.
  Their existing saved photos are removed and you can capture again under that name.
- Every successful capture and confirmed guess is saved automatically.
- Use **Resume saved round**, selecting its session.json, after a restart.
- **New round** keeps older rounds. Delete unwanted round folders after closing the app.

## Two-day rehearsal

Day 1: install → connect the FPS camera → apply exposure and check the readback →
capture two people → finish a round → check that revealed photos match the names.

Day 2: test four to six volunteers → test the actual projector → test a retake,
two people choosing the same eye, and resuming after a restart → rehearse offline.

## Validation and limits

The package was checked in Linux with the real bundled face model, real
Zero-DCE++ weights, a public test portrait, nineteen automated engine/SDK-contract
tests, and offscreen Qt screens. The direct-camera path was exercised using a
simulated SDK, including exposure readback, fresh-frame capture, cropping and
saving the camera/exposure metadata. Simulations do not validate physical
hardware. Windows DLL loading, the actual camera/driver, exposure accuracy,
capture latency and projector placement still require testing on your PC.

## Credits and third-party terms

Bundled `model.py` and `models/Epoch99.pth` are from Li-Chongyi/Zero-DCE_extension:
https://github.com/Li-Chongyi/Zero-DCE_extension

Chongyi Li, Chunle Guo and Chen Change Loy, “Learning to Enhance Low-Light Image
via Zero-Reference Deep Curve Estimation,” IEEE TPAMI, 2021,
doi:10.1109/TPAMI.2021.3063604.

The upstream README states academic research use under CC BY-NC 4.0:
https://creativecommons.org/licenses/by-nc/4.0/
The model source is included unmodified. This app adds the resized-curve inference
and blend described above. See THIRD_PARTY_NOTICES.txt.

Face landmarks use Google MediaPipe Face Landmarker:
https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker
https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task

Python dependencies retain their respective licenses (Qt for Python / PySide6,
MediaPipe, OpenCV, PyTorch, Pillow and NumPy).

The `mvsdk.py` SDK binding is retained from the earlier supplied camera package,
unmodified. The game itself uses a new acquisition/controller implementation.
Native SDK licensing and redistribution terms remain those of the vendor.

Reveal animations are implemented in `reveal_widgets.py`; guessing and reveal
state are in `app.py`. The camera-window Start guessing button is in
`camera_panel.py`. No extra dependencies are required for these animations.

## Eye clarity update

With Zero-DCE++ selected, the guessing options are cropped from the enhanced,
full-resolution image, not from the raw frame or the live-preview thumbnail.
The earlier version already used enhanced pixels, but enlarged every eye crop
to 600 x 300. This update removes that enlargement. Eye crops are aligned once
at their captured resolution, saved as lossless PNGs, and displayed without
upscaling in guessing and reveal screens. They may appear smaller when the
capture contains fewer eye pixels; enlarging them cannot recover missing detail.

The camera must capture at least 40 pixels between the selected eye corners.
Otherwise the app asks for a closer capture. Focus the lens carefully and keep
the face steady. Zero-DCE++ improves brightness; it does not undo optical or
motion blur. Original mode is a diagnostic bypass and does not enhance images.

Start a NEW ROUND and retake photos to use the new crop pipeline. Old saved
eye PNGs keep their previous processing and do not change automatically.

To update an existing installation: close the app, back up any code you edited,
then copy the files in the ZIP's Eye_Game folder over your existing Eye_Game
folder. Keep your .venv, rounds, and camera_config.json. Run START_GAME.bat.
No dependency reinstall is required when the prior version already runs.
For a fresh folder, follow SETUP_WINDOWS.bat as described above.

## FPS-based automatic setup

The FPS block is directly below the camera preview.
**Automatically set exposure and speed from FPS** is enabled by default.
After connecting, choose 200–500 FPS and click Apply FPS.

Automatic setup:
- selects the fastest speed preset reported by the camera, when available;
- calculates exposure at 80% of the frame interval and clamps it to any known
  camera exposure range;
- requests the exact numeric FPS through the SDK;
- displays camera readback, actual exposure and measured receive rate.

Examples before camera rounding/range clamping:
200 FPS → 4000 µs exposure; 250 → 3200 µs; 300 → about 2667 µs; 500 → 1600 µs.
This is a timing policy, not adaptive image-brightness control. It leaves about
20% of the frame interval as timing headroom. Lighting, focus, gain and resolution
are not changed. It cannot recover details the camera did not capture.

If exact FPS is unsupported, exposure and speed may still be prepared, but the
app explicitly says the numeric target is not confirmed. Measured FPS can be
higher or lower than the target. Presets and exposure alone do not guarantee
a chosen exact FPS. There is no software frame dropping to fake an achieved rate.
If a driver rejects another part of setup, the app reports incomplete setup and
updates the displayed exposure so capture can continue consistently.

For manual control, uncheck automatic setup. Exposure, quick-value and speed
preset controls become available again. In that mode, applying numeric FPS
does not automatically change exposure. Manual exposure must fit the frame
interval of an already accepted numeric target.

Connecting does not apply the displayed FPS automatically. The app initially
attempts to apply the displayed exposure; Apply FPS starts the complete setup.

Measured receive FPS uses changes in the SDK iCapture valid-frame counter over
elapsed monotonic time. If unavailable, it says unavailable. App acquisition FPS
counts frames read and processed by this app. Preview refresh is independent
(about 20 FPS). Neither measurement proves lossless delivery of every sensor frame.

The SDK integer-Hz CameraSetFrameRate/CameraGetFrameRate commands are used when
available. Some cameras/SDK versions do not support exact FPS. Physical hardware
support still needs testing. SDK header:
https://docs.rs/crate/mvsdk/latest/source/c-include/CameraApi.h

The automatic setup paths have simulated SDK tests for exposure, preset selection,
lowering an accepted FPS, unsupported numeric control and partial setup failure.
No dependency reinstall is needed if the earlier app already ran.

## FPS controls and language clarification

The Target FPS, readback and measured rate section is directly below
the camera preview. Manual exposure and preset controls are below that section. Known vendor speed names (including 高速) are displayed in English
without changing their SDK preset IDs. 高速 is the vendor label for High speed.

If FPS readback is unavailable, that means the SDK did not supply the configured
FPS value; it does not mean the camera stopped. The measured receive rate still
reports delivered valid frames. Typing 300 in Target FPS does not apply 300 FPS:
click Apply FPS and read the success/error message. A valid readback of zero
is shown as maximum speed/no fixed numeric limit, rather than as unavailable.
The 40-pixel minimum eye width fix is included, allowing a clear 43-pixel eye
to pass the size check. Other face, open-eye and blur checks still apply.
