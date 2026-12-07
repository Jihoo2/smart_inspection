from io import BytesIO

from PIL import Image, ImageChops, ImageStat


def center_frame(jpeg):
    """검사 사진의 중앙 영역을 작은 흑백 이미지로 변환한다."""
    with Image.open(BytesIO(jpeg)) as image:
        w, h = image.size
        center = image.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4))
        return center.convert("L").resize((80, 60), Image.Resampling.BOX)


def is_present(background, current, was_present):
    """빈 배경과의 밝기 차이로 현재 제품이 있는지 판단한다."""
    difference = ImageChops.difference(background, current)
    score = ImageStat.Stat(difference).mean[0]
    return score > 8 if was_present else score >= 15