
from cloudinary_storage.storage import MediaCloudinaryStorage


class CustomMediaCloudinaryStorage(MediaCloudinaryStorage):

    def url(self, name):
        if name and name.lower().endswith(".jfif"):
            name = name[:-5] + ".jpg"

        return super().url(name)
