"""Image preparation and round state; no UI or camera SDK dependencies."""
from pathlib import Path
import json
import secrets
import uuid

import cv2
import numpy as np
from PIL import Image, ImageOps

BASE = Path(__file__).resolve().parent
MIN_EYE_WIDTH = 40  # Real pixels between the eye corners; resizing cannot add detail.


def read_rgb(path):
    with Image.open(path) as im:
        return np.asarray(ImageOps.exif_transpose(im).convert('RGB')).copy()


class Processor:
    def __init__(self):
        import mediapipe as mp
        self.mp = mp
        model = BASE / 'models' / 'face_landmarker.task'
        if not model.exists():
            raise RuntimeError('Missing face model. Extract the entire ZIP before running.')
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
            running_mode=mp.tasks.vision.RunningMode.IMAGE,
            num_faces=2, min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5)
        self.detector = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        self.net = None

    def enhance(self, rgb, mode):
        if mode == 'Original':
            return rgb.copy()
        if mode == 'Brightness fallback':
            # Explicitly labelled conventional enhancement, never called Zero-DCE++.
            mean = max(float(rgb.mean()) / 255, .01)
            gamma = float(np.clip(np.log(.46) / np.log(mean), .4, 1))
            lut = np.round((np.arange(256) / 255.) ** gamma * 255).astype('uint8')
            return lut[rgb]
        import torch
        import torch.nn.functional as F
        if self.net is None:
            from model import enhance_net_nopool
            torch.set_num_threads(2)
            self.net = enhance_net_nopool(1).eval()
            state = torch.load(BASE / 'models' / 'Epoch99.pth',
                               map_location='cpu', weights_only=True)
            self.net.load_state_dict(state)
        # Estimate the curve on a small image; apply it at original resolution.
        # No face texture synthesis or generative enhancement is used.
        h, w = rgb.shape[:2]
        scale = min(1., 384. / max(h, w))
        small = cv2.resize(rgb, (max(32, round(w*scale)), max(32, round(h*scale))))
        tensor = torch.from_numpy(small.copy()).permute(2, 0, 1).float()[None] / 255
        with torch.inference_mode():
            _, curve = self.net(tensor)
            curve = F.interpolate(curve, size=(h, w), mode='bilinear', align_corners=False)
            curve = curve[0].permute(1, 2, 0).numpy()
        x = rgb.astype(np.float32) / 255
        enhanced = x.copy()
        for _ in range(8):
            enhanced += curve * (enhanced * enhanced - enhanced)
        return np.clip((.8 * enhanced + .2 * x) * 255, 0, 255).astype('uint8')

    def landmarks(self, rgb):
        h, w = rgb.shape[:2]
        scale = min(1., 1280/max(h, w))
        small = cv2.resize(rgb, (round(w*scale), round(h*scale)))
        frame = self.mp.Image(image_format=self.mp.ImageFormat.SRGB,
                              data=np.ascontiguousarray(small))
        return self.detector.detect(frame).face_landmarks

    def prepare(self, path, mode):
        original = read_rgb(path)
        enhanced = self.enhance(original, mode)
        

        faces = self.landmarks(enhanced)
        if not faces:
            faces = self.landmarks(original)
        if len(faces) != 1:
            raise ValueError('Retake: keep exactly one person facing the camera.'
                             if faces else 'Retake: no clear face found. Face the camera and improve lighting.')
        crop, bounds = crop_right_eye(enhanced, faces[0])
        return original, enhanced, crop, bounds

    def close(self):
        self.detector.close()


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


class Round:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.people, self.order, self.answers = [], [], {}
        self.phase = 'capture'

    @classmethod
    def load(cls, folder):
        obj = cls(folder)
        data = json.loads((obj.folder / 'session.json').read_text(encoding='utf-8'))
        obj.people, obj.order, obj.answers = data['people'],data['order'],data['answers']
        obj.phase = data['phase']
        return obj

    def save(self):
        data = dict(people=self.people, order=self.order, answers=self.answers, phase=self.phase)
        temp = self.folder / 'session.tmp'
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        temp.replace(self.folder / 'session.json')

    def add(self, name, prepared, mode):
        if self.phase != 'capture':
            raise ValueError('This round is already playing.')
        if not name.strip():
            raise ValueError('Enter a participant name or nickname.')
        if any(p['name'].casefold() == name.strip().casefold() for p in self.people):
            raise ValueError('Use a different nickname for each participant.')
        pid = uuid.uuid4().hex
        original, enhanced, eye, bounds = prepared
        for suffix, pixels in [('original',original),('enhanced',enhanced),('eye',eye)]:
            Image.fromarray(pixels).save(self.folder / f'{pid}_{suffix}.png')
        self.people.append(dict(id=pid, name=name.strip(), mode=mode, eye_bounds=bounds))
        self.save()
        return pid

    def start(self):
        if len(self.people) < 2:
            raise ValueError('Capture at least two participants first.')
        if self.phase != 'capture':
            raise ValueError('Round already started.')
        self.order = [p['id'] for p in self.people]
        secrets.SystemRandom().shuffle(self.order)
        self.phase = 'guess'
        self.save()

    def submit(self, pid, choice):
        if self.phase != 'guess' or pid not in self.order or choice not in self.order:
            raise ValueError('Invalid answer.')
        if pid in self.answers:
            raise ValueError('This participant has already answered.')
        self.answers[pid] = choice
        if len(self.answers) == len(self.people):
            self.phase = 'reveal'
        self.save()

    def person(self, pid):
        return next(p for p in self.people if p['id'] == pid)

    def asset(self, pid, suffix='eye'):
        return self.folder / f'{pid}_{suffix}.png'
