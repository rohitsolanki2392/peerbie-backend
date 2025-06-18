import os
import tempfile
import time
import vimeo

from django.conf import settings


client = vimeo.VimeoClient(
    token=settings.VEMIO_ACCESS_TOKEN,
    key=settings.VEMIO_CLIENT_ID,
    secret=settings.VEMIO_CLIENT_SECRET,
)



def upload_video(file_path, title, description):
    """
    Upload a video to Vimeo.
    
    :param file_path: Path to the video file to upload.
    :param title: Title of the video.
    :param description: Description of the video.
    :return: The response from Vimeo API after uploading the video.
    """
    try:
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=os.path.splitext(file_path.name)[1]
        ) as temp_file:
            for chunk in file_path.chunks():
                temp_file.write(chunk)
            temp_file_path = temp_file.name
            
        uri = client.upload(temp_file_path, data={
            'name': title,
            'description': description,
            "privacy": {
                "view": "unlisted"
            },
            "embed": {
                "buttons": {
                    "share": False,
                    "watchlater": False,
                    "embed": False,
                    "like": False,
                    "fullscreen": True
                },
                "logos": {
                    "vimeo": False
                },
                "title": {
                    "name": "hide",
                    "owner": "hide",
                    "portrait": "hide"
                }
            }
        })
        time.sleep(60)  # Wait for the upload to complete
        # Get the metadata response from the upload and log out the Vimeo.com url
        video_data = client.get(f"{uri}?fields=files,link").json()
        print(video_data)
        print('"{}" has been uploaded to {}'.format(file_path, video_data['link']))
        return video_data
    except vimeo.exceptions.VideoUploadFailure as e:
        print(f"Failed to upload video: {e}")
        return None
    except:
        print(f"Failed to upload video: {e}")
        return None
    

def get_video(uri):
    """
    Retrieve video details from Vimeo.
    
    :param video_id: ID of the video to retrieve.
    :return: The video details from Vimeo API.
    """
    try:
        video = client.get(uri).json()
        return video
    except vimeo.exceptions.VimeoError as e:
        print(f"Failed to retrieve video: {e}")
        return None
    

def update_video(uri, data):
    """
    Update video details on Vimeo.
    
    :param video_id: ID of the video to update.
    :param title: New title for the video (optional).
    :param description: New description for the video (optional).
    :return: The updated video details from Vimeo API.
    """
    try:
        video = client.patch(uri, data=data)
        return video
    except vimeo.exceptions.VimeoError as e:
        print(f"Failed to update video: {e}")
        return None
    


def delete_video(uri):
    """
    Delete a video from Vimeo.
    
    :param video_id: ID of the video to delete.
    :return: Response from Vimeo API after deleting the video.
    """
    try:
        client.delete(uri)
        print(f"Video {uri} has been deleted.")
        return True
    except vimeo.exceptions.VimeoError as e:
        print(f"Failed to delete video: {e}")
        return False