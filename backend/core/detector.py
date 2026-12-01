import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
import cv2
import numpy as np
import psutil

from core.config import BASE_DIR, settings


TARGET_CLASSES = {
    0: "person",
    2: "car",
    5: "bus",
    7: "truck",
}

CLASS_COLORS_BGR = {
    "person": (0, 191, 255),   # Amber/Gold
    "car": (255, 180, 50),     # Cyan-Blue
    "bus": (255, 140, 0),      # Deep Blue/Orange
    "truck": (80, 200, 120),   # Emerald
}


@dataclass
class DetectionItem:
    frame_number: int
    timestamp_sec: float
    class_id: int
    class_name: str
    confidence: float
    bbox_x1: float
    bbox_y1: float
    bbox_x2: float
    bbox_y2: float


@dataclass
class EdgeBenchmarkStats:
    backend: str
    img_size: int
    frame_stride: int
    model_size_mb: float
    frames_read: int = 0
    frames_inferred: int = 0
    total_inference_ms: float = 0.0
    peak_rss_mb: float = 0.0
    avg_fps: float = 0.0
    avg_inference_ms: float = 0.0
    device: str = "cpu"
    notes: list[str] = field(default_factory=list)


class CustomBuildingDetectorHook:
    """
    Integration hook for a custom building footprint / damage segmentation model.
    Standard YOLOv8 COCO weights do NOT include a 'building' class and must never
    be misrepresented as detecting buildings.
    """

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or settings.load_model_config().get("custom_building_detector", {})
        self.enabled = bool(self.config.get("enabled", False))
        self.weights_path = self.config.get("weights_path", "")

    def is_ready(self) -> bool:
        if not self.enabled or not self.weights_path:
            return False
        p = Path(self.weights_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p.exists()

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "ready": self.is_ready(),
            "name": self.config.get("name", "Custom Building Detector Hook"),
            "weights_path": self.weights_path,
            "note": self.config.get(
                "note",
                "Standard COCO YOLOv8n does not detect buildings. Plug in a fine-tuned building segmentation model via config/models.json.",
            ),
        }


class OnnxYoloDetector:
    """Lightweight ONNX Runtime CPU inference wrapper for YOLOv8n exported models."""

    def __init__(self, onnx_path: Path, target_classes: dict[int, str]) -> None:
        import onnxruntime as ort

        self.onnx_path = onnx_path
        self.target_classes = target_classes
        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = 2
        sess_opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(onnx_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.input_shape = self.session.get_inputs()[0].shape

    @staticmethod
    def _letterbox(image: np.ndarray, new_shape: int = 640) -> tuple[np.ndarray, float, tuple[int, int]]:
        h, w = image.shape[:2]
        scale = min(new_shape / h, new_shape / w)
        nh, nw = int(round(h * scale)), int(round(w * scale))
        resized = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_LINEAR)
        pad_w = (new_shape - nw) // 2
        pad_h = (new_shape - nh) // 2
        canvas = np.full((new_shape, new_shape, 3), 114, dtype=np.uint8)
        canvas[pad_h : pad_h + nh, pad_w : pad_w + nw] = resized
        return canvas, scale, (pad_w, pad_h)

    def predict(
        self, frame: np.ndarray, conf_threshold: float, img_size: int
    ) -> list[tuple[int, str, float, tuple[float, float, float, float]]]:
        model_h = self.input_shape[2] if isinstance(self.input_shape[2], int) else img_size
        canvas, scale, (pad_w, pad_h) = self._letterbox(frame, model_h)
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(rgb, (2, 0, 1))[None, ...]

        outputs = self.session.run(None, {self.input_name: blob})
        preds = np.squeeze(outputs[0])
        if preds.ndim == 2 and preds.shape[0] < preds.shape[1]:
            preds = preds.T  # (N, 4 + num_classes)

        if preds.ndim != 2 or preds.shape[1] < 5:
            return []

        boxes_xywh = preds[:, :4]
        class_scores = preds[:, 4:]
        class_ids = np.argmax(class_scores, axis=1)
        confidences = class_scores[np.arange(len(class_ids)), class_ids]

        mask = confidences >= conf_threshold
        boxes_xywh = boxes_xywh[mask]
        class_ids = class_ids[mask]
        confidences = confidences[mask]

        if len(boxes_xywh) == 0:
            return []

        # Convert xywh -> xyxy for cv2.dnn.NMSBoxes
        x1 = boxes_xywh[:, 0] - boxes_xywh[:, 2] / 2.0
        y1 = boxes_xywh[:, 1] - boxes_xywh[:, 3] / 2.0
        w = boxes_xywh[:, 2]
        h = boxes_xywh[:, 3]
        nms_boxes = np.stack([x1, y1, w, h], axis=1).tolist()
        indices = cv2.dnn.NMSBoxes(nms_boxes, confidences.tolist(), conf_threshold, 0.45)

        if len(indices) == 0:
            return []

        frame_h, frame_w = frame.shape[:2]
        results = []
        for idx in np.array(indices).flatten():
            cid = int(class_ids[idx])
            if cid not in self.target_classes:
                continue
            bx, by, bw, bh = nms_boxes[idx]
            ox1 = max(0.0, min(frame_w - 1.0, (bx - pad_w) / scale))
            oy1 = max(0.0, min(frame_h - 1.0, (by - pad_h) / scale))
            ox2 = max(0.0, min(frame_w - 1.0, (bx + bw - pad_w) / scale))
            oy2 = max(0.0, min(frame_h - 1.0, (by + bh - pad_h) / scale))
            results.append((cid, self.target_classes[cid], float(confidences[idx]), (ox1, oy1, ox2, oy2)))
        return results


