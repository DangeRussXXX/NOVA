"""NOVA-LAB-01 external camera agent. No inbound network listener."""
import os
import time
import cv2
import requests

BASE = 'https://amomii-server.onrender.com'
TOKEN = os.environ.get('NOVA_RELAY_TOKEN', '').strip()
INDEX = int(os.environ.get('NOVA_CAMERA_INDEX', '1'))


def main():
    if not TOKEN:
        raise SystemExit('NOVA_RELAY_TOKEN is not set.')
    camera = None
    active_until = 0.0
    next_check = 0.0
    with requests.Session() as session:
        session.headers['X-NOVA-Relay-Token'] = TOKEN
        try:
            while True:
                try:
                    now = time.monotonic()
                    if now >= next_check:
                        response = session.get(BASE + '/camera/lease', timeout=5)
                        response.raise_for_status()
                        active_until = now + 6 if response.json().get('active') is True else 0
                        next_check = now + 2
                    if time.monotonic() >= active_until:
                        if camera is not None:
                            camera.release()
                            camera = None
                        time.sleep(0.5)
                        continue
                    if camera is None:
                        camera = cv2.VideoCapture(INDEX, cv2.CAP_DSHOW)
                        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        if not camera.isOpened():
                            raise RuntimeError('Camera unavailable')
                    ok, frame = camera.read()
                    if not ok:
                        raise RuntimeError('Camera read failed')
                    frame = cv2.resize(frame, (640, 480))
                    ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
                    if not ok:
                        raise RuntimeError('JPEG encoding failed')
                    response = session.post(BASE + '/camera/frame', data=encoded.tobytes(),
                                            headers={'Content-Type': 'image/jpeg'}, timeout=5)
                    response.raise_for_status()
                    time.sleep(0.2)
                except (requests.RequestException, ValueError, RuntimeError, cv2.error) as exc:
                    if camera is not None:
                        camera.release()
                        camera = None
                    active_until = next_check = 0
                    print('NOVA camera retry:', type(exc).__name__, flush=True)
                    time.sleep(3)
        finally:
            if camera is not None:
                camera.release()


if __name__ == '__main__':
    main()
