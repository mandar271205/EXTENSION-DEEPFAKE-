from models.image_model import image_model_status


def test_image_status_shape():
    status = image_model_status()
    assert "available" in status
    assert "name" in status
