import requests
from datetime import datetime
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import Point
from django.utils import timezone
from bs4 import BeautifulSoup

import pytz

from posts.models import Post, Category, PostAttachment
from uploads.models import Upload
from networks.models import Network
from django.contrib.auth.models import User

class Command(BaseCommand):
    help = "Fetches events from bcekmece API and creates Post instances"

    def handle(self, *args, **options):
        url = "https://kultursanat.bcekmece.bel.tr/api/webapi/activitylist"
        tz_istanbul = pytz.timezone('Europe/Istanbul')
        network = Network.objects.get(uid="9405571b-8df0-4ea6-80cf-5a4ff294874b")

        resp = requests.get(url)
        resp.raise_for_status()

        activities = resp.json()

        for activity in activities:
            user = User.objects.get(username='bucep@bcekmece.bel.tr')
            if Post.objects.filter(network=network, meeting_id=activity["activityId"]).exists():
                self.stdout.write(f"Skipped (exists): {activity['activityName']}")
                continue
            # Parse date and time
            seance_date = activity["seanceDate"]  # e.g., "30.04.2025"
            seance_time = activity["seanceHour"]  # e.g., "20:00:00"
            dt_str = f"{seance_date} {seance_time}"  # "30.04.2025 20:00:00"
            try:
                dt_naive = datetime.strptime(dt_str, "%d.%m.%Y %H:%M:%S")
            except Exception as err:
                self.stderr.write(f"Error parsing datetime: {err}")
                continue

            dt_ist = tz_istanbul.localize(dt_naive)
            dt_utc = dt_ist.astimezone(pytz.UTC)

            # Prepare Point (lon, lat)
            try:
                point = Point(
                    float(activity["salonLongitude"]),
                    float(activity["salonLatitude"])
                )
            except Exception as err:
                self.stderr.write(f"Invalid coordinates for {activity['activityName']}: {err}")
                point = None

            html_text = activity.get("text") or ""
            soup = BeautifulSoup(html_text, "html.parser")
            plain_text = soup.get_text(separator="\n", strip=True)  # nice for line separation
            photo_url = activity["photo"]
            upload = Upload.create_from_url(photo_url, owner=user)
            upload.network = network
            upload.save()

            # Create Post
            post, created = Post.objects.get_or_create(
                title=activity["activityName"],
                defaults={
                    "starts": dt_utc,
                    "venue_name": activity["salonName"],
                    "point": point,
                    "link": activity["link"],
                    "body": plain_text,
                    "network": network,
                    "author": user,
                    "type": Post.Types.EVENT.value,
                    "meeting_id": activity["activityId"],
                    "state": Post.States.ACTIVE.value,
                    "category": Category.objects.get(slug="events")
                }
            )
            if created:
                attachment = PostAttachment(post=post, upload=upload)
                attachment.type = PostAttachment.AttachmentTypes.from_slug('photo')
                attachment.save()
                self.stdout.write(f"Created: {post.title}")
            else:
                self.stdout.write(f"Skipped (exists): {post.title}")