from pathlib import Path
from typing import Any
import cv2
import numpy as np


def register_before_after_images(
    before_path: Path,
    after_path: Path,
    aligned_out_path: Path,
) -> dict[str, Any]:
    """
    Align the 'after' disaster image to the 'before' reference image coordinate frame
    using ORB keypoints + BFMatcher + RANSAC homography.
    Returns alignment quality metrics and saves aligned_out_path.
    """
    before_img = cv2.imread(str(before_path))
    after_img = cv2.imread(str(after_path))
    if before_img is None:
        raise ValueError(f"Could not decode before-disaster image: {before_path}")
    if after_img is None:
        raise ValueError(f"Could not decode after-disaster image: {after_path}")

    h, w = before_img.shape[:2]
    after_resized = cv2.resize(after_img, (w, h), interpolation=cv2.INTER_LINEAR)

    gray_before = cv2.cvtColor(before_img, cv2.COLOR_BGR2GRAY)
    gray_after = cv2.cvtColor(after_resized, cv2.COLOR_BGR2GRAY)

    orb = cv2.ORB_create(nfeatures=1500)
    kp1, des1 = orb.detectAndCompute(gray_before, None)
    kp2, des2 = orb.detectAndCompute(gray_after, None)

    aligned_out_path.parent.mkdir(parents=True, exist_ok=True)

    if des1 is None or des2 is None or len(kp1) < 12 or len(kp2) < 12:
        cv2.imwrite(str(aligned_out_path), after_resized)
        return {
            "status": "fallback_resized",
            "inliers": 0,
            "total_matches": 0,
            "confidence": 0.25,
            "homography_applied": False,
            "note": "Insufficient distinct keypoints for homography; fell back to direct resize alignment.",
        }

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = sorted(matcher.match(des2, des1), key=lambda m: m.distance)
    good_matches = matches[: max(20, int(len(matches) * 0.35))]

    if len(good_matches) < 8:
        cv2.imwrite(str(aligned_out_path), after_resized)
        return {
            "status": "fallback_resized",
            "inliers": 0,
            "total_matches": len(good_matches),
            "confidence": 0.3,
            "homography_applied": False,
            "note": "Too few reliable feature matches; direct resize used.",
        }

    src_pts = np.float32([kp2[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp1[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

    H, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
    if H is None or mask is None:
        cv2.imwrite(str(aligned_out_path), after_resized)
        return {
            "status": "fallback_resized",
            "inliers": 0,
            "total_matches": len(good_matches),
            "confidence": 0.3,
            "homography_applied": False,
            "note": "Homography estimation failed; direct resize used.",
        }

    inliers = int(mask.ravel().sum())
    inlier_ratio = inliers / max(1, len(good_matches))

    # Guard against degenerate warps
    det = float(np.linalg.det(H[:2, :2]))
    if inliers < 8 or det < 0.2 or det > 5.0:
        cv2.imwrite(str(aligned_out_path), after_resized)
        return {
            "status": "low_confidence_resize",
            "inliers": inliers,
            "total_matches": len(good_matches),
            "confidence": round(min(0.45, inlier_ratio), 3),
            "homography_applied": False,
            "note": "RANSAC homography rejected (too few inliers or excessive distortion); direct resize used.",
        }

    aligned = cv2.warpPerspective(after_resized, H, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    cv2.imwrite(str(aligned_out_path), aligned)
    return {
        "status": "registered",
        "inliers": inliers,
        "total_matches": len(good_matches),
        "confidence": round(min(0.99, max(0.5, inlier_ratio)), 3),
        "homography_applied": True,
        "note": f"Homography alignment succeeded with {inliers} RANSAC inliers.",
    }
