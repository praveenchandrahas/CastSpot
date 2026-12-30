"""The face models: InsightFace's buffalo_l (SCRFD-10GF detection, ArcFace ResNet-50 recognition, 512-d vectors), on
the CPU with ONNX Runtime.

RESEARCH USE ONLY. InsightFace's code is MIT-licensed, but its pretrained models, buffalo_l included, are for
non-commercial research only (https://github.com/deepinsight/insightface#license). They are not part of CastSpot and
not covered by its Apache-2.0 licence: InsightFace downloads them onto your computer the first time they're needed.

Any object with the same two methods can stand in for this one (tests do, and so could a model with a licence that
allows commercial use)."""
import os

MIN_DET = 0.6       # detector confidence for a face in a frame
PORTRAIT_DET = 0.5
MIN_H = 40          # pixels: smaller faces in a frame are too small to tell apart


class InsightFace:
    def __init__(self, root=None, det_size=640, threads=None):
        from insightface.app import FaceAnalysis
        if threads:
            os.environ.setdefault("OMP_NUM_THREADS", str(threads))
        self.app = FaceAnalysis(name="buffalo_l", root=root or os.path.expanduser("~/.insightface"),
                                allowed_modules=["detection", "recognition"], providers=["CPUExecutionProvider"])
        self.app.prepare(ctx_id=-1, det_size=(det_size, det_size))

    @staticmethod
    def _read(image):
        import cv2
        if isinstance(image, str):
            img = cv2.imread(image)
            if img is None:
                raise ValueError(f"{image}: not an image that can be read")
            return img
        return image                                    # already a BGR array

    def portrait(self, image):
        """The vector of the largest face in a portrait, or None."""
        fs = [f for f in self.app.get(self._read(image)) if f.det_score > PORTRAIT_DET]
        if not fs:
            return None
        f = max(fs, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return f.normed_embedding

    def faces(self, image, min_h=MIN_H, min_det=MIN_DET):
        """[{"box", "det", "vec"}] for the faces in a frame, left to right."""
        img = self._read(image)
        out = []
        for f in self.app.get(img):
            if f.det_score < min_det or f.bbox[3] - f.bbox[1] < min_h:
                continue
            out.append({"box": [int(x) for x in f.bbox], "det": round(float(f.det_score), 3), "vec": f.normed_embedding})
        out.sort(key=lambda f: f["box"][0])
        return out
