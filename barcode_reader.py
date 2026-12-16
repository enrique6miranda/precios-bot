from typing import Optional
import cv2
import numpy as np


def _extract_code(res) -> Optional[str]:
    if res is None:
        return None

    # En distintas versiones de OpenCV, detectAndDecode puede devolver 3 o 4 elementos
    if isinstance(res, tuple):
        if len(res) == 4:
            ok, decoded_info, _, _ = res
            if not ok:
                return None
        elif len(res) == 3:
            decoded_info, _, _ = res
        else:
            decoded_info = res[0]
    else:
        decoded_info = res

    if isinstance(decoded_info, (list, tuple)):
        for value in decoded_info:
            if value is not None:
                clean = str(value).strip()
                if clean:
                    return clean
    elif isinstance(decoded_info, str):
        clean = decoded_info.strip()
        if clean:
            return clean

    return None


def _try_decode(img: np.ndarray, detector: cv2.barcode.BarcodeDetector) -> Optional[str]:
    try:
        raw = detector.detectAndDecode(img)
    except Exception:
        return None
    return _extract_code(raw)


def read_barcode_from_bytes(image_bytes: bytes) -> Optional[str]:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None

    detector = cv2.barcode.BarcodeDetector()
    rotations = [
        None,
        cv2.ROTATE_90_CLOCKWISE,
        cv2.ROTATE_90_COUNTERCLOCKWISE,
        cv2.ROTATE_180,
    ]

    for rot in rotations:
        candidate = img if rot is None else cv2.rotate(img, rot)
        code = _try_decode(candidate, detector)
        if code:
            return code

        gray = cv2.cvtColor(candidate, cv2.COLOR_BGR2GRAY)
        code = _try_decode(gray, detector)
        if code:
            return code

    return None