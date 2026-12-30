from PIL import Image
from rest_framework import serializers


MAX_IMAGE_SIZE = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {
    'image/jpeg',
    'image/png',
    'image/webp',
}


def validate_image_upload(upload):
    if upload is None:
        return upload
    if getattr(upload, 'size', 0) > MAX_IMAGE_SIZE:
        raise serializers.ValidationError(
            'Images must be smaller than 5 MB.'
        )
    content_type = getattr(upload, 'content_type', '')
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise serializers.ValidationError(
            'Only JPEG, PNG and WebP images are allowed.'
        )
    try:
        upload.seek(0)
        with Image.open(upload) as image:
            image.verify()
        upload.seek(0)
    except (OSError, ValueError):
        raise serializers.ValidationError(
            'The uploaded file is not a valid image.'
        )
    return upload
