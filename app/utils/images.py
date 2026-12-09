from __future__ import annotations

import os
import uuid

import cv2
import numpy as np

from app.core.config import settings
from app.core.exceptions import PayloadTooLargeError, ValidationAppError


def _sniff_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def decode_image(raw: bytes, declared_content_type: str | None = None) -> np.ndarray:
    if not raw:
        raise ValidationAppError("Empty image upload", error_code="EMPTY_IMAGE")
    if len(raw) > settings.MAX_UPLOAD_SIZE:
        raise PayloadTooLargeError(
            f"Image exceeds the maximum size of {settings.MAX_UPLOAD_SIZE} bytes"
        )
    sniffed = _sniff_image_type(raw)
    declared = (declared_content_type or "").lower().split(";")[0].strip()
    if sniffed is None:
        raise ValidationAppError(
            "Unsupported or invalid image format. Allowed: JPEG, PNG, WEBP.",
            error_code="INVALID_IMAGE_FORMAT",
        )
    if sniffed not in settings.allowed_image_types:
        raise ValidationAppError(
            f"Image type {sniffed} is not allowed",
            error_code="INVALID_IMAGE_FORMAT",
        )
    if declared and declared not in settings.allowed_image_types:
        raise ValidationAppError(
            f"Declared content type {declared} is not allowed",
            error_code="INVALID_IMAGE_FORMAT",
        )
    if declared and declared != sniffed:
        raise ValidationAppError(
            "Declared content type does not match the image contents",
            error_code="IMAGE_TYPE_MISMATCH",
        )
    array = np.frombuffer(raw, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ValidationAppError("Image could not be decoded", error_code="INVALID_IMAGE")
    height, width = image.shape[:2]
    if width * height > settings.FACE_MAX_IMAGE_PIXELS:
        raise ValidationAppError("Image dimensions are too large", error_code="IMAGE_DIMENSIONS_TOO_LARGE")
    if width < 40 or height < 40:
        raise ValidationAppError("Image is too small", error_code="IMAGE_TOO_SMALL")
    return image


def save_visitor_photo(
    image_bytes: bytes,
    visitor_id: uuid.UUID,
    output_dir: str = "static/photos",
    *,
    skip_save: bool = True,
) -> str | None:
    """Process and save a visitor photo.

    - Resizes the longer side to max 320 pixels while preserving aspect ratio
    - Outputs as JPEG with quality ~80
    - Saves with a UUID-based filename to avoid collisions
    - Returns the relative photo_url path (e.g., "/static/photos/{uuid}.jpg")
    - Returns None if skip_save is True.

    Raises ValidationAppError if the image cannot be processed and skip_save is False.

    Parameters:
        image_bytes: Raw image bytes.
        visitor_id: UUID of the visitor.
        output_dir: Output directory for the photo (default: "static/photos").
        skip_save: If True, process the image but do not write to disk.
                   If False, write the image to disk and return the path.

    Raises ValidationAppError if the image cannot be processed and skip_save is False.
    """

    # Decode and validate the image
    image = decode_image(image_bytes)

    # Resize: constrain longer side to max 320 pixels
    height, width = image.shape[:2]
    max_dim = 320
    if width > height:
        new_width = max_dim
        new_height = int(height * (max_dim / width))
    else:
        new_height = max_dim
        new_width = int(width * (max_dim / height))

    # Make sure dimensions are at least 40x40
    new_width = max(new_width, 40)
    new_height = max(new_height, 40)

    image = cv2.resize(image, (new_width, new_height))

    if skip_save:
        # Process the image but do not write to disk.
        # Return None; callers can use the processed image for other purposes.
        return None

    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)

    # Generate UUID-based filename
    filename = f"{uuid.uuid4()}.jpg"
    filepath = os.path.join(output_dir, filename)

    # Save as JPEG with quality ~80
    success = cv2.imwrite(filepath, image, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if not success:
        raise ValidationAppError("Failed to write image file", error_code="IMAGE_WRITE_FAILED")

    # Return relative URL path
    relative_path = f"/{output_dir}/{filename}"
    return relative_path
