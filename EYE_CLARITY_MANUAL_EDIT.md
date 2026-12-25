# Eye clarity: manual edits

Back up app.py and engine.py. These edits preserve the rest of your own code.

1. In engine.py, add this below BASE:

```python
MIN_EYE_WIDTH = 40
```

2. Replace the entire crop_right_eye function with:

```python
def crop_right_eye(rgb, landmarks):
    """Subject's anatomical right eye for an unmirrored image, aligned horizontally."""
    h, w = rgb.shape[:2]
    def xy(i):
        p = landmarks[i]
        return np.array([p.x*w, p.y*h], dtype=np.float32)
    a, b = xy(33), xy(133)
    distance = float(np.linalg.norm(b-a))
    if distance < MIN_EYE_WIDTH:
        raise ValueError(f'Retake: move closer or increase camera resolution. The eye is only '
                         f'{distance:.0f} pixels wide; aim for at least {MIN_EYE_WIDTH}.')
    opening = float(np.linalg.norm(xy(159)-xy(145))) / distance
    if opening < .10:
        raise ValueError('Retake: the selected eye appears closed. Look at the camera with both eyes open.')
    center = (a+b) / 2
    u = (b-a) / distance
    v = np.array([-u[1], u[0]], dtype=np.float32)
    # Tight 2:1 crop: one complete eye plus a small skin margin.
    cw, ch = distance*1.65, distance*.825
    tl = center-u*cw/2-v*ch/2
    tr = center+u*cw/2-v*ch/2
    bl = center-u*cw/2+v*ch/2
    br = center+u*cw/2+v*ch/2
    if any(p[0] < 0 or p[1] < 0 or p[0] >= w or p[1] >= h for p in [tl,tr,bl,br]):
        raise ValueError('Retake: center the face; the eye is too close to the image edge.')
    # Align at captured resolution, without the old forced 600 x 300 enlargement.
    out_width = max(2,round(cw))
    out_height = max(2,round(ch))
    transform = cv2.getAffineTransform(np.float32([tl,tr,bl]),
                                      np.float32([[0,0],[out_width-1,0],[0,out_height-1]]))
    crop = cv2.warpAffine(rgb, transform, (out_width,out_height), flags=cv2.INTER_LANCZOS4)
    sharpness = cv2.Laplacian(cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var()
    if sharpness < 8:
        raise ValueError('Retake: the eye is too blurred. Hold still and focus the camera.')
    return crop, [float(center[0]),float(center[1]),distance]
```

The prepare method should retain this exact line so the source is enhanced:

```python
        crop, bounds = crop_right_eye(enhanced, faces[0])
```

3. In app.py, replace the pixmap helper with:

```python
def pixmap(value, width, height, allow_upscale=True):
    if isinstance(value, np.ndarray):
        a = np.ascontiguousarray(value)
        q = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format.Format_RGB888).copy()
        p = QPixmap.fromImage(q)
    else:
        p = QPixmap(str(value))
    if not allow_upscale:
        width, height = min(width,p.width()), min(height,p.height())
    return p.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
```

4. In the guessing tile loop, use:

```python
                eye_preview=pixmap(r.asset(pid),260,130,allow_upscale=False)
                tile.setIcon(QIcon(eye_preview))
                from PySide6.QtCore import QSize
                tile.setIconSize(QSize(eye_preview.width(),eye_preview.height()))
```

5. Add allow_upscale=False to both eye-only reveal pixmap calls:

```python
                    eye.setPixmap(pixmap(r.asset(selected),680,340,allow_upscale=False));layout.addWidget(eye)
```

```python
                        eye=QLabel();eye.setPixmap(pixmap(r.asset(pid),300,150,allow_upscale=False));col.addWidget(eye)
```

Save, restart the game, select Zero-DCE++, start a NEW ROUND and recapture.
Previously saved eye crops are unchanged. No enlargement or brightness
enhancement can restore fine detail absent from the captured image.