class DisasterObjectDetector:
    """
    Streaming YOLOv8n / ONNX Runtime detector for UAV flood disaster footage.
    Detects people, cars, buses, and trucks without loading entire videos into RAM.
    """

    def __init__(self) -> None:
        self.cfg = settings.load_model_config()
        primary = self.cfg.get("primary_detector", {})
        raw_classes = primary.get("target_classes")
        if raw_classes:
            self.target_classes = {int(k): str(v) for k, v in raw_classes.items()}
        else:
            self.target_classes = dict(TARGET_CLASSES)
        self.building_hook = CustomBuildingDetectorHook(self.cfg.get("custom_building_detector"))
        self._pt_model = None

    def _resolve_weights_path(self) -> Path:
        p = Path(settings.YOLO_WEIGHTS)
        if not p.is_absolute():
            local_candidate = BASE_DIR / p
            if local_candidate.exists():
                return local_candidate
        return p

    def _resolve_onnx_path(self) -> Path:
        p = Path(settings.ONNX_MODEL_PATH)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p

    def _get_pytorch_model(self):
        if self._pt_model is None:
            from ultralytics import YOLO

            weights = self._resolve_weights_path()
            self._pt_model = YOLO(str(weights))
        return self._pt_model

    def export_onnx(self, img_size: int = 640) -> Path:
        model = self._get_pytorch_model()
        onnx_target = self._resolve_onnx_path()
        onnx_target.parent.mkdir(parents=True, exist_ok=True)
        exported_path = Path(model.export(format="onnx", imgsz=img_size, simplify=False))
        if exported_path.resolve() != onnx_target.resolve():
            import shutil

            shutil.move(str(exported_path), str(onnx_target))
        return onnx_target

    @staticmethod
    def _create_video_writer(output_path: Path, fps: float, width: int, height: int) -> tuple[cv2.VideoWriter, str]:
        # Use mp4v first (reliable across Windows/Linux OpenCV wheels without missing OpenH264 DLL stalls)
        for codec in ("mp4v", "avc1"):
            fourcc = cv2.VideoWriter_fourcc(*codec)
            writer = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))
            if writer.isOpened():
                return writer, codec
            writer.release()
        raise RuntimeError(f"Unable to initialize OpenCV VideoWriter for {output_path}")

    @staticmethod
    def _draw_annotations(
        frame: np.ndarray,
        frame_dets: list[DetectionItem],
        frame_number: int,
        timestamp_sec: float,
        backend_label: str,
    ) -> np.ndarray:
        annotated = frame.copy()
        for det in frame_dets:
            x1, y1, x2, y2 = int(det.bbox_x1), int(det.bbox_y1), int(det.bbox_x2), int(det.bbox_y2)
            color = CLASS_COLORS_BGR.get(det.class_name, (200, 200, 200))
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            label = f"{det.class_name} {det.confidence:.2f}"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(annotated, (x1, max(0, y1 - th - 6)), (x1 + tw + 6, y1), color, -1)
            cv2.putText(
                annotated,
                label,
                (x1 + 3, max(12, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (10, 15, 25),
                1,
                cv2.LINE_AA,
            )

        # Bottom-center ground contact dot
        for det in frame_dets:
            gx = int((det.bbox_x1 + det.bbox_x2) / 2.0)
            gy = int(det.bbox_y2)
            cv2.circle(annotated, (gx, gy), 3, (0, 255, 255), -1)

        hud = f"ADRIS [{backend_label}] | Frame {frame_number} | t={timestamp_sec:.2f}s | Objects={len(frame_dets)}"
        cv2.rectangle(annotated, (8, 8), (min(annotated.shape[1] - 8, 560), 34), (10, 18, 34), -1)
        cv2.putText(annotated, hud, (14, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (245, 158, 11), 1, cv2.LINE_AA)
        return annotated

    def process_video_stream(
        self,
        video_path: Path,
        output_video_path: Path,
        backend: str = "pytorch",
        conf_threshold: float = 0.35,
        img_size: int = 640,
        frame_stride: int = 2,
        progress_callback: Callable[[int, int, float], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> tuple[list[DetectionItem], EdgeBenchmarkStats, dict[str, Any]]:
        """
        Stream video frames from disk, run YOLO/ONNX detection, write annotated MP4,
        and record edge runtime metrics without buffering all frames in RAM.
        """
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"OpenCV could not open video stream: {video_path}")

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0.0 or fps > 120.0:
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if width <= 0 or height <= 0:
            cap.release()
            raise RuntimeError("Invalid video dimensions detected.")

        backend_norm = backend.lower().strip()
        onnx_detector: OnnxYoloDetector | None = None
        pt_model = None
        model_size_mb = 0.0

        if backend_norm == "onnx":
            onnx_path = self._resolve_onnx_path()
            if not onnx_path.exists():
                onnx_path = self.export_onnx(img_size=img_size)
            onnx_detector = OnnxYoloDetector(onnx_path, self.target_classes)
            model_size_mb = round(onnx_path.stat().st_size / (1024 * 1024), 2)
        else:
            backend_norm = "pytorch"
            pt_model = self._get_pytorch_model()
            w_path = self._resolve_weights_path()
            if w_path.exists():
                model_size_mb = round(w_path.stat().st_size / (1024 * 1024), 2)

        output_video_path.parent.mkdir(parents=True, exist_ok=True)
        writer, codec_used = self._create_video_writer(output_video_path, fps, width, height)

        stats = EdgeBenchmarkStats(
            backend=backend_norm,
            img_size=img_size,
            frame_stride=max(1, int(frame_stride)),
            model_size_mb=model_size_mb,
        )
        stats.notes.append(
            "COCO YOLOv8n detects person, car, bus, and truck only; buildings require a custom segmentation model."
        )

        detections: list[DetectionItem] = []
        last_frame_dets: list[DetectionItem] = []
        proc = psutil.Process()
        frame_idx = 0
        stopped = False

        try:
            while True:
                if should_stop and should_stop():
                    stopped = True
                    break

                ok, frame = cap.read()
                if not ok:
                    break

                stats.frames_read += 1
                timestamp_sec = round(frame_idx / fps, 3)

                if frame_idx % stats.frame_stride == 0:
                    t0 = time.perf_counter()
                    current_dets: list[DetectionItem] = []

                    if onnx_detector is not None:
                        preds = onnx_detector.predict(frame, conf_threshold, img_size)
                        for cid, cname, conf, (x1, y1, x2, y2) in preds:
                            current_dets.append(
                                DetectionItem(
                                    frame_number=frame_idx,
                                    timestamp_sec=timestamp_sec,
                                    class_id=cid,
                                    class_name=cname,
                                    confidence=round(conf, 4),
                                    bbox_x1=round(x1, 2),
                                    bbox_y1=round(y1, 2),
                                    bbox_x2=round(x2, 2),
                                    bbox_y2=round(y2, 2),
                                )
                            )
                    else:
                        results = pt_model.predict(
                            source=frame,
                            conf=conf_threshold,
                            imgsz=img_size,
                            classes=list(self.target_classes.keys()),
                            verbose=False,
                            device="cpu",
                        )
                        if results and results[0].boxes is not None:
                            boxes = results[0].boxes
                            xyxy = boxes.xyxy.cpu().numpy()
                            confs = boxes.conf.cpu().numpy()
                            clss = boxes.cls.cpu().numpy()
                            for box, conf, cls_id in zip(xyxy, confs, clss):
                                cid = int(cls_id)
                                if cid not in self.target_classes:
                                    continue
                                current_dets.append(
                                    DetectionItem(
                                        frame_number=frame_idx,
                                        timestamp_sec=timestamp_sec,
                                        class_id=cid,
                                        class_name=self.target_classes[cid],
                                        confidence=round(float(conf), 4),
                                        bbox_x1=round(float(box[0]), 2),
                                        bbox_y1=round(float(box[1]), 2),
                                        bbox_x2=round(float(box[2]), 2),
                                        bbox_y2=round(float(box[3]), 2),
                                    )
                                )

                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    stats.total_inference_ms += dt_ms
                    stats.frames_inferred += 1
                    detections.extend(current_dets)
                    last_frame_dets = current_dets

                rss_mb = proc.memory_info().rss / (1024 * 1024)
                if rss_mb > stats.peak_rss_mb:
                    stats.peak_rss_mb = round(rss_mb, 1)

                annotated_frame = self._draw_annotations(
                    frame, last_frame_dets, frame_idx, timestamp_sec, backend_norm.upper()
                )
                writer.write(annotated_frame)

                frame_idx += 1
                if progress_callback and (frame_idx % 5 == 0 or frame_idx == total_frames):
                    pct = (frame_idx / total_frames * 100.0) if total_frames > 0 else 0.0
                    progress_callback(frame_idx, total_frames, min(99.0, pct))
        finally:
            cap.release()
            writer.release()

        if stats.frames_inferred > 0 and stats.total_inference_ms > 0:
            stats.avg_inference_ms = round(stats.total_inference_ms / stats.frames_inferred, 2)
            stats.avg_fps = round(stats.frames_inferred / (stats.total_inference_ms / 1000.0), 2)

        meta = {
            "width": width,
            "height": height,
            "fps": round(fps, 2),
            "total_frames": total_frames if total_frames > 0 else stats.frames_read,
            "duration_sec": round(stats.frames_read / fps, 2),
            "codec_used": codec_used,
            "stopped_early": stopped,
        }
        return detections, stats, meta
